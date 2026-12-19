# Migrations historiques de la V1 à la V3

Pour le devoir 5, suivre le [transfert du D4 vers RDS](deploiement.md#transférer-les-données-du-d4).
Les procédures ci-dessous concernent les anciennes versions de Café Dolbeau.
Les commandes s’exécutent sous Bash, à la racine de la version indiquée.

## Avant chaque migration

Arrêter les écritures, conserver le code source et activer l’environnement
Python de la version de départ. Vérifier que la base utilisée est bien
`src/db.sqlite3`. En V2, tenir compte d’un éventuel `CAFE_DB_PATH`.

Créer une sauvegarde SQLite dans un nouveau dossier privé hors du dépôt.
L’API de sauvegarde inclut les écritures du journal WAL. La copie tient
dans un seul fichier pour le montage en lecture seule. Garder le même
terminal pour conserver la variable `DOSSIER` pendant le changement de version.

```bash
DOSSIER=$(mktemp -d "$HOME/cafe-migration.XXXXXXXX")
python - "$DOSSIER/source.sqlite3" <<'PY'
import sqlite3
import sys
from contextlib import closing

with closing(sqlite3.connect("file:src/db.sqlite3?mode=ro", uri=True)) as source:
    with closing(sqlite3.connect(sys.argv[1])) as copie:
        source.backup(copie)
        copie.execute("PRAGMA journal_mode=DELETE")
PY
```

En cas d’erreur, s’arrêter avant de changer de version. Conserver la
sauvegarde et les exports de soldes hors du dépôt.

## Migrer les données de la V1 vers la V2

Avec la V1, exporter les fiches pour pouvoir comparer les soldes.

```bash
python src/manage.py dumpdata CafeDolbeau.Client --indent 2 --output "$DOSSIER/clients-v1.json"
```

Passer au code V2 en conservant la base d’origine à son emplacement.
Dans l’environnement Python de la V2, appliquer les migrations.

```bash
python -m pip install -r requirements.txt
python src/manage.py migrate
python src/manage.py check
python src/manage.py balances
```

Comparer par identifiant les achats, les gratuits et les prépayés avec
`clients-v1.json`. Les [anciens champs d’audit](adr/0008-MIGRATION_V1.md)
restent à `NULL` lorsque la V1 ne permet pas de reconstituer les effets.
Avec un superutilisateur, attribuer les groupes Barista ou Gérant aux
employés, puis vérifier l’historique et les accès avant la réouverture.

**Essai du 18 octobre 2026.** Les six clients ont conservé leurs soldes.
Les 12 transactions et les cinq comptes de démonstration ont été retrouvés.
Pour reproduire cet essai sur une copie V2 sans base existante,
`python scripts/donnees_v1.py --database src/db.sqlite3` prépare le jeu V1.

## Migrer les données de la V2 vers la V3

Avec la V2, effectuer la [sauvegarde](#avant-chaque-migration) puis exporter
tous les soldes, y compris ceux des clients sans transaction.

```bash
python src/manage.py balances > "$DOSSIER/balances-v2.csv"
```

Avec la V3 (`v3.1.0`), utiliser Docker Compose v2 et Buildx dans un terminal
sans variables de production. Choisir un nom de projet Compose inutilisé.
Démarrer uniquement la base et ses dépendances. Ne créer ni compte ni
données de démonstration avant l’import.

```bash
v3=(docker compose --env-file .env.example -f docker/compose.yaml -p cafe-import-v3)
"${v3[@]}" build app
"${v3[@]}" up -d --build --wait db
```

Le [script de transfert](../scripts/migrer_sqlite_vers_postgres.py) travaille
sur une copie de la source et refuse toute destination contenant des données
ajoutées à celles des migrations. Monter la sauvegarde en lecture seule.
Sous Linux, si le fichier appartient uniquement à l’utilisateur courant,
ajouter `--user "$(id -u):$(id -g)"` avant `app` dans la commande d’import.

```bash
"${v3[@]}" run --rm -T --no-deps -v "$DOSSIER/source.sqlite3:/import.sqlite3:ro" \
  app python scripts/migrer_sqlite_vers_postgres.py --source /import.sqlite3
```

Attendre les messages `Transfert vérifié` et `SQLite conservé`. Comparer
les deux exports sans filtre de succursale.

```bash
"${v3[@]}" run --rm -T --no-deps app python src/manage.py check
"${v3[@]}" run --rm -T --no-deps app python src/manage.py balances > "$DOSSIER/balances-v3.csv"
cmp "$DOSSIER/balances-v2.csv" "$DOSSIER/balances-v3.csv"
```

Continuer uniquement si `cmp` retourne zéro. Vérifier les comptes, les
annulations, les fusions et les transactions des clients supprimés. Les
transactions et les affectations des baristas et gérants de la V2 relèvent
de la succursale nº 1. Si nécessaire, créer un superutilisateur après
l’import avec `"${v3[@]}" run --rm --no-deps app python src/manage.py createsuperuser`.

Démarrer la V3 avec `"${v3[@]}" up -d --build --wait proxy`. Dans
`/admin/`, désigner un propriétaire, vérifier les affectations et tester
la première caisse à `/succursales/1/` avant de reprendre les écritures.

**Essai du 15 novembre 2026.** Les exports de la V2 (`v2.0.0`) et de la V3
étaient identiques. L’import a conservé huit clients, neuf transactions,
cinq comptes, une annulation et une fusion. Le client fictif `-1` est
exclu de `balances`, ce qui explique les sept clients du CSV. L’empreinte
du fichier SQLite est restée identique.

## En cas d’écart

Maintenir les écritures suspendues et conserver les deux états pour le
diagnostic. Avant toute nouvelle écriture, on peut reprendre la version
précédente avec une copie de la sauvegarde vérifiée. Après la reprise des
ventes, cette sauvegarde ne contient plus toutes les opérations. Réconcilier
les données avant tout retour en arrière.
