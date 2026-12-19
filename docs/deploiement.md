# Déploiement V5 de Café Dolbeau

L’adresse communiquée par l’équipe est [cafedolbeau.sheperdpoggers.com](https://cafedolbeau.sheperdpoggers.com).
Ce guide décrit la cible du dépôt. La section [Vérification](#vérification)
distingue les résultats locaux des preuves à recueillir sur le déploiement.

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

Les deux instances utilisent les mêmes images et le même fichier de
configuration. Le [manifeste V5](../docker/compose.d5.yaml) ne lance aucun
serveur PostgreSQL. Le client PostgreSQL sert aux opérations de gestion.
Le [manifeste local](../docker/compose.yaml) conserve sa propre base.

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

## Refaire le déploiement à partir de zéro

Les commandes se lancent en Bash depuis la racine du dépôt. Le
[mode d’emploi détaillé](deploiement-D5.md#préparer-une-première-installation)
donne les commandes de préparation par système et les procédures de reprise.

1. Préparer le dépôt GitHub, la zone DNS Cloudflare, le compte AWS et un
   runner Linux x64 avec Docker, Compose et Buildx. Installer Git, Python
   3.12, GitHub CLI, AWS CLI v2 et Terraform 1.11.4. Sélectionner le bon
   dépôt avec `gh repo set-default PROPRIETAIRE/DEPOT`. Publier la version
   revue du code et du workflow sur `main` avant de lancer le déploiement.
2. [Amorcer la fédération OIDC, le bucket privé et le rôle GitHub](deploiement-D4.md#5-amorcer-aws-et-la-fédération-github)
   avec les identifiants du dépôt concerné et un nom de bucket unique.
   Pour le premier amorçage, lire les [limites de la validation des politiques](deploiement-D5.md#préparer-les-accès-et-la-revue)
   avant de confirmer le plan interactif. Utiliser un état
   applicatif vide pour une installation neuve. Ne jamais vider un état existant.
3. [Configurer l’environnement GitHub `production`](deploiement-D5.md#préparer-les-accès-et-la-revue)
   avec `AWS_REGION`, `AWS_ROLE_ARN`, `TF_STATE_BUCKET`, `PUBLIC_DOMAIN`,
   `SSH_ALLOWED_CIDRS`, `SSH_PUBLIC_KEY` ou `SSH_PUBLIC_KEYS`,
   `RDS_ENGINE_VERSION`, `RDS_PASSWORD_VERSION` et `ACM_READY=false`.
   Choisir une version mineure de PostgreSQL 17 disponible. Fournir
   `SECRET_KEY` et `POSTGRES_PASSWORD` comme secrets. La clé Django exige
   au moins 32 caractères. Le mot de passe exige 32 à 128 caractères parmi
   les lettres ASCII, chiffres et `_+=.!-`. Vérifier le runner et les tests.
4. Lancer `python3 infra/scripts/deployer.py --mode fresh`.
   Lire chaque plan avant de confirmer par Entrée. Saisir `non` en cas de
   doute. Le lanceur fixe le SHA et demande l’application du plan contrôlé.
   La [préparation](deploiement-D5.md#installation-neuve-sans-d4) crée le
   réseau, les deux EC2, l’ALB, le certificat et RDS.
5. Ajouter les CNAME de validation ACM en mode DNS seulement. Attendre
   `ISSUED` et confirmer la suite. Le lanceur passe `ACM_READY` à `true`
   et prépare le listener HTTPS. Confirmer l’initialisation uniquement
   sur la base neuve. Après contrôle de son état vide, le coordinateur lance
   les migrations et démarre les deux cibles en maintenance.
6. Faire pointer le CNAME du site vers l’ALB en activant le proxy Cloudflare,
   le mode *Full (strict)* et les exclusions de cache des pages dynamiques et
   de `/healthz`. Contrôler le certificat, les deux cibles saines, la réponse
   200, `Cache-Control: no-store`, `X-Cafe-Release` au SHA attendu et
   `X-Cafe-Maintenance: 1`. Confirmer la réouverture sur ce même SHA.
   Vérifier la disparition de la maintenance, la connexion et les statiques.
   L’installation neuve ne crée ni données de démo ni comptes de correction.
7. Ouvrir une session SSM et suivre la [création interactive du premier
   administrateur](deploiement-D5.md#installation-neuve-sans-d4). Désigner
   le propriétaire, créer les comptes du personnel et vérifier les affectations
   avant de tester une opération de caisse.

## Transférer les données du D4

Le mode `fresh` ne démontre pas B4. Pour le D4 existant, attendre l’annonce
de sa correction, conserver son état, ses secrets et ses volumes et suivre
la [mise à jour du bootstrap](deploiement-D5.md#mettre-à-jour-le-bootstrap-d4-avant-le-premier-plan-d5).
Lancer `python3 infra/scripts/deployer.py --mode initial`. La préparation
garde le D4 en service jusqu’à la validation du certificat et des prérequis.

Lors de la [bascule](deploiement-D5.md#2-cutover--figer-transférer-et-vérifier),
vérifier la cible vide puis figer les écritures. Conserver la sauvegarde, les
comptages et la sortie de `balances` du D4. Restaurer dans RDS en transaction,
comparer les tables et les soldes, puis vérifier à nouveau les soldes après
migration. En cas d’écart, garder la maintenance et les deux copies. Après
validation, suivre l’étape DNS et la réouverture décrites ci-dessus. Après la
reprise des écritures, un retour vers le D4 exigerait de les retransférer.

## Mise à jour

Après revue et tests, publier la nouvelle version sur `main`, puis lancer
`python3 infra/scripts/deployer.py --mode rolling`. Relire le plan et le SHA
affichés avant de confirmer. Le [workflow](../.github/workflows/deploy.yml)
construit les images une seule fois et distribue le
[même paquet](adr/0031-CONFIGURATION_COMMUNE.md) aux deux serveurs.

Sur EC2 1, [`migrate_deployment`](adr/0030-MIGRATIONS_UNIQUES.md) prend un
verrou PostgreSQL et inscrit le SHA après succès. Les conteneurs web ne
relancent pas les migrations. Garder le schéma compatible avec les deux
versions pendant la transition.

Le [coordinateur](../infra/scripts/deploy-d5.py) vérifie la santé de l’autre
cible, retire la première, attend la fin des requêtes, active la nouvelle
version et collecte les statiques. Il vérifie la santé locale, réinscrit la
cible et attend la confirmation de l’ALB avant de traiter la seconde.
[Cette séquence](adr/0032-MISE_A_JOUR_SUCCESSIVE.md) s’arrête en cas d’échec.
Vérifier les SHA, les deux cibles et le domaine après la mise à jour. Pour
reprendre le suivi, relancer `python3 infra/scripts/deployer.py` sans options.
En cas d’échec, suivre la [procédure de récupération](deploiement-D5.md#migrations-sessions-et-récupération)
avant de demander une nouvelle application.

## Vérification

### Contrôles locaux du 19 décembre 2026

Les [commandes de test](../README.md#tests) ont donné les résultats suivants
sur le dépôt de travail. Ils complètent le [journal technique du 18 décembre](validation-D5.md).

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
| B8 | [Rétention d’un jour](adr/0024-RETENTION_RDS_D5.md) et [contrôle du plan](../infra/tests/test_d5.py) | Restauration réelle dans une nouvelle base privée, soldes et comptages comparés |
| B9 | [Configuration commune](../infra/scripts/prepare-d5.py), [tests de non-divulgation](../infra/tests/test_d5.py) | Contrôler séparément l’accès aux secrets, aux journaux et aux artefacts privés |
| B10 | Scénario de démonstration ci-dessous | Lien vers la vidéo de l’équipe |

Pour B8, suivre la [restauration à un instant donné](deploiement-D5.md#sauvegardes-et-restauration).
Contrôler la fenêtre de rétention d’un jour et `LatestRestorableTime` avant
expiration. Utiliser l’instant enregistré après migration, avant réouverture.
Conserver le résultat anonymisé des comparaisons. Dès la vérification terminée,
faire valider l’identifiant de la seule copie temporaire et sa suppression.
Ne publier ni exports de clients, ni mots de passe, ni sauvegardes.

Pour la vidéo, montrer la création d’une promotion locale et d’une récurrence
réseau, le choix en cas de chevauchement, l’achat et les crédits, l’arrêt,
l’annulation et le rapport par rôle. Montrer ensuite les deux cibles, garder
une session ouverte, arrêter une instance, actualiser la caisse et consulter
une fiche. Montrer le rétablissement de la cible et les preuves de transfert
et de restauration sans données sensibles.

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
