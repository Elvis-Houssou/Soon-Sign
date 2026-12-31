# Mise en ligne

Un seul serveur (Ubuntu 24.04), aucun port ouvert sauf SSH : les visiteurs passent par le tunnel Cloudflare.
La base est chez Neon (PostgreSQL 18, Francfort), les documents chez Cloudflare R2, les emails chez Resend.

1. Sur le serveur neuf, en root : `bash setup.sh`
2. `bash /opt/soonsign/deploy/configure.sh` demande les clés de chaque service. Elles restent dans `deploy/secrets/`, jamais dans Git.
3. `bash /opt/soonsign/deploy/deploy.sh` met en ligne. La même commande sert à chaque mise à jour.
4. Premier compte de la console :
   `docker compose run --rm api python -m app.console_admin create --email ...` (dans `deploy/`)

Dans Cloudflare, le tunnel envoie `soonsign.com` et `*.soonsign.com` vers `http://caddy:80`.
L'essai gratuit reste fermé (ses boutons ramènent à l'accueil) tant que `TRIAL_OPEN=yes` n'est pas dans `deploy/.env`.

**Sauvegardes** : chaque nuit dans `/var/backups/soonsign` (base, documents, et 35 jours de documents supprimés).
Restaurer la base dans une base vide où les rôles existent : `pg_restore --no-owner -d "$PGURL" JOUR.dump`.

**À garder ailleurs que sur le serveur** : une copie de `deploy/secrets/` (gestionnaire de mots de passe).
