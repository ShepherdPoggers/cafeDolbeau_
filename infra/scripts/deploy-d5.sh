#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
exec 9>/opt/cafedolbeau/deploy.lock
flock -n 9 || { echo 'Un déploiement est déjà en cours.'; exit 1; }
mode=${1:?stage, migrate ou activate requis}
compose=(docker compose --project-name cafedolbeau_d5 --env-file "$PWD/runtime.conf" -f "$PWD/compose.yaml")
case "$mode" in
  require-empty)
    relations=$("${compose[@]}" run --rm --no-deps -T dbtools psql -XAt -v ON_ERROR_STOP=1 \
      -c "SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg_toast%' AND n.nspname NOT LIKE 'pg_temp_%' AND c.relkind IN ('r','p','v','m','S','f')")
    [ "$relations" = '0' ] || { echo 'Initialisation neuve refusée : la base contient des relations.'; exit 1; }
    ;;
  stage)
    sha256sum --check --status SHA256SUMS
    # Certificat public lisible par l'UID non privilégié du conteneur app.
    chmod 0444 rds-ca.pem
    docker load --input images.tar.gz >/dev/null
    python3 - <<'PY'
import json, subprocess
from pathlib import Path
for image, expected in json.loads(Path('images.json').read_text()).items():
    actual = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', image], text=True).strip()
    if actual != expected:
        raise SystemExit('Image incorrecte; déploiement refusé.')
PY
    ;;
  migrate)
    "${compose[@]}" run --rm --no-deps tools python src/manage.py migrate_deployment \
      --release "$(cat version.txt)"
    ;;
  verify-cutover)
    backup=$(cat cutover-verified.txt)
    [[ "$backup" == /opt/cafedolbeau/d5/backups/* ]] || exit 1
    sha256sum --check --status "$backup/source.dump.sha256"
    "${compose[@]}" run --rm --no-deps -T tools python src/manage.py balances \
      > "$backup/balances-after-migrations.csv"
    cmp "$backup/balances-before.csv" "$backup/balances-after-migrations.csv"
    "${compose[@]}" run --rm --no-deps -T dbtools psql -XAt -v ON_ERROR_STOP=1 \
      -f /scripts/evidence-counts.psql > "$backup/counts-after-migrations.txt"
    "${compose[@]}" run --rm --no-deps -T dbtools psql -XAt -v ON_ERROR_STOP=1 \
      -c 'SELECT CURRENT_TIMESTAMP' > "$backup/restore-time.txt"
    ;;
  activate)
    "${compose[@]}" stop proxy app
    "${compose[@]}" run --rm --no-deps tools python src/manage.py collectstatic --noinput >/dev/null
    "${compose[@]}" up -d --no-deps --wait --wait-timeout 240 app
    "${compose[@]}" up -d --no-deps proxy
    curl --fail --silent --show-error --retry 12 --retry-all-errors --retry-delay 5 \
      --max-time 5 http://127.0.0.1:8080/healthz >/dev/null
    install -d -m 0700 /opt/cafedolbeau/d5
    if [ -L /opt/cafedolbeau/d5/current ] && [ "$(readlink -f /opt/cafedolbeau/d5/current)" != "$PWD" ]; then
      ln -sfn "$(readlink -f /opt/cafedolbeau/d5/current)" /opt/cafedolbeau/d5/previous
    fi
    ln -sfn "$PWD" /opt/cafedolbeau/d5/current.new
    mv -Tf /opt/cafedolbeau/d5/current.new /opt/cafedolbeau/d5/current
    ;;
  *) echo 'Mode inconnu.'; exit 1 ;;
esac
# Conserver la version précédente et ses fichiers privés pour la récupération.
# Aucun nettoyage de volumes, aucune lecture du fichier privé historique D4.
