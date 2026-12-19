# Déploiement V5 de Café Dolbeau

L’adresse communiquée par l’équipe est [cafedolbeau.sheperdpoggers.com](https://cafedolbeau.sheperdpoggers.com).
Ce guide décrit la cible du dépôt. La section [Vérification](#vérification)
distingue les résultats locaux des preuves à recueillir sur le déploiement.

| Situation | Point de départ | Mode du lanceur |
| --- | --- | --- |
| Première installation, sans données du D4 | [Préparer les accès](#préparer-les-accès), puis [installer la V5](#refaire-le-déploiement-à-partir-de-zéro) | `fresh` |
| D4 en service avec PostgreSQL sur EC2 | [Vérifier le rôle du D4](#mettre-à-jour-le-rôle-du-d4), puis [lancer le transfert](#refaire-le-déploiement-à-partir-de-zéro) | `initial` |
| V5 en service | [Mettre à jour les deux instances](#mise-à-jour) | `rolling` |
| Exécution interrompue | [Identifier la dernière étape exécutée](#reprise-après-une-interruption) | Reprise selon le diagnostic |

[Architecture](#diagramme-de-déploiement) · [Budget](#budget-et-crédits) ·
[Revue du plan](#revue-du-plan) · [Restauration](#sauvegardes-et-restauration) ·
[Preuves B1 à B10](#preuves-par-exigence) · [Après la correction](#après-la-correction)

## Diagramme de déploiement

```text
Internet → Cloudflare (proxy HTTPS, Full strict)
                      │
           ALB public, certificat ACM
           HTTP 80 → HTTPS 443
           contrôle GET /healthz
              ┌───────┴───────┐
              ▼               ▼
       EC2 1, zone A    EC2 2, zone B
         t3.micro         t3.micro
       Nginx :8080      Nginx :8080
       Django           Django
       statiques        statiques
              └───────┬───────┘
                      ▼ TLS 5432
             RDS PostgreSQL 17
         db.t3.micro privé, Single-AZ
         données et sessions communes
          sauvegardes automatiques
```

L’ALB est le seul point d’entrée public dans AWS. Après la bascule, le groupe
des EC2 accepte uniquement le port 8080 depuis le groupe de l’ALB. SSH est
fermé. Les opérations passent par SSM. Le groupe RDS accepte uniquement le
port 5432 depuis le groupe des EC2. Les IP publiques des instances servent
aux connexions sortantes. Il n’y a ni passerelle NAT, ni Auto Scaling, ni
réplique. Une panne de la base reste un risque pour les deux caisses.

Le groupe de l’ALB limite ses sorties aux cibles sur 8080. Les EC2 utilisent
HTTPS pour SSM, S3 et les téléchargements, HTTP pour les dépôts Ubuntu et
le port 5432 pour RDS. Les deux sous-réseaux privés de la base se trouvent
dans des zones différentes. Le stockage RDS est chiffré.

Le [manifeste V5](../docker/compose.d5.yaml) lance Django et Nginx sur
chaque EC2. Le profil `tools` contient un client PostgreSQL pour les opérations
ponctuelles. La base du [développement local](../README.md#démarrage-local)
reste séparée de RDS.

## Budget et crédits

Notre budget est de **0 $ US à payer**. L’estimation fournie dans la section 6
du devoir est de **60 à 80 $ US de crédits par mois** pour l’ensemble, soit
**40 à 55 $ US de crédits jusqu’au 22 décembre** pour la période prévue au
cours. Ces chiffres ne mesurent ni le solde ni les dépenses du compte.

Avant de créer les ressources, relever les crédits dans *Billing and Cost
Management → Credits*. Sous 60 $ US, compléter les activités du guide AWS
ou contacter l’enseignant. Refuser toute mise à niveau payante et arrêter
si un paiement est demandé. Suivre les dépenses des EC2, des volumes, des
IPv4, de l’ALB et de RDS jusqu’à la fin de la correction. Prévoir aussi le
coût temporaire de la restauration. Conserver les tailles micro et RDS
Single-AZ. Vérifier l’admissibilité effective du compte et de la région.

## Préparer les accès

Les commandes se lancent dans **Bash**, à la racine du clone sauf indication
contraire. Remplacer les exemples par les valeurs du dépôt et du compte visés.
Pour un déploiement existant, conserver le dépôt, le bucket, l’état Terraform,
le domaine, les clés et les secrets déjà utilisés.

### Poste de travail et runner

| Où | Outils et accès |
| --- | --- |
| Poste de travail | Git, Python 3.12, GitHub CLI, curl, [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) et [Terraform 1.11.4](https://developer.hashicorp.com/terraform/install). Accès administrateur au dépôt, à la zone DNS Cloudflare et au compte AWS pour l’amorçage. |
| Runner GitHub Actions | Linux x64, Git, Python 3.12, AWS CLI v2, [Docker Engine](https://docs.docker.com/engine/install/ubuntu/), Compose v2 et Buildx. Le workflow sélectionne Terraform 1.11.4. |

Sous Windows, utiliser [Ubuntu sous WSL2](https://learn.microsoft.com/en-us/windows/wsl/install)
avec [l’intégration Docker](https://docs.docker.com/desktop/features/wsl/).
Sous macOS, garder le poste de travail natif et prévoir un runner Linux x64
distinct. Vérifier sur le runner que `uname -sm` indique `Linux x86_64` et que
`docker info`, `docker compose version` et `docker buildx version` fonctionnent
avec le compte qui exécutera les tâches.

### Dépôt et identité AWS

Créer ou sélectionner le dépôt GitHub de l’équipe avec `main` comme branche
de déploiement. Se connecter avec `gh auth login`. Si nécessaire, cloner le
dépôt avec `gh repo clone PROPRIETAIRE/DEPOT` et entrer dans le dossier créé.
Depuis la racine, vérifier le dépôt et relever les identifiants numériques.

```bash
git remote -v
gh auth status
export CAFE_REPO='PROPRIETAIRE/DEPOT'
gh repo set-default "$CAFE_REPO"
export CAFE_OWNER_ID=$(gh api "repos/$CAFE_REPO" --jq '.owner.id')
export CAFE_REPO_ID=$(gh api "repos/$CAFE_REPO" --jq '.id')
gh api "repos/$CAFE_REPO" --jq '{depot: .full_name, proprietaire_id: .owner.id, depot_id: .id, branche: .default_branch}'
```

Pour l’amorçage, ouvrir une session temporaire AWS dans la région `us-east-2`.
Avec un profil IAM Identity Center déjà configuré, utiliser `aws sso login`
avec ce profil. Sinon, le parcours utilisé par l’équipe repose sur un profil
de connexion et un profil compatible avec Terraform.

```bash
aws login --profile cafedolbeau-console
aws configure set credential_process 'aws configure export-credentials --profile cafedolbeau-console --format process' --profile cafedolbeau-bootstrap
aws configure set region us-east-2 --profile cafedolbeau-bootstrap
export AWS_PROFILE=cafedolbeau-bootstrap
aws sts get-caller-identity
export CAFE_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
```

Contrôler le compte et le rôle retournés. Garder les identifiants temporaires
privés. Si le D4 existe, passer directement à la
[mise à jour de son rôle](#mettre-à-jour-le-rôle-du-d4).

### Créer le rôle et le bucket pour une installation neuve

Créer l’environnement `production` dans *Settings → Environments* et
autoriser `main`. Le [module d’amorçage](../infra/bootstrap/main.tf) attend
un sujet OIDC de la forme
`repo:PROPRIETAIRE@OWNER_ID/DEPOT@REPO_ID:environment:production`.
Sur le **nouveau dépôt uniquement**, configurer puis vérifier le sujet.

```bash
gh api --method PUT "repos/$CAFE_REPO/actions/oidc/customization/sub" \
  -H 'X-GitHub-Api-Version: 2026-03-10' \
  --input - <<'JSON'
{"use_default":false,"include_claim_keys":["repo","context"],"use_immutable_subject":true}
JSON
gh api "repos/$CAFE_REPO/actions/oidc/customization/sub"
```

Vérifier que `use_default` vaut `false` et que `repo` et `context` sont
présents. Si la personnalisation est refusée, vérifier les droits du compte
sans élargir la relation de confiance IAM.

Choisir un nom de bucket unique et le conserver pour toutes les reprises.
La commande suivante est réservée au premier amorçage.

```bash
export CAFE_STATE_BUCKET="cafedolbeau-state-${CAFE_ACCOUNT_ID}-$(python3 -c 'import secrets; print(secrets.token_hex(4))')"
printf '%s\n' "$CAFE_STATE_BUCKET"
python3 infra/scripts/bootstrap.py \
  --state-bucket "$CAFE_STATE_BUCKET" \
  --region us-east-2 \
  --repository "$CAFE_REPO" \
  --owner-id "$CAFE_OWNER_ID" \
  --repository-id "$CAFE_REPO_ID"
```

Le [script d’amorçage](../infra/scripts/bootstrap.py) crée ou configure le
bucket privé, chiffré et versionné. Il initialise `bootstrap/terraform.tfstate`
et appelle `terraform apply` en mode interactif. Ce premier parcours ne
sauvegarde pas le plan et ne lance pas automatiquement Access Analyzer.
Vérifier le compte, le sujet OIDC, les politiques et les créations proposées
avant de saisir `yes`. Arrêter si les permissions ne peuvent pas être validées.
Récupérer ensuite l’ARN du rôle avec
`terraform -chdir=infra/bootstrap output -raw github_role_arn`, puis passer à
la [configuration de production](#configurer-la-production).

### Mettre à jour le rôle du D4

Pour une migration du D4, réutiliser les [identifiants du dépôt et le profil AWS](#dépôt-et-identité-aws)
ainsi que le bucket existant. Vérifier que les permissions couvrent ALB,
ACM, RDS et Access Analyzer. Si le rôle doit évoluer, préparer le plan en
conservant la relation de confiance et le nom du rôle.

```bash
export CAFE_STATE_BUCKET='NOM_DU_BUCKET_D4_EXISTANT'
python3 infra/scripts/bootstrap.py \
  --state-bucket "$CAFE_STATE_BUCKET" --region us-east-2 \
  --repository "$CAFE_REPO" --owner-id "$CAFE_OWNER_ID" \
  --repository-id "$CAFE_REPO_ID" --plan-existing
```

Le script vérifie le compte et l’état existant. Il sauvegarde une copie
privée de l’état dans `.deploy/bootstrap-IDENTIFIANT/` et contrôle le plan
avec [Access Analyzer](../infra/scripts/validate-policies.py). Il refuse
les créations, suppressions et remplacements. Après validation du plan et
des permissions, l’opérateur autorisé applique le fichier indiqué par le
script avec le même profil.

```bash
terraform -chdir=infra/bootstrap apply -input=false /CHEMIN/ABSOLU/DU/PLAN/bootstrap.tfplan
```

### Configurer la production

Dans *Settings → Environments → production*, renseigner les variables
suivantes. Le [workflow](../.github/workflows/deploy.yml) utilise ce seul
environnement pour calculer et appliquer les plans.

| Variable | Valeur |
| --- | --- |
| `AWS_REGION` | `us-east-2` |
| `AWS_ROLE_ARN` | ARN du rôle GitHub obtenu à l’amorçage |
| `TF_STATE_BUCKET` | Nom du bucket privé sans le préfixe `s3://` |
| `PUBLIC_DOMAIN` | Nom DNS du site, par exemple `cafe.example.com`, sans protocole ni chemin |
| `SSH_ALLOWED_CIDRS` | Liste JSON des IPv4 autorisées en `/32`, par exemple `["203.0.113.10/32"]` |
| `SSH_PUBLIC_KEY` ou `SSH_PUBLIC_KEYS` | Une clé publique sur une ligne ou un tableau JSON de clés publiques. Terraform les exige aussi en mode `fresh`, même si SSH reste fermé. |
| `RDS_ENGINE_VERSION` | Version mineure PostgreSQL 17 disponible dans la région pour `db.t3.micro`. Si elle manque, le lanceur demande la version vérifiée et l’enregistre. |
| `RDS_PASSWORD_VERSION` | `1` au départ. Incrémenter uniquement lors d’une rotation coordonnée. |
| `ACM_READY` | `false` avant émission du certificat. Le lanceur passe la valeur à `true` après confirmation. |

Pour un nouveau projet sans clé, utiliser `ssh-keygen -t ed25519` sur le
poste de travail et choisir un nom de fichier inédit. Copier uniquement le
contenu du fichier public `.pub` dans la variable GitHub. Pour le D4, garder
les clés et les adresses autorisées existantes.

Enregistrer séparément deux **secrets** dans ce même environnement.
`SECRET_KEY` exige au moins 32 caractères. `POSTGRES_PASSWORD` exige 32 à
128 caractères parmi les lettres ASCII, les chiffres et `_+=.!-`. Pour une
installation neuve, générer ces valeurs dans un gestionnaire de mots de passe.
Pour un transfert, conserver les valeurs du D4. Si elles sont incompatibles,
faire valider une rotation avant la bascule. Conserver les mêmes secrets
entre la revue d’un plan et son application.

### Démarrer le runner

Dans *Settings → Actions → Runners → New self-hosted runner*, choisir Linux
x64. Sur la machine du runner, utiliser un compte ordinaire et un répertoire
distinct du dépôt. Suivre les commandes **Download** et **Configure** affichées
par GitHub, vérifier l’empreinte SHA-256 de l’archive et garder le jeton
d’enregistrement privé. Conserver les étiquettes `self-hosted`, `linux` et `x64`.

Dans ce terminal seulement, retirer les identifiants d’amorçage pour que le
workflow utilise son rôle OIDC, puis démarrer le runner depuis son répertoire.

```bash
unset AWS_PROFILE AWS_DEFAULT_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN AWS_CONFIG_FILE AWS_SHARED_CREDENTIALS_FILE
./run.sh
```

Vérifier le statut **Idle** dans GitHub. Garder ce terminal ouvert et revenir
au poste de travail pour lancer le déploiement.

## Fonctionnement du pipeline

### Revue du plan

Avant chaque nouveau parcours, relire le diff, lancer les [tests](../README.md#tests)
et publier la version retenue sur `main`. Le [lanceur](../infra/scripts/deployer.py)
vérifie que le workflow local correspond à celui de `main`. Il utilise le dépôt
sélectionné par GitHub CLI et fixe la version distante par son SHA. Utiliser
`--repo PROPRIETAIRE/DEPOT` ou `--ref TAG_OU_SHA` pour préciser ces valeurs
au début d’un parcours. Le lanceur ne publie aucune modification locale.

1. Pour chaque phase, GitHub Actions calcule un plan avec `apply=false`.
   Les [précontrôles](../infra/scripts/preflight-d5.py) vérifient notamment
   l’état de départ et la disponibilité des types d’instances. Le
   [contrôle du plan](../infra/scripts/check-plan.py) protège les EC2, EBS
   et RDS. Access Analyzer contrôle les politiques. Toute erreur bloque la suite.
2. Le lanceur télécharge le paquet `plan-d5` contenant `d5.tfplan`, `plan.txt`
   et `review.json`. Lire le plan complet, vérifier le SHA, le mode et les
   ressources touchées. **Entrée confirme la vérification affichée.**
   Répondre `non` ou `n` pour s’arrêter en conservant le suivi. Les mots
   indiqués aux différentes étapes restent acceptés ([ADR-0025](adr/0025-CONFIRMATIONS_DEPLOIEMENT.md)).
3. Après confirmation, une seconde exécution applique le plan sauvegardé.
   Le [contrôle de la revue](../infra/scripts/check-review-gate.py) vérifie
   l’origine, l’ID du plan, l’empreinte, le SHA, les options et la configuration.
   Le paquet expire après un jour. Si le plan a expiré ou si l’état a changé,
   faire calculer et relire un nouveau plan avant de poursuivre.

### Configuration et migrations communes

Pour chaque phase qui déploie l’application, le workflow construit une fois
les images Django et Nginx pour les deux machines. Il [prépare le paquet commun](../infra/scripts/prepare-d5.py)
avec le certificat RDS et `runtime.conf`. Les EC2 le reçoivent via S3 privé
et chiffré, puis vérifient les empreintes et les identifiants des images.
Le paquet S3 expire après un jour. Les copies locales restent dans un dossier
réservé à root (0700), avec `runtime.conf` en 0600. Terraform reçoit le mot
de passe RDS par une variable éphémère et le champ en écriture seule
`password_wo`. Garder les fichiers privés hors des journaux et de Git.

Selon l’[ADR-0031](adr/0031-CONFIGURATION_COMMUNE.md), les deux instances
utilisent la même clé Django et les sessions enregistrées dans RDS. L’affinité
de session de l’ALB est désactivée. Chaque instance collecte les fichiers
statiques de sa version. Nginx transmet les sondes au domaine autorisé.
La [sonde Django](../src/CafeDolbeau/views/views_sante.py) exécute `SELECT 1`
et renvoie 503 si PostgreSQL est indisponible.

Le [coordinateur](../infra/scripts/deploy-d5.py) lance
[`migrate_deployment --release SHA`](../src/CafeDolbeau/management/commands/migrate_deployment.py)
sur EC2 1 avant d’activer les conteneurs. Un verrou PostgreSQL non bloquant
refuse une deuxième migration simultanée. Seul un succès inscrit le SHA
sous `d5_deployment` dans `django_migrations`. Une reprise du même SHA
ignore les migrations déjà réussies. Les serveurs web ne les lancent jamais
au démarrage ([ADR-0030](adr/0030-MIGRATIONS_UNIQUES.md)).

## Refaire le déploiement à partir de zéro

Une fois les [accès préparés](#préparer-les-accès), exécuter **une seule**
des deux commandes ci-dessous. Si le D4 existe, attendre l’annonce de sa
correction et vérifier les [conditions du transfert](#transférer-les-données-du-d4)
avant de commencer. Le lanceur guide ensuite chaque phase.

| Situation | Commande depuis la racine | Phases du workflow |
| --- | --- | --- |
| Aucun D4, état applicatif vide | `python3 infra/scripts/deployer.py --mode fresh` | `fresh_prepare` → `fresh` → `rolling` |
| D4 existant à transférer | `python3 infra/scripts/deployer.py --mode initial` | `prepare` → `cutover` → `rolling` |

### Préparer le réseau et le certificat

1. Vérifier le [plan](#revue-du-plan). En mode `fresh_prepare`, Terraform
   crée le réseau, les deux EC2, l’ALB, le certificat ACM et RDS. En mode
   `prepare`, il conserve l’EC2, le disque, le sous-réseau et les accès du
   D4 pendant la création des nouvelles ressources. Le site reste en service.
2. À la pause du lanceur, ajouter les CNAME de validation ACM indiqués dans
   le résumé Actions en mode **DNS only** dans Cloudflare. Garder ces
   enregistrements pour le renouvellement. Conserver le routage actuel du site.
3. Attendre l’état `ISSUED` avant de confirmer. Le lanceur enregistre
   `ACM_READY=true` et relance la phase de préparation pour activer HTTPS
   sur l’ALB. Revoir ce nouveau plan. Suivre ensuite la branche correspondant
   au mode choisi.

### Initialiser une base neuve

**Mode `fresh` uniquement.** À la confirmation `INITIALISER`, le coordinateur
vérifie l’absence de relations applicatives dans RDS, lance les migrations
et démarre les deux cibles en maintenance. Cette [installation neuve](adr/0022-INSTALLATION_D5_NEUVE.md)
ne charge aucune donnée de démonstration et ne constitue pas une preuve du
transfert B4. Ne jamais vider une base ou un état pour rendre ce mode possible.
Passer directement à [l’ouverture du site](#ouvrir-le-site).

### Transférer les données du D4

**Mode `initial` uniquement.** Avant de confirmer `BASCULER`, annoncer la
maintenance, suspendre les tâches
externes qui écrivent dans la base et relire la [procédure de reprise](#reprise-après-une-interruption).
Vérifier la pile source `cafedolbeau_`, un seul conteneur `db` et un seul
`app`, PostgreSQL 17, la base et le rôle `cafe_dolbeau` ainsi que la commande
`balances`. En cas d’écart, faire valider l’adaptation avant de poursuivre.

1. Le [script de transfert](../infra/scripts/cutover-d5.sh) vérifie que le
   schéma `public` de RDS ne contient aucune table et que le client
   PostgreSQL est disponible avant d’arrêter le site.
   Il arrête le tunnel, Nginx et Django du D4 et laisse la base source ouverte
   pour la sauvegarde.
2. Il produit `source.dump`, les comptages des tables publiques et
   `balances-before.csv` avec l’image du D4. Il restaure dans RDS avec
   `pg_restore --single-transaction --exit-on-error --no-owner --no-acl`.
3. Il compare `counts-before.txt` à `counts-after.txt` et
   `balances-before.csv` à `balances-after.csv`. Tout écart bloque la suite.
   Après succès, il arrête PostgreSQL du D4 en préservant son volume,
   désactive le minuteur Certbot et écrit `cutover-verified.txt`.
4. Terraform adapte la première EC2 sur place et retire les entrées publiques
   et SSH du D4. Le coordinateur attend SSM et applique les migrations.
   [La vérification après migration](../infra/scripts/deploy-d5.sh) compare
   `balances-after-migrations.csv` au CSV initial. Elle enregistre aussi
   `counts-after-migrations.txt` et `restore-time.txt` avant réouverture.

Les preuves restent sur EC2 1 dans le dossier indiqué par le reçu, sous
`/opt/cafedolbeau/d5/backups/`. Conserver les fichiers et la version de
l’application pour le [test de restauration](#sauvegardes-et-restauration).
Les CSV contiennent des données clients. Ne partager que les résultats
anonymisés des comparaisons.

### Ouvrir le site

Les deux cibles doivent être saines et en maintenance. Les pages de caisse
renvoient alors 503, tandis que `/healthz` et les statiques restent accessibles.

À la pause DNS, faire pointer le CNAME public vers le nom DNS de l’ALB
indiqué dans Actions. Activer le proxy Cloudflare et **Full (strict)**.
Exclure `/healthz` et toutes les pages dynamiques et authentifiées du cache.

Remplacer les deux exemples ci-dessous. Vérifier le certificat et la
réponse HTTPS directement sur l’ALB, puis sur le domaine public. Le
dernier appel doit rediriger HTTP vers HTTPS.

```bash
DOMAINE='cafe.example.com'
DNS_ALB='DNS_ALB_DU_RESUME'
curl --fail --include --connect-to "$DOMAINE:443:$DNS_ALB:443" "https://$DOMAINE/healthz"
curl --fail --include "https://$DOMAINE/healthz"
curl --head "http://$DNS_ALB/"
```

Exiger HTTP 200, `Cache-Control: no-store`, `X-Cafe-Release` égal au SHA
attendu et `X-Cafe-Maintenance: 1` sur les deux réponses HTTPS. Confirmer
`DNS-VERIFIE` puis `OUVRIR` seulement après ces contrôles.

Le lanceur déclenche `rolling` avec `confirm_open=true` pour le même SHA.
Il retire la maintenance [une instance à la fois](#mise-à-jour).
Vérifier que `X-Cafe-Maintenance` vaut désormais `0`.

**Première installation sans D4.** Créer le premier administrateur en session
SSM sur une EC2 avec cette commande interactive. Saisir le mot de passe
uniquement dans l’invite prévue.

```bash
sudo bash -c 'cd /opt/cafedolbeau/d5/current && docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml run --rm --no-deps tools python src/manage.py createsuperuser'
```

Désigner le propriétaire et configurer les succursales, les comptes du
personnel et leurs affectations. Vérifier la connexion et une opération de
caisse avant de donner accès aux utilisateurs.

## Mise à jour

Pour une V5 déjà en service, vérifier les deux cibles, le runner et la
[configuration de production](#configurer-la-production). Le schéma doit
rester compatible avec l’ancienne version pendant la transition. Une migration
incompatible exige une maintenance planifiée. Après revue et publication du
code, lancer la commande suivante, puis [examiner le plan](#revue-du-plan).

```bash
python3 infra/scripts/deployer.py --mode rolling
```

Le précontrôle exige deux cibles saines et un domaine public qui répond sur
`/healthz` avec un en-tête de version. Après la préparation du paquet et les
[migrations communes](#configuration-et-migrations-communes), le coordinateur
suit l’[ADR-0032](adr/0032-MISE_A_JOUR_SUCCESSIVE.md).

1. Vérifier que l’autre cible est saine, désinscrire la première et attendre
   la fin des requêtes en cours.
2. Arrêter les anciens conteneurs, collecter les statiques, démarrer Django
   puis Nginx et vérifier la santé locale.
3. Réinscrire la cible et attendre que l’ALB la déclare saine avant de traiter
   la seconde. Une erreur interrompt la séquence.
4. Contrôler les deux cibles et la [version servie par l’ALB et le domaine](../infra/scripts/verify-d5.py).
   Vérifier la continuité de la session et l’affichage des statiques.

## Reprise après une interruption

Conserver les identifiants Actions et SSM, l’état Terraform et
`.deploy/parcours-d5.json`. Relever la dernière étape réussie et le SHA.
Une erreur d’ouverture peut survenir après un transfert réussi. En cas
de doute, vérifier l’historique dans Actions avant toute relance.

### Suivi et plans

| Situation constatée | Action |
| --- | --- |
| Suivi en cours ou réponse `non` avant application | Relancer `python3 infra/scripts/deployer.py` sans options pour reprendre l’étape enregistrée. Après un parcours terminé, cette commande peut lancer une nouvelle mise à jour. |
| Demande envoyée, ID inconnu (`dispatching`) | Retrouver l’exécution avec `gh run list` et vérifier le dépôt, le titre, le SHA et le type de tâche. Après identification certaine, renseigner son ID dans `run`, retirer `dispatching` et conserver `run_kind`, `plan_run` et `approved_digest`. Un suivi ancien sans `run_kind` exige une vérification manuelle. |
| Plan échoué sans approbation ni application | Une fois la cause corrigée, utiliser `python3 infra/scripts/deployer.py --retry-plan`. Seul `plan` doit avoir échoué, avec `approved` et `apply` ignorés. |
| Application Terraform échouée à la première préparation | Vérifier les ressources déjà créées et l’état conservé. Après correction, utiliser `python3 infra/scripts/deployer.py --replan-prepare` uniquement à l’étape `prepare` du parcours `initial` ou `fresh`. Ne pas réutiliser le plan précédent. |

Les deux options de reprise d’un échec vérifient l’exécution distante,
archivent le suivi et demandent une nouvelle revue. Elles conservent le SHA
initial par défaut. Ajouter `--ref main` uniquement si la correction a été
relue et publiée sur cette branche.

- **Accès AWS refusé.** Un `AccessDenied` sur RDS ou ALB peut indiquer que le
  [rôle du D4](#mettre-à-jour-le-rôle-du-d4) n’a pas été mis à jour. Pour
  `FreeTierRestrictionError`, vérifier le type, les crédits et la rétention
  autorisée. Garder les sauvegardes actives.
- **HTTP 403 sur `/healthz`.** Rechercher l’événement Cloudflare à l’aide de
  l’heure et du Ray ID, pour le client `CafeDolbeau-Deployment/1.0`. Vérifier
  la règle en cause et refaire le contrôle public. Le refus bloque l’ouverture,
  même si l’ALB répond directement.

### Récupération après application

- **Avant le reçu de transfert**, conserver la source et la sauvegarde.
  Pour une cible non vide, faire valider sa récupération ou l’utilisation
  d’une nouvelle cible vide. Ne jamais purger la base. Un redémarrage du D4
  exige d’avoir confirmé qu’aucune nouvelle écriture utilisateur n’a eu lieu
  sur RDS.
- **Après `cutover-verified.txt` et avant `rolling`**, conserver les répertoires
  de la version sur les deux EC2. Dans le workflow *Déployer sur EC2* sur
  `main`, demander un plan `cutover` avec le SHA original dans `ref`,
  `apply=false` et `resume_release` égal à l’identifiant `SHA-run-tentative`
  du transfert. Après revue, reprendre les mêmes entrées avec `apply=true`,
  `plan_run_id` et `approved_digest` du paquet approuvé. Cette reprise vérifie
  le reçu et réutilise les fichiers locaux sans réimporter les données.
- **Après une initialisation neuve interrompue**, vérifier les tables,
  migrations, cibles et mode de maintenance. Une seconde initialisation sur
  une base déjà peuplée sera refusée.
- **Pendant une mise à jour**, préserver la cible saine. Pour récupérer
  l’autre, vérifier la compatibilité du schéma et le SHA de la version
  précédente. Après validation, retirer et drainer uniquement cette cible,
  exécuter `bash deploy-d5.sh activate` dans `/opt/cafedolbeau/d5/previous`,
  puis la réinscrire et attendre sa santé. Vérifier les deux versions avant
  de poursuivre. Ne pas inverser automatiquement les migrations.
- **Après reprise des écritures**, tout retour au D4 exige de retransférer
  les nouvelles données. Un changement DNS seul ferait perdre ces opérations.

## Sauvegardes et restauration

La [rétention d’un jour](adr/0024-RETENTION_RDS_D5.md) remplace les sept jours
initialement envisagés. La fenêtre de sauvegarde est de 07 h à 07 h 30 UTC.
Contrôler `BackupRetentionPeriod=1`, `PubliclyAccessible=false`,
`StorageEncrypted=true`, la protection contre la suppression et la présence
des sauvegardes.

### Tester B8 depuis le terminal

Depuis la racine du dépôt dans VS Code, utiliser Python 3 et AWS CLI v2 avec
une session valide. La région par défaut est `us-east-2`. Remplacer le compte
fictif par le numéro attendu. La première commande permet de tester le relevé
seul. La seconde effectue le parcours complet, y compris un nouveau relevé.

```bash
python3 infra/scripts/tester-b8.py --compte 123456789012 --verifier
python3 infra/scripts/tester-b8.py --compte 123456789012
```

Le [lanceur](../infra/scripts/tester-b8.py) utilise STS, la lecture des
instances et des sauvegardes RDS, la découverte EC2 et SSM, puis
`ssm:SendCommand` avec `AWS-RunShellScript` et `ssm:GetCommandInvocation`.
La création requiert aussi `rds:RestoreDBInstanceToPointInTime` et le droit
de poser le tag de suivi `CafeB8`. Le mode `--verifier` ne teste pas ces
droits de création. Aucun déploiement du script sur les EC2 n'est nécessaire.

1. Garder le site en ligne et éviter les écritures durant l'étape 2/5.
   Le [relevé](../infra/scripts/releve-b8.sh) exécute deux fois `balances`
   et `evidence-counts.psql` en lecture seule sur une EC2 du projet, autour
   d'un instant UTC donné par PostgreSQL. Si les empreintes diffèrent, la
   création est refusée. Ces contrôles ne verrouillent pas la base.
2. À l'étape 3/5, reprendre les opérations. Le script attend jusqu'à 30 minutes
   que la fenêtre RDS couvre l'instant. Vérifier compte, région, instant et
   cible avant de taper `RESTAURER`. La copie est facturable et conservée.
3. Laisser le terminal ouvert pendant la création puis la comparaison. La
   version de l'application, les soldes et les comptages doivent afficher
   `OK`. Ces contrôles ne comparent pas chaque champ de chaque table. Le
   rapport JSON dans `.deploy/` conserve l'instant, la fenêtre, les empreintes,
   la durée et le résultat. Aucun CSV client n'est rapatrié.
4. Après interruption, relancer la même commande dans le même clone. Le
   lanceur reprend une copie associée au reçu local ou affiche le résultat
   déjà enregistré. Une demande sans cible visible ou une cible sans reçu
   exige de vérifier son état avant tout nouvel essai. Pour un autre test,
   utiliser un nom inédit comme `--cible cafedolbeau-restore-preuve-2`.

La production reste sur sa base. Après vérification, appliquer la procédure
de conservation des preuves et de validation du retrait de la copie décrite
à la fin de [Comparer les données](#comparer-les-données).

### Restaurer dans une instance privée

Après un transfert du D4, reprendre l’instant de `restore-time.txt` enregistré
après migration, avant réouverture. Attendre que `LatestRestorableTime`
couvre cet instant et agir avant expiration de la rétention. Une installation
`fresh` ne génère pas ce reçu. Dans ce cas, prévoir un instant de référence
avec des comptages et soldes relevés durant une pause des écritures.

Depuis un poste autorisé avec AWS CLI configuré, relever le numéro du compte,
la région et un instant UTC compris dans la fenêtre de restauration. Choisir
un identifiant distinct et disponible pour la copie, puis lancer :

```bash
python3 infra/scripts/restaurer-rds.py \
  --compte NUMERO_DU_COMPTE --region us-east-2 \
  --cible cafedolbeau-restore-preuve --instant 2026-12-19T15:30:00Z
```

Remplacer le compte, la région et l'instant par les valeurs vérifiées. Le script
contrôle la source, les sauvegardes et la fenêtre disponible, affiche les détails
et demande de taper `RESTAURER`. Il crée une instance privée et protégée, attend
son état `available`, puis vérifie son réseau et son chiffrement. La création
peut entraîner des frais. Si la commande est interrompue ou si son résultat est
incertain, consulter l'état de la cible dans AWS avant toute nouvelle demande.
Il ne compare pas automatiquement les données et ne bascule pas l'application
vers la copie : ces étapes restent à réaliser séparément.

### Restaurer après suppression de la source RDS

Avant une suppression, relever le `DbiResourceId` et le groupe de sécurité de
la base depuis la console RDS. La procédure exige une sauvegarde automatique
conservée après suppression, un instant encore dans sa fenêtre, ainsi que le
sous-réseau et le groupe de sécurité d'origine. Les sauvegardes conservées
finissent par expirer; un instantané final est distinct et doit être conservé.
La suppression volontaire de production exige la validation du périmètre et
de la procédure de sauvegarde/restauration par l'équipe, selon AGENTS.md.

Une fois la source supprimée et la sauvegarde confirmée dans AWS, lancer :

```bash
python3 infra/scripts/restaurer-rds.py \
  --compte NUMERO_DU_COMPTE --region us-east-2 \
  --source-supprimee DBI_RESOURCE_ID --groupe-rds sg-GROUPE_RDS \
  --cible cafedolbeau-restore-preuve --instant 2026-12-19T15:30:00Z
```

Remplacer toutes les valeurs d'exemple. Le script crée une nouvelle base privée
distincte, sans effacer de données, et vérifie ses protections. Comparer ensuite
ses données à une référence du même instant. La restauration ne remet pas à
elle seule le site en service : la bascule de l'application et la réconciliation
avec Terraform restent à préparer et à valider. Ne pas relancer Terraform en
supposant que la nouvelle instance est déjà gérée par l'ancien état.

### Comparer les données

Contrôler l’adresse, le réseau privé et le chiffrement de la copie. Sur
EC2 1 via SSM, ouvrir le répertoire de la version de référence. Remplacer
`ENDPOINT_RESTAURE` par le nom DNS de la copie et `/CHEMIN_PREUVES` par
le dossier privé des fichiers de référence. Vérifier que les fichiers
de sortie sont nouveaux. Utiliser uniquement les clients ponctuels
ci-dessous, sans migration ni changement des conteneurs actifs.

```bash
set -e
set -C
umask 077
docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml \
  run --rm --no-deps -T -e POSTGRES_HOST=ENDPOINT_RESTAURE tools \
  python src/manage.py balances > /CHEMIN_PREUVES/balances-restaures.csv
docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml \
  run --rm --no-deps -T -e PGHOST=ENDPOINT_RESTAURE dbtools \
  psql -XAt -v ON_ERROR_STOP=1 -f /scripts/evidence-counts.psql > /CHEMIN_PREUVES/counts-restaures.txt
cmp /CHEMIN_PREUVES/balances-after-migrations.csv /CHEMIN_PREUVES/balances-restaures.csv
cmp /CHEMIN_PREUVES/counts-after-migrations.txt /CHEMIN_PREUVES/counts-restaures.txt
```

Les deux commandes `cmp` doivent retourner zéro. En cas d’écart, conserver les preuves
et vérifier l’instant choisi. Comparer à la référence de cet instant, même
si la production a continué à évoluer. Consigner l’instant, la durée et les
résultats. Dès la vérification terminée, faire valider l’identifiant de la
copie, la conservation des preuves et la procédure de sauvegarde et de
restauration, puis supprimer uniquement la copie temporaire pour arrêter
les frais. Le pipeline ne la supprime pas automatiquement.

## Vérification

### Contrôles locaux du 19 décembre 2026

Les [commandes de test](../README.md#tests) ont donné les résultats suivants
sur le dépôt de travail.

| Contrôle | Résultat local |
| --- | --- |
| Django avec PostgreSQL et JavaScript | 374 tests Django et 11 tests JavaScript réussis, y compris le parcours de démonstration |
| État du schéma de démonstration | `makemigrations --check --dry-run` et `migrate --check` réussis |
| Nginx et Django sur la boucle locale | HTTP 200 sur `/healthz`, `/connexion/`, `style.css` et `cafes.js`. HTTP 302 sur `/admin/` et `/rapports/` sans connexion |
| Infrastructure, avec les tests Docker des deux proxys | 145 tests réussis |
| Terraform | Format et validation des deux modules réussis. Fournisseur AWS simulé, 10 tests pour `app` et 3 pour `bootstrap` |
| Protections du dépôt | 20 tests réussis et contrôle des fichiers protégés réussi |

Ces contrôles ont utilisé deux projets Compose isolés, `cafe-v5-local` pour
le démarrage et `cafe-d5-validation` pour les tests. La base de démonstration
ne contenait aucun client lors du contrôle de `balances`. Le parcours avec
les huit comptes a été testé sur la base de test. Les contrôles Terraform
ont utilisé une copie des modules sans backend AWS. Les scripts shell ont
passé les contrôles de syntaxe. Le contrôle ciblé des noms de fichiers et
des formats de clés connus n’a relevé aucun secret manifeste dans les
fichiers suivis. Cette recherche ne garantit pas l’absence de tout secret.

### Exécutions GitHub Actions du 18 décembre 2026

Les journaux du runner de l’équipe permettent de situer les étapes atteintes
avant chaque arrêt. Le [journal de l’équipe](../AI-USAGE.md#incidents-observés-et-corrections)
explique les corrections apportées après ces essais.

| Exécution | Étape | Résultat observé |
| --- | --- | --- |
| [50398458736](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50398458736) | Précontrôles | 371 tests Django, 11 tests JavaScript, contrôle Nginx D5, `terraform validate` et 9 tests Terraform réussis. L’appel `rds describe-db-engine-versions` a échoué avant le calcul du plan. |
| [50403555572](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50403555572) | Préparation | Seconde EC2, certificat ACM et ressources réseau créés. Échec de la création de l’ALB et de la base RDS. |
| [50405860549](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50405860549) | Reprise de la préparation | ALB créé. RDS a de nouveau refusé les sept jours de rétention (`FreeTierRestrictionError`). |
| [50410911029](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50410911029) | HTTPS | Mise en place de HTTPS avant le plan de bascule. |
| [50411058554](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50411058554) | Plan de bascule | Échec du test Terraform `ubuntu_small_encrypted_disk`. Aucun transfert lancé pendant cette exécution. |
| [50414203321](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50414203321) | Contrôle public en phase `rolling` | 10 tests Terraform réussis, puis réponse HTTP 403 sur `/healthz`. La réouverture est restée bloquée. |

La connexion à AWS Sign-In a échoué lors de la validation de la politique
IAM modifiée. Avant de l’appliquer, [recalculer le plan du rôle](#mettre-à-jour-le-rôle-du-d4)
depuis un poste authentifié, vérifier le résultat d’Access Analyzer et relire
le plan. Après la correction du client HTTP, seules les
[réponses simulées](../infra/tests/test_public_health.py) ont été vérifiées.
Le résultat du contrôle public reste à confirmer.

### Preuves par exigence

Les éléments de la dernière colonne restent à confirmer sur le déploiement
réel. Les tests locaux ne permettent pas d’attester la disponibilité publique.

| Exigence | Éléments vérifiés dans le dépôt | Preuve opérationnelle attendue |
| --- | --- | --- |
| B1 | [Ressources Terraform](../infra/app/d5.tf), [configuration et images](../infra/tests/test_d5.py) | Deux EC2 micro, mêmes SHA et identifiants d’images, aucun serveur PostgreSQL dans la pile active |
| B2 | [ALB et listeners](../infra/app/d5.tf), [contrôle de version](../infra/scripts/verify-d5.py) | Domaine HTTPS relié à l’ALB, deux cibles saines, version attendue |
| B3 | [Sonde SQL](../src/CafeDolbeau/views/views_sante.py), [réponses 200 et 503](../src/CafeDolbeau/test/test_production.py), [proxy](../infra/tests/test_d5_proxy.py) | Arrêter une EC2 et montrer que le site et la caisse restent disponibles, puis rétablir les deux cibles |
| B4 | [Bascule et refus des écarts](../infra/tests/test_d5_cutover.py) | RDS privé, comparaison des comptages et des soldes D4, après restauration et après migrations |
| B5 | [Tests du réseau](../infra/app/tests/infrastructure.tftest.hcl) | Entrées 80/443 vers ALB, 8080 depuis ALB, 5432 depuis EC2, SSH fermé |
| B6 | [Session réutilisée par un autre processus](../src/CafeDolbeau/test/test_d5_deployment.py), [collecte locale](../infra/scripts/deploy-d5.sh) | Même session et mêmes statiques sur les deux cibles |
| B7 | [Verrou, marqueur du SHA et reprise](../src/CafeDolbeau/test/test_d5_deployment.py) | Une migration centralisée pour la version déployée |
| B8 | [Rétention d’un jour](adr/0024-RETENTION_RDS_D5.md) et [contrôle du plan](../infra/tests/test_d5.py) | [Restauration dans une base privée distincte](#sauvegardes-et-restauration), soldes et comptages comparés |
| B9 | [Configuration commune](../infra/scripts/prepare-d5.py), [tests de non-divulgation](../infra/tests/test_d5.py) | Contrôler séparément l’accès aux secrets, aux journaux et aux artefacts privés |
| B10 | Scénario de démonstration ci-dessous | Lien vers la vidéo de l’équipe |

### Scénario vidéo

Pour la vidéo, montrer la création d’une promotion locale et d’une récurrence
réseau, le choix en cas de chevauchement, l’achat et les crédits, l’arrêt,
l’annulation et le rapport par rôle. Montrer ensuite les deux cibles, garder
une session ouverte, arrêter une instance, actualiser la caisse et consulter
une fiche. Montrer le rétablissement de la cible et les preuves de transfert
et de restauration sans données sensibles.

## Récupérer une ou deux EC2 supprimées

Une fois le mode de récupération publié sur `main`, depuis le clone :

```bash
python3 infra/scripts/deployer.py --mode recover --ref SHA_DEPLOYE
```

Remplacer `SHA_DEPLOYE` par le SHA complet de la version en service avant la
panne, indiqué dans le dernier résumé de déploiement réussi. Le mode conserve
la base RDS existante et ses sauvegardes. Il exige une V5 déjà ouverte en phase
`rolling`, les mêmes secrets GitHub et un runner disponible hors des EC2 perdues.

1. Le pipeline vérifie RDS et prépare le plan avec actualisation des ressources.
2. Relire le plan affiché, puis confirmer avec Entrée. Seules les créations
   des EC2 manquantes sont acceptées; toute modification de RDS ou d'une autre
   ressource interrompt le parcours. Les protections existantes restent actives.
3. Terraform recrée les serveurs manquants. Le coordinateur attend cloud-init,
   Docker et SSM, puis installe les images et la configuration communes.
4. Avant activation, il vérifie la version de l'éventuelle EC2 saine et le
   dernier SHA migré dans RDS. Il ne lance aucune migration ni restauration SQL.
5. Il active les cibles manquantes successivement, attend leur santé dans
   l'ALB puis vérifie le site public en HTTPS. Le serveur déjà sain reste actif.

Si les deux EC2 ont disparu, le site est indisponible jusqu'au retour de la
première cible. Si le parcours est interrompu, relancer le lanceur sans options
pour suivre l'exécution enregistrée; ne pas lancer un second déploiement en parallèle.
Une application échouée doit être diagnostiquée avant de demander un nouveau plan.

Ce parcours récupère des EC2 déjà perdues; il ne les supprime pas. Un essai de
suppression volontaire exige d'abord la validation du périmètre et de la
procédure de sauvegarde/restauration prévue par AGENTS.md. Ne supprimer ni RDS,
ni l'état Terraform, ni les sauvegardes pour tester cette reprise. Les anciens
fichiers locaux EC2 ne sont pas récupérés. Voir l'[ADR-0034](adr/0034-RECUPERATION_EC2.md).

## Après la correction

Garder le service en ligne au moins jusqu’au 22 décembre et jusqu’à l’annonce
de la fin de la correction. Ensuite, inventorier les ressources du projet,
valider les sauvegardes, la procédure de restauration et le périmètre de
suppression avec l’équipe. Prévoir une intervention distincte, car le pipeline
de déploiement refuse les destructions.

Retirer les accès publics et les enregistrements DNS, puis l’ALB et ses cibles,
les deux EC2 et leurs volumes. Après contrôle de la conservation des données,
retirer RDS, ses sauvegardes et tous les instantanés, y compris l’instantané
final. Libérer les IP élastiques, retirer les ressources réseau et les artefacts
propres au projet. Traiter en dernier le backend Terraform et les accès
dédiés. Vérifier l’inventaire et la facturation avant de clore le projet.
