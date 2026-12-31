#!/usr/bin/env bash
# Asks for the keys of each service and writes them on this server only. The other secrets are generated here.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
[ ! -e secrets/api.env ] || { echo "Déjà configuré : modifiez deploy/secrets/*.env, puis relancez deploy.sh"; exit 1; }

# Already given on the command line (DOMAIN=... bash configure.sh): not asked again
ask() { local v; [ -z "${!1:-}" ] || return 0; read -rp "$2 : " v; [ -n "$v" ] || { echo "Réponse vide"; exit 1; }; printf -v "$1" %s "$v"; }
hidden() { local v; read -rsp "$2 (rien ne s'affiche) : " v; echo; [ -n "$v" ] || { echo "Réponse vide"; exit 1; }; printf -v "$1" %s "$v"; }

ask DOMAIN "Domaine (soonsign.com)"
ask OPS_EMAIL "Email de l'équipe, pour les alertes"
hidden NEON "Neon : adresse de connexion (postgresql://...)"
ask R2_ENDPOINT "Cloudflare R2 : adresse (https://....eu.r2.cloudflarestorage.com)"
ask R2_BUCKET "Cloudflare R2 : nom de l'espace (bucket)"
hidden R2_KEY "Cloudflare R2 : Access Key ID"
hidden R2_SECRET "Cloudflare R2 : Secret Access Key"
hidden RESEND "Resend : clé API"
hidden TUNNEL "Cloudflare : jeton du tunnel, ou la commande d'installation entière"

# Accept what the sites offer to copy: a whole command, quotes, the bucket at the end of the address
TUNNEL=${TUNNEL##* }
NEON=${NEON#psql } NEON=${NEON//[\'\"]/}
[[ $R2_ENDPOINT =~ ^https://[^/]+ ]] || { echo "Adresse R2 non reconnue"; exit 1; }
R2_ENDPOINT=${BASH_REMATCH[0]}
[[ $TUNNEL == eyJ* ]] || { echo "Jeton du tunnel non reconnu"; exit 1; }
[[ $RESEND == re_* ]] || { echo "Clé Resend non reconnue"; exit 1; }

# postgresql://user:password@host/db?options ; migrations and backups need the direct address, not the pooler
re='^postgres(ql)?://([^@/]+)@([^/?]+)/([^?]+)'
[[ $NEON =~ $re ]] || { echo "Adresse Neon non reconnue"; exit 1; }
OWNER=${BASH_REMATCH[2]} HOST=${BASH_REMATCH[3]/-pooler/} DB=${BASH_REMATCH[4]}
SSL=${SS_DB_SSL:-require}
APP_PW=$(openssl rand -hex 24) CONSOLE_PW=$(openssl rand -hex 24) SEAL_PW=$(openssl rand -hex 24)

mkdir -p secrets
cat > .env <<EOF
DOMAIN=$DOMAIN
CONTACT_EMAIL=contact@$DOMAIN
TRIAL_OPEN=no
EOF
cat > secrets/owner.env <<EOF
SS_MIGRATIONS_DATABASE_URL=postgresql+asyncpg://$OWNER@$HOST/$DB?ssl=$SSL
SS_APP_DB_PASSWORD=$APP_PW
SS_CONSOLE_DB_PASSWORD=$CONSOLE_PW
PGURL=postgresql://$OWNER@$HOST/$DB?sslmode=$SSL
EOF
cat > secrets/tunnel.env <<EOF
TUNNEL_TOKEN=$TUNNEL
EOF
cat > secrets/r2.env <<EOF
RCLONE_CONFIG_R2_TYPE=s3
RCLONE_CONFIG_R2_PROVIDER=Cloudflare
RCLONE_CONFIG_R2_REGION=auto
RCLONE_CONFIG_R2_ENDPOINT=$R2_ENDPOINT
RCLONE_CONFIG_R2_ACCESS_KEY_ID=$R2_KEY
RCLONE_CONFIG_R2_SECRET_ACCESS_KEY=$R2_SECRET
BUCKET=$R2_BUCKET
EOF
cat > secrets/api.env <<EOF
SS_ENV=prod
SS_PLATFORM_DOMAIN=$DOMAIN
SS_DATABASE_URL=postgresql+asyncpg://soonsign_app:$APP_PW@$HOST/$DB?ssl=$SSL
SS_CONSOLE_DATABASE_URL=postgresql+asyncpg://soonsign_console:$CONSOLE_PW@$HOST/$DB?ssl=$SSL
SS_JWT_SECRET=$(openssl rand -hex 32)
SS_STORAGE_BACKEND=s3
SS_S3_ENDPOINT=$R2_ENDPOINT
SS_S3_BUCKET=$R2_BUCKET
SS_S3_KEY=$R2_KEY
SS_S3_SECRET=$R2_SECRET
SS_MAIL_BACKEND=resend
SS_RESEND_API_KEY=$RESEND
SS_SEAL_P12_PATH=/run/seal.p12
SS_SEAL_P12_PASSWORD=$SEAL_PW
SS_OPS_EMAIL=$OPS_EMAIL
EOF
echo "Clés enregistrées dans deploy/secrets, sur ce serveur seulement. Ensuite : bash deploy/deploy.sh"
