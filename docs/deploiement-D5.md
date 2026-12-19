# Procédures détaillées du [déploiement V5](deploiement.md)

Exécuter les commandes depuis la racine de votre clone, dans un terminal Bash
(Linux, WSL2 ou macOS). Utiliser votre propre dépôt GitHub, votre compte AWS et
un domaine administré dans Cloudflare. Remplacer les valeurs en majuscules et
`cafe.example.com` par celles de votre installation.

Choisir le parcours correspondant à votre situation :

| Situation | Mode du lanceur | Étapes |
| --- | --- | --- |
| Première installation, sans infrastructure ni données D4 | `fresh` | Préparer les accès, puis suivre « Installation neuve sans D4 » |
| Installation D4 existante avec PostgreSQL sur EC2 | `initial` | Préparer les accès et mettre à jour le bootstrap, puis transférer les données |
| Installation D5 déjà en service | `rolling` | Vérifier les accès et le runner, puis lancer la mise à jour |

## Infrastructure prévue

```text
Internet → Cloudflare HTTPS → ALB HTTPS / ACM
                               ├→ EC2 1 Nginx:8080 → Django ─┐
                               └→ EC2 2 Nginx:8080 → Django ─┤
                                              RDS privé ←────┘ TLS 5432
```

En cas de transfert, l’EC2 et le disque D4 gardent leurs adresses Terraform,
leur sous-réseau et leur zone. La seconde EC2 utilise une autre zone et la même AMI.
Les deux EC2 sont des `t3.micro`, sans Auto Scaling. Les IP publiques
servent aux sorties; après bascule aucun accès direct 80/443 ni SSH n'est permis.
Les seules entrées sont Internet → ALB 80/443, groupe ALB → EC2 8080 et groupe
EC2 → RDS 5432. RDS a deux sous-réseaux privés mais reste **Single-AZ**.

Les sorties EC2 sont HTTPS 443 (SSM, S3, registres Docker, AWS, téléchargements),
HTTP 80 (dépôts Ubuntu) et 5432 vers le groupe RDS. L'ALB ne sort que vers le
groupe EC2 sur 8080. RDS n'a pas de règle de sortie initiée; les réponses sont
autorisées par le suivi des connexions. Le résolveur DNS du VPC reste utilisé.
La préparation conserve temporairement les règles D4 pour ne pas interrompre
le site. Le plan de bascule les retire.

Le marqueur AWS « FreeTierEligible » est contrôlé avant le plan, ainsi que la
disponibilité du couple PostgreSQL 17 / `db.t3.micro`. Vérifier aussi le régime
du compte et ses crédits : deux EC2, l'ALB, RDS, EBS et les IPv4 publiques ne
constituent pas une promesse de gratuité. Prévoir les frais de fonctionnement;
aucun arrêt automatique n'est prévu.

## Préparer une première installation

1. Préparer un compte AWS avec les droits d'amorçage, un dépôt GitHub que vous
   administrez et une zone DNS Cloudflare active pour votre domaine.
2. Installer Git, Python 3.12, GitHub CLI, AWS CLI v2 et Terraform 1.11.4.
   Préparer un runner Ubuntu x64 avec Docker Engine, Compose et Buildx.
   Les commandes par système sont dans la section
   [Installer les outils](deploiement-D4.md#2-installer-les-outils) du guide historique.
3. Copier le projet dans votre dépôt, cloner ce dépôt et connecter GitHub CLI
   selon [Créer le dépôt personnel](deploiement-D4.md#3-créer-le-dépôt-personnel-et-la-clé-ssh).
   Sélectionner votre dépôt avec `gh repo set-default PROPRIETAIRE/DEPOT`.
   Pour D5, le lanceur utilise ce dépôt ou l'option `--repo`; aucune configuration
   privée locale n'est nécessaire pour le sélectionner.
4. Ouvrir une session AWS et créer le bucket d'état et le rôle GitHub selon
   [Amorcer AWS et la fédération GitHub](deploiement-D4.md#5-amorcer-aws-et-la-fédération-github).
   Fournir vos propres valeurs `--repository`, `--owner-id` et `--repository-id`
   à `infra/scripts/bootstrap.py`; ne pas conserver les identifiants par défaut
   du dépôt d'origine. Revoir les permissions avant de les appliquer.
5. Dans votre dépôt GitHub, créer l'environnement `production`, puis renseigner
   les variables et secrets du tableau ci-dessous. Pour une installation neuve,
   choisir un bucket d'état propre à cette installation et `ACM_READY=false`.
6. Installer et démarrer le runner suivant
   [Installer le runner Linux x64](deploiement-D4.md#7-installer-et-démarrer-le-runner-linux-x64).
   Vérifier qu'il est en ligne dans votre dépôt.

Utiliser ces sections pour les prérequis uniquement, puis revenir à ce guide.
Pour une installation neuve D5, passer directement au mode `fresh` : le domaine
pointera vers l'ALB. La création d'un tunnel Cloudflare, Certbot, le déploiement
D4 et le transfert local par SSH du guide historique ne sont pas nécessaires.

## Préparer les accès et la revue

1. Pour un D4 existant, conserver son backend Terraform et ses valeurs. Ne pas importer
   un état vide, remplacer l'EC2 ni retirer `prevent_destroy`. La protection du
   plan refuse la suppression ou le remplacement des EC2, disques EBS et RDS,
   ainsi que l'affaiblissement des protections RDS.
2. Revoir `infra/bootstrap/main.tf` et les permissions ALB, ACM, RDS et IAM.
   Pour un D4 existant, `--plan-existing` conserve le sujet OIDC `production`,
   sauvegarde le plan et exécute `validate-policies.py` avant la revue.
   Pour un premier amorçage, `bootstrap.py` initialise le bucket et lance
   `terraform apply` en mode interactif. Il ne sauvegarde pas ce premier plan
   et ne lance pas automatiquement Access Analyzer. L’opérateur autorisé
   doit vérifier les politiques et la confiance OIDC avant de confirmer.
   Si une politique ne peut pas être validée, arrêter avant l’application.
3. Utiliser l'environnement GitHub **production**. Pour un D4 existant, conserver
   ses secrets et variables. Le lanceur attend le calcul réussi du plan, télécharge
   son paquet, affiche le texte intégral et attend Entrée après revue.
   Il déclenche alors une seconde exécution qui applique ce plan précis.
   Aucun environnement supplémentaire ni relecteur GitHub obligatoire n'est
   à configurer. Lire le diff et le plan avant de confirmer leur application.
4. Le runner Linux x64 doit avoir Docker/Compose, Buildx, AWS CLI, Terraform et
   Python. Les tests requièrent Docker et PostgreSQL de test; aucun test ne
   doit viser RDS de production.

### Mettre à jour le bootstrap D4 avant le premier plan D5

Un push du code ne met pas à jour les permissions déjà installées dans AWS.
Si la politique `terraform-and-deployment` n'a encore que les accès D4, utiliser
le mode de préparation suivant. Le compte connecté doit pouvoir lire l'état
bootstrap, calculer son plan et appeler IAM Access Analyzer.

Si votre session de connexion CLI existe dans le profil `default`, créer le
profil de compatibilité Terraform prévu au guide D4. Celui-ci appelle la
session existante, sans copier de clé d'accès :

```bash
aws configure set credential_process 'aws configure export-credentials --profile default --format process' --profile cafedolbeau-bootstrap
aws configure set region us-east-2 --profile cafedolbeau-bootstrap
```

Avec le bucket D4 **existant** (ne pas en créer un autre), préparer seulement
le plan. Renseigner les identifiants du même dépôt que lors de l'amorçage D4 :

```bash
AWS_PROFILE=cafedolbeau-bootstrap python3 infra/scripts/bootstrap.py \
  --state-bucket NOM_DU_BUCKET_D4_EXISTANT \
  --region us-east-2 \
  --repository PROPRIETAIRE/DEPOT \
  --owner-id ID_PROPRIETAIRE_GITHUB \
  --repository-id ID_DEPOT_GITHUB \
  --plan-existing
```

Le script refuse l'absence d'état et un compte différent de celui du rôle D4.
Il conserve une copie privée de l'état précédent et un plan unique sous
`.deploy/bootstrap-IDENTIFIANT/`. Il n'appelle aucune création ou modification
de bucket et n'applique aucune permission. Son garde-fou n'autorise que des
mises à jour du rôle GitHub et de sa politique, sans changement de nom, de rôle
cible ou de confiance OIDC; toute création/remplacement/suppression est refusée.
Le plan JSON passe par `validate-policies.py` avant l'affichage du résultat.

Conserver le chemin affiché et revoir le diff, les permissions complètes et
le plan. Après validation humaine seulement, appliquer **ce fichier précis**
avec le même profil :

```bash
AWS_PROFILE=cafedolbeau-bootstrap terraform -chdir=infra/bootstrap apply -input=false /CHEMIN/ABSOLU/DU/PLAN/bootstrap.tfplan
```

Un échec de validation n'autorise pas à appliquer le plan. Le mode historique
sans `--plan-existing` sert à l'amorçage initial et ne doit pas être utilisé
pour cette mise à jour D5. Une fois les permissions mises à jour, redémarrer
uniquement les jobs en échec du plan distant; le lanceur peut alors reprendre
son ID existant, sans supprimer `.deploy/parcours-d5.json`.

Un échec de `preflight-d5.py` sur `rds describe-db-engine-versions` ne signifie
pas que PostgreSQL 17.9 est indisponible : l'appel peut être refusé avant
de retourner les versions. Le code AWS est conservé dans l'erreur,
avec les détails arbitraires masqués. Si le code indique `AccessDenied`,
vérifier la mise à jour du bootstrap D5 et les droits réels du rôle
`cafedolbeau-github-production` avant de relancer. La politique locale inclut
`rds:Describe*`; sa présence dans Git ne prouve pas son application sur AWS.
Ne pas retirer le précontrôle ni supprimer l'état pour contourner ce refus.

Exécuter la validation Access Analyzer avant d'appliquer les permissions.
Le contrôle du pipeline bloque si une politique est inconnue, non validable,
ou contient un constat ERROR/SECURITY_WARNING. Il couvre les permissions,
les politiques de confiance et les politiques S3; conserver ses résultats
avec le plan revu.

Renseigner ces **variables dans l'environnement GitHub `production`**.
Il n'est pas nécessaire de les recopier au niveau du dépôt ou dans un autre
environnement. Le workflow les charge au début des étapes de chaque job AWS,
une fois `production` disponible :

| Variable | Valeur / exemple fictif |
| --- | --- |
| `AWS_REGION` | `us-east-2` |
| `AWS_ROLE_ARN` | ARN du rôle GitHub obtenu au bootstrap |
| `TF_STATE_BUCKET` | Bucket privé créé au bootstrap; conserver celui du D4 si existant |
| `PUBLIC_DOMAIN` | `cafe.example.com`, votre domaine public |
| `SSH_ALLOWED_CIDRS` | Liste JSON d'IPv4 autorisées en `/32`, par exemple `["203.0.113.10/32"]`; conserver les valeurs D4 si existantes |
| `SSH_PUBLIC_KEY` ou `SSH_PUBLIC_KEYS` | Une clé publique SSH sur une ligne, ou une liste JSON de clés publiques; requise par Terraform même en mode `fresh`, sans ouverture SSH |
| `RDS_ENGINE_VERSION` | Version mineure 17 disponible, par exemple `17.9` après vérification |
| `RDS_PASSWORD_VERSION` | `1`; incrémenter seulement lors d'une rotation coordonnée |
| `ACM_READY` | `false`, puis `true` après validation DNS et émission du certificat |

Dans **production**, ajouter les secrets GitHub `SECRET_KEY` et
`POSTGRES_PASSWORD` avec des valeurs aléatoires propres à votre installation,
conservées dans un gestionnaire de mots de passe. Pour une migration D4,
conserver les valeurs existantes pour préserver les sessions et permettre
le client de comparaison de la source. Le mot de
passe accepté fait 32 à 128 caractères parmi lettres, chiffres et `_+=.!-`.
Si le secret D4 ne respecte pas ce format, arrêter avant la bascule : une
rotation coordonnée doit être décidée, pas improvisée. Ne pas changer un secret
entre le plan et son application. Les jetons Tunnel et Certbot ne servent plus
au D5; garder le tunnel tant que la bascule n'est pas validée.

Le mot de passe RDS passe par une variable Terraform éphémère vers
`password_wo`; il n'est pas conservé dans le plan ou l'état. Les secrets
applicatifs sont distribués dans `runtime.conf` (0600), jamais dans les
paramètres SSM ni les journaux. Le même paquet est envoyé aux deux machines
par le bucket S3 privé chiffré; il expire après un jour. Les copies locales
restent sous un répertoire root 0700 pour la récupération. Aucun fichier
privé `.env` du D4 n'est consulté par les nouveaux scripts.

## Une commande pour le parcours guidé

Après la revue humaine du diff et les prérequis ci-dessus (mise à jour IAM du
bootstrap, configuration `production`, runner en ligne), pousser le code et
le workflow sur `main`. Avec GitHub CLI connecté au dépôt existant :

```bash
python3 infra/scripts/deployer.py
```

Choisir `initial` pour passer de D4 à D5, `fresh` pour une installation sans D4
(voir ci-dessous), ou `rolling` pour une mise à jour D5. Le script lit les variables de
`production` et seulement les **noms** des secrets requis, sans les recopier.
S'il manque `RDS_ENGINE_VERSION`, il demande une version mineure 17 vérifiée
dans AWS et l'enregistre dans ce même environnement; le précontrôle AWS du
pipeline en vérifie ensuite la disponibilité. Il fige la référence distante
en SHA, réutilisé jusqu'à la réouverture. Les changements locaux ne sont pas
envoyés : ce lanceur ne crée ni commit ni push.

Le script enchaîne préparation, validation ACM, listener HTTPS, transfert,
changement DNS puis réouverture avec le même SHA. Chaque application attend
la revue du plan affiché dans le terminal et sa confirmation par Entrée.
À chaque confirmation du lanceur, **Entrée accepte**, `non` ou `n` annule.
Les mots historiques (`APPLIQUER`, `BASCULER`, `OUVRIR`, etc.) restent acceptés,
sans distinction de casse, ainsi que `oui` ou `o`. Une réponse non reconnue
redemande la confirmation; Ctrl+C ou une fin d'entrée n'accepte jamais.
Entrée confirme que la vérification affichée a été faite par l'opérateur.
Le plan et l'application ont chacun un ID et une URL GitHub distincts.
Deux pauses expliquent les
changements Cloudflare à réaliser : CNAME de validation ACM, puis CNAME du
site et mode Full (strict). Les confirmations `BASCULER` et `OUVRIR` précèdent
respectivement l'arrêt du D4 et la réouverture des écritures. Les contrôles
AWS et HTTP du pipeline restent obligatoires.

La progression non secrète est conservée dans `.deploy/parcours-d5.json`,
ignoré par Git. Relancer **la même commande sans options** reprend le suivi
de l'exécution enregistrée. Un échec arrête le parcours et conserve son ID;
aucune nouvelle bascule n'est déclenchée automatiquement. Si la demande GitHub
a un résultat inconnu avant réception de son ID, le champ `dispatching` bloque
une seconde demande : retrouver l'exécution avec `gh run list`, vérifier son
titre et son SHA, inscrire son ID numérique dans `run` puis retirer
`dispatching`, en conservant `run_kind` (`plan` ou `apply`). Les champs
`plan_run` et `approved_digest` relient l'application à la revue. Un refus de
confirmation (`non`) garde le plan à revoir sans lancer l'application. Dans
ce cas, relancer `python3 infra/scripts/deployer.py` sans options, puis confirmer
par Entrée; ne pas utiliser `--replan-prepare` pour ce simple refus. Un ancien
fichier de progression contenant un ID sans `run_kind` est refusé : consulter
cette ancienne exécution avant toute adaptation, sans redéclencher un transfert.
Ne pas effacer la progression pour contourner une erreur.
Après un échec réel de bascule, utiliser la procédure de récupération ci-dessous
avec revue humaine; le script ne réimporte pas automatiquement une base.

### Plan en échec avant toute application

Si `rolling` s'arrête sur `HTTP 403` lors du contrôle public `/healthz`,
consulter les événements de sécurité Cloudflare avec l'heure et le Ray ID.
Rechercher la règle ou le contrôle qui refuse la requête du client
`CafeDolbeau-Deployment/1.0` avec `Accept: application/json`.
Le contrôle reste effectué via le domaine public; un 403 n'autorise jamais
la réouverture et aucun contrôle n'est remplacé par un accès direct à l'ALB.
En cas d'erreur, seul le statut, un Ray ID au format attendu et l'indication
éventuelle d'un défi sont ajoutés au diagnostic, sans corps ni cookies.

Si Browser Integrity Check est la cause confirmée, examiner une exception
limitée à l'hôte du site, la méthode GET et `/healthz`, sélectionnant uniquement
ce contrôle. Conserver les autres protections et vérifier à nouveau le domaine
public après toute adaptation.

Un job `plan` échoué ne lance ni transfert ni application. Vérifier toutefois
les étapes précédentes : une bascule peut avoir réussi avant l'échec du plan
d'ouverture.

Après revue du diff, commit et push des corrections sur `main`, reprendre :

```bash
python3 infra/scripts/deployer.py --retry-plan --ref main
```

Le lanceur vérifie que l'exécution distante est terminée en échec dans le
workflow attendu et que les jobs `approved` et `apply` ont été ignorés, avec
seul `plan` en échec. Il refuse un résultat incertain, un plan déjà approuvé,
une liste de jobs incomplète ou une application exécutée. Après confirmation,
il archive le suivi, conserve l'étape et le mode et fige le nouveau SHA
publié. Le nouveau plan doit encore être revu avant son application. Sans
`--ref`, le SHA précédent est conservé. Ne pas effacer le fichier de suivi.
Cette option ne remplace pas la récupération d'une application échouée.

### Application de préparation partiellement réussie

Une application Terraform échouée peut avoir créé des ressources et enregistré
un nouvel état. Ne pas relancer l'ancien job d'application ni réutiliser son
plan sauvegardé. Conserver l'état, la progression et toutes les ressources.

Lire les erreurs du job et identifier les ressources déjà créées dans l'état.
En cas de permission ALB manquante, revoir et mettre à jour le bootstrap selon
la procédure ci-dessus. En cas de `FreeTierRestrictionError` RDS, vérifier
les restrictions du compte et la configuration demandée : PostgreSQL 17,
`db.t3.micro` et un jour de sauvegardes. Conserver les sauvegardes activées.

Après résolution de la cause, revue du diff et publication des éventuelles
corrections sur `main`, demander un **nouveau plan** :

```bash
python3 infra/scripts/deployer.py --replan-prepare --ref main
```

Cette option est limitée à l'étape `prepare` d'un parcours `initial` ou `fresh`.
Elle vérifie que l'exécution enregistrée est terminée en échec, provient du
workflow attendu sur `main` et correspond au SHA enregistré. Après confirmation
`RECALCULER`, elle archive la progression dans un fichier distinct, retire
l'ancienne approbation et reprend avec un nouveau plan calculé depuis l'état
Terraform actuel. La revue et sa confirmation restent obligatoires. Sans `--ref`,
elle conserve le SHA précédent. Une exécution active, un résultat incertain
ou une bascule déjà commencée sont refusés. Cette procédure ne supprime aucune
ressource et ne transfère aucune donnée D4 pendant la préparation.

Après un parcours terminé, la même commande demande le déploiement courant
`rolling` de `main`. Pour une installation D5 existante sans progression locale :

```bash
python3 infra/scripts/deployer.py --mode rolling
```

`--repo PROPRIETAIRE/DEPOT` choisit explicitement le dépôt; sinon GitHub CLI
utilise le clone sélectionné. `--ref TAG_OU_SHA` choisit la version distante
au départ d'un nouveau parcours. Aucun fichier privé n'est lu. L'initialisation
des permissions IAM reste un prérequis administratif décrit plus haut;
le lanceur ne les modifie pas.

## Installation neuve sans D4

Ce parcours est réservé à une nouvelle installation : **ne pas choisir `fresh`
pour remplacer une base D4 existante**, et ne pas vider un état ou une base
pour rendre ce mode admissible.

Les prérequis administratifs restent nécessaires même sans D4 : bucket/backend
Terraform et rôle IAM créés selon le bootstrap, environnement `production`
avec les variables du tableau (y compris la configuration des clés publiques
conservée pour compatibilité Terraform) et les deux secrets, runner en ligne.
Aucun secret D4 ni jeton de tunnel n'est requis.
Renseigner des secrets propres à cette installation et garder `ACM_READY=false`
avant la première création. Le backend applicatif doit être vide; le backend
séparé du bootstrap n'est pas concerné par ce contrôle.

```bash
python3 infra/scripts/deployer.py --mode fresh
```

1. `fresh_prepare` crée VPC, deux EC2 **t3.micro dès leur création**, ALB/ACM
   et RDS. Les instances n'ont jamais d'entrée publique SSH/80/443. Le contrôle
   de l'état complet refuse des ressources préexistantes même sans sorties
   Terraform; une préparation `fresh_prepare` terminée peut être poursuivie.
2. Ajouter les CNAME ACM en DNS only, attendre `ISSUED`; le lanceur enregistre
   `ACM_READY=true` puis refait `fresh_prepare` pour le listener HTTPS.
3. La confirmation `INITIALISER` lance `fresh`. Le coordinateur vérifie
   l'absence de tables, vues, séquences et autres relations applicatives dans
   RDS, puis exécute les migrations sous le verrou PostgreSQL existant et
   démarre les deux cibles en maintenance. Il ne cherche pas de conteneur D4,
   ne restaure aucun dump et ne charge aucune donnée de démonstration.
4. Faire pointer le CNAME du domaine vers l'ALB, proxy Cloudflare activé,
   Full (strict) et exclusions de cache comme pour la bascule. Vérifier le
   `/healthz` public et le SHA; la confirmation `OUVRIR` lance `rolling` sur
   le même SHA et retire la maintenance après les contrôles des deux cibles.

La reprise du suivi utilise la même commande **sans options**. Un échec garde
son ID; ne pas redemander une installation pour résoudre une panne. Si des
tables ont déjà été créées, une nouvelle initialisation est refusée et la
récupération doit être revue : vérifier migrations, état, cibles et maintenance
avant de reprendre un déploiement approprié. Aucune purge n'est prévue.

Pour créer le premier administrateur, ouvrir une session SSM sur une des EC2
après déploiement et lancer la commande interactive suivante. Aucun mot de
passe initial n'est placé dans GitHub, les arguments de commande ou les logs :

```bash
sudo bash -c 'cd /opt/cafedolbeau/d5/current && docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml run --rm --no-deps tools python src/manage.py createsuperuser'
```

Créer ensuite les succursales et comptes nécessaires via l'administration.
Vérifier la connexion, les accès aux succursales et une opération depuis
l'application avant de donner accès aux utilisateurs.

## Les modes du pipeline

Depuis GitHub Actions, choisir **Déployer sur EC2**, le SHA ou la branche à
préparer et le mode. Par défaut, `apply=false` produit uniquement un plan.
Après lecture du plan, `apply=true` exige `plan_run_id`, `approved_digest`, le
SHA complet dans `ref` et les mêmes options (`mode`, `confirm_open`, reprise).
Le paquet doit provenir d'une exécution réussie de ce workflow sur `main`,
dans ce dépôt et à la même tentative; ses empreintes, version et configuration
`production` sont vérifiées avant les opérations AWS. Le plan n'est pas recalculé.
Le lanceur fait cette transmission après confirmation par Entrée. Toute évolution de l'état
entre les deux invalide le plan : refaire la revue, sans contourner le refus.

Exemple de plan seul, depuis un terminal configuré pour le bon dépôt :

```bash
gh workflow run deploy.yml --ref main -f ref=main -f mode=prepare -f apply=false
```

Utiliser explicitement `--repo PROPRIETAIRE/DEPOT` si nécessaire. Le suivi
historique accepte aussi ces entrées :

```bash
python3 infra/scripts/suivre-deploiement.py --lancer --mode rolling --apply --ref SHA --plan-run-id ID_PLAN --approved-digest EMPREINTE_REVIEW_JSON
```

Sans `--mode` ni `--apply`, `--lancer` conserve préparation et plan seul.
Le lanceur guidé ci-dessus évite de saisir chaque phase manuellement.
Le paquet contient `d5.tfplan`, `plan.txt` et `review.json`; il expire après un
jour.
Un paquet absent/expiré ou une configuration modifiée exige un nouveau plan
et une nouvelle revue, sans confirmation automatique ni suppression de données.

### 1. `prepare` — garder D4 en service

Après revue du diff, lancer `prepare` avec `apply=true`. Cela crée la seconde
EC2, les sous-réseaux, RDS vide, l'ALB et le certificat ACM, sans déployer sur
D4 ni modifier son type. Les règles historiques restent actives.

Le résumé donne les enregistrements de validation ACM. Les ajouter dans
Cloudflare en **DNS only** (nuage gris) et les conserver pour le renouvellement
ACM. Attendre le statut `ISSUED`, mettre `ACM_READY=true`, puis refaire un
`prepare` approuvé pour créer le listener HTTPS. Ne pas modifier le CNAME du
site vers le tunnel à cette étape.

### 2. `cutover` — figer, transférer et vérifier

Prévoir la maintenance et vérifier l'absence d'autres écrivains (tâches externes,
scripts, accès directs à PostgreSQL). Le parcours suppose la pile D4 standard
`cafedolbeau_`, un seul conteneur `db`, un seul `app`, la base et l'utilisateur
`cafe_dolbeau`, PostgreSQL 17 et la commande `balances`. Si la production réelle
diffère, arrêter et faire valider l'adaptation avant exécution.

Lancer `cutover` avec `apply=true` et revoir le plan avant approbation :

1. Les deux images sont construites une fois pour ce SHA, puis chargées et
   vérifiées sur les deux EC2 par archive et identifiants d'image.
2. Le client PostgreSQL est téléchargé et RDS doit être vide **avant** l'arrêt
   du site. Une base non vide est refusée sans purge ni `--clean`.
3. Le tunnel, Nginx et Django D4 sont arrêtés proprement. La base source reste
   disponible localement pour produire un dump, les comptages de toutes les
   tables publiques et `balances` avec l'image applicative D4.
4. `pg_restore --single-transaction --exit-on-error --no-owner --no-acl` restaure
   vers RDS. Les comptages et soldes doivent être identiques. La sauvegarde et
   les CSV restent privés sous `/opt/cafedolbeau/d5/backups/DATE-PID/`.
5. Après comparaison, PostgreSQL D4 est arrêté, son volume conservé, et le
   timer Certbot D4 désactivé. Un reçu local `cutover-verified.txt` est créé.
6. Terraform adapte l'EC2 existante en place, retire ses entrées publiques et
   SSH. Le coordinateur attend SSM, applique les migrations sur EC2 #1 puis
   compare à nouveau les soldes avec l'export D4. Il conserve aussi les
   comptages après migrations et un instant de référence pour la restauration.
7. Les applications démarrent successivement et rejoignent le groupe cible.
   Les deux `/healthz` doivent devenir sains. **La maintenance reste activée** :
   `/healthz` et les statiques répondent, les routes applicatives retournent 503.

Les sorties SSM contiennent les IDs des commandes, jamais les secrets. Les
exports contiennent des données clients : les conserver dans un emplacement
privé, hors de Git et des journaux publics.

### 3. DNS Cloudflare, puis `rolling` — rouvrir et mettre à jour

Remplacer le CNAME public du tunnel par le DNS de l'ALB, proxy Cloudflare activé.
Choisir **Full (strict)**, conserver HTTPS vers l'origine et exclure du cache
`/healthz` ainsi que toutes les routes dynamiques/authentifiées. Seuls les
statiques peuvent être mis en cache. Ne pas utiliser Flexible.

Vérifier le certificat et `https://DOMAINE/healthz` : statut 200,
`Cache-Control: no-store`, en-tête `X-Cafe-Release` égal au SHA attendu et
`X-Cafe-Maintenance: 1`. Vérifier aussi l'ALB directement avec ce domaine comme
SNI/Host :

```bash
curl --fail --connect-to cafe.example.com:443:DNS_ALB:443 https://cafe.example.com/healthz
curl --head http://DNS_ALB/
```

Le second appel doit rediriger vers HTTPS. Après validation humaine, lancer
`rolling` sur le **même SHA** avec `confirm_open=true` et `apply=true`. Le
précontrôle exige le contrôle D5 public et deux cibles saines. Ce déploiement
retire la maintenance une instance après l'autre.

Pour les mises à jour suivantes, utiliser `rolling`. Avant chaque retrait,
l'autre cible doit être saine. Le coordinateur désinscrit la cible, attend la
fin du drainage, arrête ses conteneurs, prépare ses statiques, démarre, vérifie
la santé locale, réinscrit et attend la santé ALB avant de toucher la suivante.
Un échec interrompt la séquence. Les deux machines finissent avec les mêmes
images et la même configuration; pendant la transition les versions coexistent.

## Migrations, sessions et récupération

`migrate_deployment --release SHA` obtient un verrou consultatif PostgreSQL
non bloquant. Une concurrence est refusée. Après succès, le SHA est enregistré
dans `django_migrations` sous le namespace technique `d5_deployment`; une
relance du même SHA est idempotente. Un échec ne crée pas ce marqueur. Le
verrou est libéré en sortie, y compris après erreur. Les conteneurs app et
proxy ne lancent jamais de migrations au démarrage.

La concurrence GitHub est sérialisée pour toute la production; le verrou local
protège chaque opération SSM et le verrou PostgreSQL protège les migrations
entre hôtes. Les évolutions de schéma doivent rester compatibles avec l'ancienne
version pendant un déploiement roulant. Une migration incompatible nécessite
une nouvelle procédure de maintenance approuvée; ne pas inverser automatiquement
des migrations pour revenir à une image précédente.

Les sessions sont dans RDS; `SECRET_KEY` est commune et l'affinité ALB est
désactivée. Les fichiers statiques sont collectés sur chaque EC2. Le port app
n'est pas publié; Nginx impose le protocole HTTPS au relais Django. Le contrôle
ALB utilise un Host fixé au domaine autorisé, sans ouvrir `ALLOWED_HOSTS=*`.

En cas d'échec : conserver les fichiers et commandes SSM, arrêter le pipeline
et diagnostiquer avant toute relance. Ne jamais purger RDS, les volumes D4 ou
les sauvegardes pour recommencer.

- Avant le transfert réussi : le dump et la base D4 sont conservés. Si la cible
  n'est plus vide, elle sera refusée. Faire valider une nouvelle cible vide ou
  la récupération de la cible actuelle. Pour revenir au D4 avant réouverture,
  l'opérateur peut redémarrer ses conteneurs existants, sans lire son `.env`,
  après contrôle qu'aucune écriture n'a eu lieu sur RDS et sans modifier les données.
- Après le reçu de transfert : reprendre `cutover` avec `resume_release` égal
  à l'identifiant **SHA-run-tentative** imprimé lors du transfert et avec le même
  SHA. La reprise utilise les paquets locaux existants sur les deux EC2,
  vérifie le reçu et ne réimporte jamais la base. Ne pas reconstruire ou écraser
  ces répertoires. La reprise est interdite après passage à `rolling`.
- Pendant un rolling : la seconde cible n'est pas retirée si la première échoue.
  Après diagnostic, retirer et drainer uniquement la cible à récupérer, lancer
  `bash deploy-d5.sh activate` dans son répertoire `d5/previous`, puis réinscrire
  et attendre sa santé. Cette récupération ne convient qu'à un schéma compatible;
  elle ne remet pas les deux serveurs à la même version automatiquement.
- Après réouverture des écritures sur RDS : revenir vers la base D4 demande
  un nouveau transfert des écritures. Ne jamais simplement repointer le domaine.

## Sauvegardes et restauration

RDS conserve un jour de sauvegardes automatiques (fenêtre 07:00–07:30 UTC),
avec protection de suppression et snapshot final obligatoire. Vérifier réellement
`LatestRestorableTime`, `BackupRetentionPeriod=1`, `PubliclyAccessible=false`,
`StorageEncrypted=true` et la présence des sauvegardes. Les sauvegardes ne sont
pas une restauration testée tant que les étapes suivantes ne sont pas réalisées.

Choisir l'instant privé `restore-time.txt` enregistré après migrations, avant
réouverture. Attendre que `LatestRestorableTime` le couvre et effectuer le test
avant expiration de la fenêtre d'un jour. Conserver le paquet
applicatif de ce SHA et les fichiers `balances-after-migrations.csv` et
`counts-after-migrations.txt`. Avec les IDs réellement vérifiés dans AWS :

```bash
aws rds restore-db-instance-to-point-in-time \
  --source-db-instance-identifier cafedolbeau-production \
  --target-db-instance-identifier cafedolbeau-restore-preuve \
  --restore-time 'INSTANT_UTC_VERIFIE' \
  --db-instance-class db.t3.micro \
  --db-subnet-group-name cafedolbeau \
  --vpc-security-group-ids sg-GROUPE_RDS \
  --no-publicly-accessible --no-multi-az --deletion-protection
aws rds wait db-instance-available --db-instance-identifier cafedolbeau-restore-preuve
```

Contrôler le nouvel endpoint, le groupe réseau et le chiffrement. Depuis une
EC2 via SSM, dans le répertoire de la release de référence (remplacer les
valeurs fictives), utiliser seulement des clients ponctuels :

```bash
docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml \
  run --rm --no-deps -T -e POSTGRES_HOST=ENDPOINT_RESTAURE tools \
  python src/manage.py balances > /CHEMIN_PREUVES/balances-restaures.csv
docker compose --project-name cafedolbeau_d5 --env-file runtime.conf -f compose.yaml \
  run --rm --no-deps -T -e PGHOST=ENDPOINT_RESTAURE dbtools \
  psql -XAt -v ON_ERROR_STOP=1 -f /scripts/evidence-counts.psql > /CHEMIN_PREUVES/counts-restaures.txt
cmp /CHEMIN_PREUVES/balances-after-migrations.csv /CHEMIN_PREUVES/balances-restaures.csv
cmp /CHEMIN_PREUVES/counts-after-migrations.txt /CHEMIN_PREUVES/counts-restaures.txt
```

Ne pas lancer de migrations ni changer les conteneurs actifs contre la copie.
Consigner instant demandé, ID/endpoint restauré, résultats et durée. Si des
écritures ont eu lieu autour de l'instant choisi, comparer aux preuves de cet
instant, pas à l'état actuel. La suppression de **la copie seulement** nécessite
une validation distincte de l'équipe, avec IDs exacts, preuves conservées et
procédure de snapshot/restauration approuvée. Aucun script ne la supprime.
