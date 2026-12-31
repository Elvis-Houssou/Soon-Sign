#!/usr/bin/env bash
# Every night: the database and the documents, copied from Neon and Cloudflare to this server (itself saved by Hetzner).
set -euo pipefail
cd "$(dirname "$0")"
umask 077
DIR=${BACKUP_DIR:-/var/backups/soonsign} DAY=$(date +%F)

alert() { # a backup that stops silently is worse than none
  set +e
  value() { grep "^$1=" secrets/api.env | cut -d= -f2-; }
  curl -sS -o /dev/null https://api.resend.com/emails -H "Authorization: Bearer $(value SS_RESEND_API_KEY)" -H 'Content-Type: application/json' \
    -d "{\"from\":\"Soon Sign <noreply@$(value SS_PLATFORM_DOMAIN)>\",\"to\":[\"$(value SS_OPS_EMAIL)\"],\"subject\":\"Sauvegarde du $DAY en échec\",\"text\":\"La sauvegarde de cette nuit n'a pas abouti. Détails sur le serveur : /var/log/soonsign.log\"}"
  exit 1
}
trap alert ERR

mkdir -p "$DIR/database" "$DIR/documents" "$DIR/removed"
docker run --rm ${DOCKER_ARGS:-} --env-file secrets/owner.env postgres:18-alpine sh -c 'pg_dump -Fc "$PGURL"' > "$DIR/database/$DAY.tmp"
mv "$DIR/database/$DAY.tmp" "$DIR/database/$DAY.dump"
# A document deleted from Cloudflare moves to removed/, kept 35 days
docker run --rm ${DOCKER_ARGS:-} --env-file secrets/r2.env -v "$DIR:/backup" --entrypoint sh rclone/rclone:1 -c \
  "rclone sync \"r2:\$BUCKET\" /backup/documents --backup-dir /backup/removed/$DAY --s3-no-check-bucket"
find "$DIR/database" -name '*.dump' -mtime +35 -delete
find "$DIR/removed" -mindepth 1 -maxdepth 1 -type d -mtime +35 -exec rm -rf {} +
echo "$DAY : sauvegarde terminée ($(find "$DIR/documents" -type f | wc -l) fichiers)"
