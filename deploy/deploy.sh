#!/usr/bin/env bash
# Puts the latest version of main online: also used for every update.
set -euo pipefail
cd "$(dirname "$0")"
[ -e secrets/api.env ] || { echo "D'abord : bash deploy/configure.sh"; exit 1; }
[ -n "${SKIP_PULL:-}" ] || git pull --ff-only

docker compose build
if [ ! -e secrets/seal.p12 ]; then
  install -d -o 10001 -m 700 secrets/new
  docker run --rm --env-file secrets/api.env -v "$PWD/secrets/new:/out" soonsign-api python scripts/make_seal.py --out /out/seal.p12
  mv secrets/new/seal.p12 secrets/seal.p12 # stays readable by the application's user only
  rmdir secrets/new
fi
docker compose run --rm migrate
docker compose up -d --remove-orphans
docker image prune -f > /dev/null

# Every day (GMT): backups at 02:00, reminders, expirations and integrity check at 06:00
if [ -d /etc/cron.d ]; then
  cat > /etc/cron.d/soonsign <<EOF
0 2 * * * root bash $PWD/backup.sh >> /var/log/soonsign.log 2>&1
0 6 * * * root cd $PWD && docker compose exec -T api python -m app.jobs daily >> /var/log/soonsign.log 2>&1
EOF
fi

for _ in $(seq 30); do
  if [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q api)")" = healthy ]; then
    echo "En ligne."
    exit 0
  fi
  sleep 3
done
docker compose logs --tail 30 api
echo "L'application ne démarre pas : voir ci-dessus"
exit 1
