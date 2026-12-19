#!/usr/bin/env bash
# Exécuté par SSM. Seuls le SHA, l'heure et les empreintes sortent de l'EC2.
set -euo pipefail
exec 2>/dev/null
cd /opt/cafedolbeau/d5/current
compose=(docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml
         run --rm --no-deps -T --interactive=false -e 'PGOPTIONS=-c default_transaction_read_only=on')
dbtools() {
    "${compose[@]}" -e "PGHOST=$1" dbtools psql -XAt -v ON_ERROR_STOP=1 "${@:2}"
}
mesurer() {
    local soldes comptages
    soldes=$("${compose[@]}" -e "POSTGRES_HOST=$1" tools python src/manage.py balances | sha256sum) || return 1
    comptages=$(dbtools "$1" -f /scripts/evidence-counts.psql | sha256sum) || return 1
    printf '%s %s\n' "${soldes%% *}" "${comptages%% *}"
}

avant=$(mesurer "$1")
instant=$(dbtools "$1" -c "SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')")
if [[ $2 == reference ]]; then
    apres=$(mesurer "$1")
    if [[ $avant != "$apres" ]]; then
        echo INSTABLE
        exit 0
    fi
fi
printf '%s %s %s\n' "$(cat version.txt)" "$instant" "$avant"
