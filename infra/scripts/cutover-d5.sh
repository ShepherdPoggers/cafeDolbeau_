#!/bin/bash
# Appelé sur EC2 #1 avant toute modification du type ou des accès D4.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
exec 9>/opt/cafedolbeau/deploy.lock
flock -n 9 || { echo 'Un déploiement est déjà en cours.'; exit 1; }
if [ -L /opt/cafedolbeau/d5/current ]; then
  echo 'D5 déjà actif : bascule initiale refusée.'; exit 1
fi
container() {
  docker ps -aq --filter label=com.docker.compose.project=cafedolbeau_ \
    --filter "label=com.docker.compose.service=$1"
}
export SOURCE_DB_CONTAINER
SOURCE_DB_CONTAINER=$(container db)
source_app=$(container app)
[[ "$SOURCE_DB_CONTAINER" =~ ^[a-f0-9]{12,64}$ && "$source_app" =~ ^[a-f0-9]{12,64}$ ]] || {
  echo 'Attendu : un seul conteneur DB et un seul conteneur app D4.'; exit 1;
}
export SOURCE_APP_IMAGE
SOURCE_APP_IMAGE=$(docker inspect --format '{{.Image}}' "$source_app")
export D5_BACKUP_DIR="/opt/cafedolbeau/d5/backups/$(date -u +%Y%m%dT%H%M%SZ)-$$"
install -d -m 0700 "$D5_BACKUP_DIR"
compose=(docker compose --project-name cafedolbeau_d5 --env-file "$PWD/runtime.conf" -f "$PWD/compose.yaml")
source_compose=("${compose[@]}" -f "$PWD/source.yaml")
# Vérifier clients et accès RDS avant de mettre le site en maintenance.
"${compose[@]}" pull dbtools >/dev/null
tables=$("${compose[@]}" run --rm --no-deps -T dbtools psql -XAt -v ON_ERROR_STOP=1 -c \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'")
[ "$tables" = 0 ] || { echo 'RDS non vide : restauration refusée.'; exit 1; }
for service in cloudflared proxy app; do
  cid=$(container "$service")
  if [ -n "$cid" ]; then docker stop --time 60 "$cid" >/dev/null; fi
done
# Le volume PostgreSQL D4 reste en place. Aucun clean, drop ou down -v.
docker exec "$SOURCE_DB_CONTAINER" sh -ec \
  'pg_dump --format=custom --no-owner --no-acl -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  > "$D5_BACKUP_DIR/source.dump"
docker exec -i "$SOURCE_DB_CONTAINER" sh -ec \
  'psql -XAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  < evidence-counts.psql > "$D5_BACKUP_DIR/counts-before.txt"
"${source_compose[@]}" run --rm --no-deps -T tools python src/manage.py balances \
  > "$D5_BACKUP_DIR/balances-before.csv"
"${compose[@]}" run --rm --no-deps -T dbtools pg_restore --exit-on-error --single-transaction \
  --no-owner --no-acl --dbname=cafe_dolbeau /evidence/source.dump
"${compose[@]}" run --rm --no-deps -T dbtools psql -XAt -v ON_ERROR_STOP=1 \
  -f /scripts/evidence-counts.psql > "$D5_BACKUP_DIR/counts-after.txt"
"${compose[@]}" run --rm --no-deps -T tools python src/manage.py balances \
  > "$D5_BACKUP_DIR/balances-after.csv"
cmp "$D5_BACKUP_DIR/counts-before.txt" "$D5_BACKUP_DIR/counts-after.txt"
cmp "$D5_BACKUP_DIR/balances-before.csv" "$D5_BACKUP_DIR/balances-after.csv"
if systemctl cat cafedolbeau-tls.timer >/dev/null 2>&1; then
  systemctl disable --now cafedolbeau-tls.timer
  systemctl stop cafedolbeau-tls.service
fi
docker stop --time 60 "$SOURCE_DB_CONTAINER" >/dev/null
sha256sum "$D5_BACKUP_DIR/source.dump" > "$D5_BACKUP_DIR/source.dump.sha256"
printf '%s\n' "$D5_BACKUP_DIR" > cutover-verified.txt
echo 'Transfert vérifié. D4 arrêté et conservé. Écritures encore fermées.'
