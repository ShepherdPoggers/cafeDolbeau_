# Café Dolbeau — version 5

**Application V5** · [https://cafedolbeau.sheperdpoggers.com](https://cafedolbeau.sheperdpoggers.com)

Café Dolbeau permet aux employés de gérer les fiches clients, les cartes
prépayées et la fidélité commune à toutes les succursales. La V5 ajoute
des promotions à étampes et le suivi de leur coût théorique en cafés.

## Auteurs

- DESA07010400, Desbiens, Anthony
- SHEE15060600, Shepherd, Elliot

## Démarrage local

Depuis la racine du dépôt, avec Docker Desktop ou Docker Engine, Compose
v2 et Buildx, démarrer le proxy et ses dépendances.

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-v5-local up -d --build --wait proxy
```

Ouvrir [la connexion locale](http://127.0.0.1:8000/connexion/).
[La sonde de santé](http://127.0.0.1:8000/healthz) vérifie aussi PostgreSQL.
Le projet `cafe-v5-local` possède ses propres volumes. Le service `secrets`
génère les valeurs manquantes et `init` applique les migrations et collecte
les fichiers statiques. Le proxy écoute uniquement sur la boucle locale.
Cette commande ne démarre aucun tunnel. Utiliser un terminal sans variables
de production qui remplaceraient les valeurs de [l’exemple](.env.example).

## Comptes de démonstration

Sur une **base locale neuve**, exécuter une seule fois la
[commande de démonstration](src/CafeDolbeau/management/commands/donnees_v3.py)
conservée depuis la V3.

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-v5-local exec app python src/manage.py donnees_v3
```

La commande affiche les adresses des caisses et **le mot de passe aléatoire
commun** aux comptes locaux. Le conserver à part. Une seconde exécution est
refusée pour protéger les données existantes. Les comptes de correction du
site public sont transmis séparément.

| Compte | Rôle | Succursales accessibles |
| --- | --- | --- |
| `demo_proprietaire` | Propriétaire | Tout le réseau, sans affectation requise |
| `demo_gerant_centre_nord` | Gérant | Centre et Nord |
| `demo_gerant_sud` | Gérant | Sud |
| `demo_barista_centre` | Barista | Centre |
| `demo_barista_nord` | Barista | Nord |
| `demo_barista_sud` | Barista | Sud |
| `demo_barista_mobile` | Barista | Centre et Sud |
| `demo_inactif` | Barista désactivé | Centre, connexion refusée |

Le jeu contient six clients, trois succursales et trois promotions historiques.
L’offre active à Centre et Nord empêche d’y superposer une nouvelle promotion.
Pour faire une première démonstration de la V5, choisir **Sud** aujourd’hui.
Une autre offre historique y est prévue dans 30 jours.

## Promotions du devoir 5

1. Se connecter avec `demo_gerant_sud` et ouvrir
   [l’administration](http://127.0.0.1:8000/admin/). Ajouter au Sud une
   promotion limitée à aujourd’hui qui donne trois étampes par achat direct.
2. Ouvrir la caisse du Sud, choisir **[Démo V3] Camille Roy**, qui dispose
   déjà de crédits, et acheter un café directement. La fidélité du
   client augmente de trois étampes, dont deux bonus. Utiliser un crédit
   prépayé n’ajoute aucune étampe.
3. Consulter les [rapports](http://127.0.0.1:8000/rapports/) pour le Sud à
   la date du jour. Vérifier les deux bonus dans le rapport et dans la feuille
   **Promotions** de l’export Excel. Au seuil de dix, ils représentent 0,2
   café théorique. Annuler l’achat et vérifier le retrait des deux bonus.
4. Pour démontrer la récurrence réseau, utiliser `demo_proprietaire` et une
   période sans offre historique, par exemple du 15ᵉ au 29ᵉ jour après le
   chargement. Choisir un jour de semaine et le nombre d’étampes. En cas de
   chevauchement avec une offre limitée V5, le choix du café prévaut sur
   le choix par défaut. Les bonus ne se cumulent pas.

| Demande | Décisions et cas vérifiés |
| --- | --- |
| 2.1 — Configurer et arrêter | [Droits et chevauchement](docs/adr/0018-PROMOTIONS_CONFIGURABLES.md), [dates](docs/adr/0027-DEBUT_PROMOTION.md), [modification](docs/adr/0028-MODIFICATION_PROMOTION.md) |
| 2.2 — Fidélité commune | [Étampes](docs/adr/0019-FIDELITE_PROMOTIONS.md), [crédits et achat mixte](docs/adr/0026-CREDITS_ET_TRACE_PROMOTION.md), [annulation après consommation](docs/adr/0029-ANNULATION_BONUS.md) |
| 2.3 — Rapports | [Bonus nets et équivalent théorique au seuil de l’achat](docs/adr/0020-COUT_PROMOTIONS.md) |
| 2.4 — Limites | [Aucun paiement, rabais monétaire, accès client ou envoi promotionnel](docs/adr/0033-PERIMETRE_PROMOTIONS.md) |

Les [tests des promotions](src/CafeDolbeau/test/test_promotions_etampes.py)
couvrent notamment les refus d’accès, la récurrence, les achats concurrents
et le rapport réseau. Le [test du parcours de démonstration](src/CafeDolbeau/test/test_donnees_v3.py)
vérifie aussi la création des deux offres sur le jeu historique.
Les [tests d’authentification](src/CafeDolbeau/test/test_auth.py)
vérifient les accès anonymes.

## Soldes et arrêt local

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-v5-local exec -T app python src/manage.py balances
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-v5-local stop
```

Ajouter `--succursale ID` à `balances` pour limiter la sélection aux clients
ayant effectué une opération dans cette succursale. Les soldes restent ceux
du réseau. La commande `stop` conserve les volumes. Pour redémarrer, reprendre
la commande de démarrage sans recharger les données de démonstration.

### Persistance et dépannage de PostgreSQL

Pour retrouver les données, redémarrer avec le même nom de projet
(`cafe-v5-local`). Conserver ensemble les volumes `postgres_data` et
`runtime_secrets`. Le premier contient la base, le second les secrets
utilisés au démarrage.

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-v5-local ps -a
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-v5-local logs --tail 50 db init app
```

Au démarrage, `secrets` et `init` doivent se terminer avec le code 0.
Les services `db`, `app` et `proxy` doivent ensuite être en bonne santé.
En cas de refus d’authentification PostgreSQL, vérifier le projet, les
volumes et les variables du terminal. PostgreSQL conserve le mot de passe
de sa première initialisation. Rétablir la configuration d’origine sans
régénérer les secrets ni supprimer les volumes.

## Développer avec Django hors de Docker

Pour utiliser le rechargement automatique de Django, démarrer une base
de développement distincte avec [Compose pour le développement](docker/compose.dev.yaml).
Dans un terminal Bash dédié, activer l’environnement virtuel Python.
Définir et exporter `SECRET_KEY` et `POSTGRES_PASSWORD` avec des valeurs
privées réservées à ce projet. Les conserver pour les prochains démarrages.
Si le proxy local occupe le port 8000, l’arrêter dans son terminal d’origine.

```bash
python -m pip install -r requirements.txt
docker compose --env-file .env.example -f docker/compose.yaml -f docker/compose.dev.yaml -p cafe-v5-dev up -d --build --wait db
export DJANGO_SETTINGS_MODULE=config.settings_development DJANGO_LOAD_DOTENV=false
export CAFE_DB_ENGINE=postgresql POSTGRES_DB=cafe_dolbeau POSTGRES_USER=cafe_dolbeau
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT="${POSTGRES_DEV_PORT:-5432}"
python src/manage.py migrate
python src/manage.py runserver
```

Le port PostgreSQL est accessible uniquement sur la boucle locale.
La [configuration de développement](src/config/settings_development.py)
active le débogage par défaut. Fermer ce terminal après la séance pour
éviter de réutiliser ses variables avec la pile de démonstration.

## Tests

À la racine, lancer la suite Django sur PostgreSQL de test, puis les tests
JavaScript. Le service `tests` enchaîne les deux avec [docker/test.sh](docker/test.sh).

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-d5-validation --profile test run --build --rm tests
```

Pour les [protections du dépôt](docs/hooks.md) et l’infrastructure, utiliser
Bash sous Linux ou WSL, Python 3.12, Git et Docker avec Compose.

```bash
python3 -m unittest discover -s scripts/tests -p test_protections.py -v
python3 scripts/verifier_fichiers_proteges.py
D5_DOCKER_TESTS=1 TLS_DOCKER_TESTS=1 python3 -m unittest discover -s infra/tests -v
```

Pour vérifier Terraform 1.11.4, utiliser une copie sans état ni configuration
de production. L’initialisation nécessite les fournisseurs disponibles.

```bash
terraform fmt -check -recursive infra
for module in infra/bootstrap infra/app; do
  terraform -chdir="$module" init -backend=false -input=false -lockfile=readonly &&
  terraform -chdir="$module" validate &&
  terraform -chdir="$module" test || exit 1
done
```

## Tester la restauration RDS depuis VS Code

Dans le terminal intégré à la racine du dépôt, avec Python 3 et AWS CLI v2
connecté au compte prévu, remplacer `NUMERO_DU_COMPTE` par les 12 chiffres.

```bash
python3 infra/scripts/tester-b8.py --compte NUMERO_DU_COMPTE
```

Le [test B8](docs/deploiement.md#tester-b8-depuis-le-terminal) relève les
soldes et les comptages via SSM, attend la sauvegarde puis demande de taper
`RESTAURER` pour créer la copie privée facturable. Il compare les résultats
et enregistre un rapport dans `.deploy/`. Ajouter `--verifier` pour tester
uniquement les accès en lecture et le relevé.

## Documentation

- [Déploiement V5, budget, procédures et preuves](docs/deploiement.md)
- [Récupération d'une ou deux EC2 supprimées](docs/deploiement.md#récupérer-une-ou-deux-ec2-supprimées)
- [Restauration d'une copie RDS](docs/deploiement.md#sauvegardes-et-restauration)
- Rétrospectives [V1](docs/retrospection-V1.md), [V2](docs/retrospection-V2.md) et [V4](docs/retrospection-V4.md)
- [Conception et règle de calcul](docs/conception.md#programme-de-fidélité)
- [Décisions d’architecture](docs/adr/)
- [Consignes de l’agent](AGENTS.md) et [journal du devoir 5](AI-USAGE.md#devoir-5)
- [Migrations historiques de la V1 à la V3](docs/migration.md)
