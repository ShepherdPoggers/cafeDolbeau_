# Conception Café Dolbeau <!-- omit in toc -->


## Table des matières <!-- omit in toc -->


- [Implémentation](#implémentation)
  - [Structure du projet](#structure-du-projet)
  - [Déploiement D5 : deux EC2, ALB et RDS](#déploiement-d5--deux-ec2-alb-et-rds)
  - [Déploiement AWS avec Cloudflare Tunnel et Nginx HTTPS](#déploiement-aws-avec-cloudflare-tunnel-et-nginx-https)
  - [Clients](#clients)
    - [Suppression d'un client](#suppression-dun-client)
    - [Fusion de deux clients](#fusion-de-deux-clients)
  - [Achat d'articles](#achat-darticles)
    - [Onzième café gratuit et cartes prépayées](#onzième-café-gratuit-et-cartes-prépayées)
      - [Calcul des cafés gratuits](#calcul-des-cafés-gratuits)
      - [Explication de la logique](#explication-de-la-logique)
        - [Tableau explicatif](#tableau-explicatif)
      - [Consommation](#consommation)
    - [Annuler une transaction](#annuler-une-transaction)
  - [Paramètres des cafés gratuits](#paramètres-des-cafés-gratuits)
  - [Création des rapports](#création-des-rapports)
  - [Gestion des permissions](#gestion-des-permissions)
  - [Gestion des différentes succursales](#gestion-des-différentes-succursales)
      - [Représentation graphique de la relation employé - succursale](#représentation-graphique-de-la-relation-employé---succursale)
    - [Gestion des rôles](#gestion-des-rôles)
      - [Tableau des permissions de Café Dolbeau](#tableau-des-permissions-de-café-dolbeau)
    - [Programme de fidélité](#programme-de-fidélité)
    - [Les rapports](#les-rapports)
- [Choix techniques](#choix-techniques)
  - [Centralisation de la logique métier](#centralisation-de-la-logique-métier)
  - [Cohérence des données](#cohérence-des-données)
  - [Migration des données (V1 -\> V2)](#migration-des-données-v1---v2)
  - [Migration des données (V2 -\> V3)](#migration-des-données-v2---v3)
  - [Migration des données du D4 vers la V5](#migration-des-données-du-d4-vers-la-v5)

## Implémentation

### Structure du projet

```text
.                               # Racine du projet
├── docker/                     # Conteneurs, Compose, nginx et Gunicorn
├── infra/                      # Terraform, déploiement et tests d’infrastructure
├── docs/                       # Documentation du projet
│   ├── adr/                    # Décisions d’architecture
│   ├── conception.md
│   ├── deploiement.md
│   └── migration.md
├── scripts/                    # Configuration, migration et données de démonstration
├── src/
│   ├── config/                 # Configuration Django et routes
│   ├── CafeDolbeau/            # Application Django
│   │   ├── admin/              # Administration des modèles
│   │   ├── forms/              # Formulaires
│   │   ├── management/commands/ # Soldes, démonstration et migrations par version
│   │   ├── migrations/         # Migrations de la base de données
│   │   ├── static/             # Fichiers CSS et JavaScript
│   │   ├── templates/          # Pages et fragments HTML
│   │   ├── test/               # Tests Django
│   │   ├── tests_js/           # Tests JavaScript
│   │   ├── views/              # Vues Django
│   │   ├── models.py           # Modèles de données
│   │   ├── permissions.py      # Rôles et accès aux succursales
│   │   ├── promotions.py       # Promotions et compteurs associés
│   │   ├── rapports.py         # Calcul et export des rapports
│   │   └── services.py         # Logique métier des opérations
│   └── manage.py               # Commandes Django
├── .env.example                # Variables d’environnement documentées
├── .gitignore
├── AGENTS.md
├── AI-USAGE.md
├── README.md
└── requirements.txt            # Dépendances Python
```


### Déploiement D5 : deux EC2, ALB et RDS

La cible D5 remplace le tunnel par Cloudflare en proxy HTTPS devant un ALB AWS.
Le certificat de l'ALB est géré par ACM et Cloudflare vérifie l'origine en mode
Full (strict). Deux EC2 `t3.micro` utilisent les mêmes images construites par SHA;
Nginx publie seulement 8080, accessible depuis le groupe de sécurité de l'ALB.
Le groupe des EC2 peut accéder à RDS uniquement sur 5432. SSH est fermé après
bascule; les opérations passent par SSM. La base est un RDS PostgreSQL 17
Single-AZ privé, chiffré, avec un jour de sauvegardes automatiques selon
l'[ADR-0024](adr/0024-RETENTION_RDS_D5.md), qui remplace la durée initiale.

Les sessions Django sont partagées dans RDS et la clé Django est commune aux
deux instances. Chaque EC2 collecte ses statiques. `/healthz` exécute `SELECT 1`
et retourne 503 si PostgreSQL est indisponible; Nginx adapte le Host des sondes
ALB au domaine autorisé. Les migrations sont centralisées sur EC2 #1, sous
verrou consultatif PostgreSQL, avec marqueur du SHA pour les reprises. Le
coordinateur draine et met à jour une cible à la fois, attend sa santé ALB,
puis passe à la suivante. Le schéma doit rester compatible pendant cette coexistence.

Les secrets GitHub produisent un même `runtime.conf` privé distribué aux deux
hôtes; le mot de passe RDS est une entrée Terraform éphémère en écriture seule.
Le pipeline distingue préparation sans interruption D4, bascule avec écritures
figées, puis rolling. Il conserve l'EC2 et les volumes D4, compare comptages et
soldes avant/après restauration, puis les soldes après migrations. La maintenance
reste active jusqu'à validation du domaine et réouverture explicitement confirmée.
Les détails, procédures de récupération et preuves encore à recueillir sont
dans le [guide V5](deploiement.md) et l'[ADR-0021](adr/0021-DEPLOIEMENT_D5.md).
Cette architecture est préparée dans le dépôt; son exécution AWS reste à vérifier.
Le lanceur `infra/scripts/deployer.py` coordonne ces modes depuis le dépôt
existant, fige le SHA et conserve l'étape et l'ID Actions pour reprendre le
suivi. Il réutilise `production`; les validations de plan et les interventions
DNS restent humaines, sans lecture de fichier de configuration privé.
Selon l'[ADR-0023](adr/0023-ENVIRONNEMENT_PRODUCTION.md), seul `production`
est utilisé : le lanceur affiche le plan, attend une confirmation, puis déclenche
une exécution distincte liée au paquet sauvegardé par son ID et son empreinte.
Le workflow vérifie provenance, version, options et configuration avant
l'application. La confirmation locale ne remplace pas la revue humaine du cours.
Selon l'[ADR-0025](adr/0025-CONFIRMATIONS_DEPLOIEMENT.md), Entrée confirme les
vérifications du lanceur; `non` arrête en conservant le suivi. Les mots
historiques, dont `APPLIQUER`, restent facultatifs et acceptés sans égard à la casse.
Le mode `fresh` installe D5 sans D4 : préparation sur état applicatif vide,
deux EC2 t3.micro directement filtrées, vérification de la base RDS vide puis
migrations et démarrage en maintenance. Les modes techniques `fresh_prepare`
et `fresh` précèdent la même ouverture `rolling`. Ce parcours n'importe aucune
donnée et ne remplace pas la preuve de transfert d'un D4 existant. Il complète
l'architecture selon l'[ADR-0022](adr/0022-INSTALLATION_D5_NEUVE.md).

### Déploiement AWS avec Cloudflare Tunnel et Nginx HTTPS

Cette section conserve l'architecture D4. Le déploiement cible D5 est décrit
dans la section précédente et dans le [guide V5](deploiement.md).

Le déploiement AWS est défini dans
[docker/compose.prod.yaml](../docker/compose.prod.yaml). Une seule instance EC2
héberge les conteneurs et leurs volumes persistants. Le domaine public est
publié par Cloudflare Tunnel ; son enregistrement DNS est un CNAME vers le tunnel.
La configuration locale reste dans [docker/compose.yaml](../docker/compose.yaml).

```mermaid
flowchart LR
    subgraph internet["Internet"]
        navigateur["Navigateurs des deux cafés<br/>et du propriétaire"]
        cloudflare["Cloudflare<br/>Domaine public et terminaison HTTPS"]
        admin["Administrateur<br/>Adresse IP autorisée"]
    end

    subgraph aws["AWS — une instance EC2"]
        sg["Groupe de sécurité<br/>Entrant : TCP 80 et 443 publics<br/>TCP 22 depuis les IP autorisées<br/>Sortant : trafic autorisé"]
        ssh["SSH sur EC2<br/>port 22"]
        certbot["Certbot : conteneur ponctuel<br/>Validation DNS-01 Cloudflare<br/>Renouvellement : timer systemd"]
        certificats[("Certificat Let's Encrypt<br/>/opt/cafedolbeau/tls/served")]

        subgraph reseau["Réseau Compose : default"]
            tunnel["cloudflared<br/>Connexion sortante vers Cloudflare"]
            subgraph nginx["proxy : nginx — un seul conteneur"]
                proxy["Application<br/>8443 : HTTPS interne du tunnel<br/>8080 : HTTP interne de transition"]
                redirection["Entrées publiques de redirection<br/>8081 : HTTP ; /healthz disponible<br/>8444 : HTTPS ; toutes les URL redirigées"]
            end
            app["app : Gunicorn / Django<br/>port interne 8000"]
            db["db : PostgreSQL<br/>port interne 5432"]
            init["init : service ponctuel<br/>migrate puis collectstatic"]
            secrets["secrets : service ponctuel<br/>préparation des secrets"]
        end

        subgraph volumes["Volumes Docker persistants sur le disque EC2"]
            postgres_data[("postgres_data")]
            staticfiles[("staticfiles")]
            runtime_secrets[("runtime_secrets")]
        end
    end

    navigateur -->|"HTTPS : 443"| cloudflare
    tunnel -.->|"Établit le tunnel chiffré sortant"| cloudflare
    cloudflare -->|"Requêtes via le tunnel établi"| tunnel
    tunnel -->|"HTTPS : proxy:8443<br/>Certificat et nom du domaine vérifiés"| proxy
    navigateur -->|"Accès direct : IP EC2<br/>HTTP : 80 ou HTTPS : 443"| sg
    sg -->|"80 vers proxy:8081<br/>443 vers proxy:8444"| redirection
    redirection -.->|"308 vers le domaine HTTPS<br/>Le navigateur repasse par Cloudflare"| navigateur
    admin -->|"SSH : 22"| sg
    sg --> ssh
    certbot -->|"Publication et rechargement nginx"| certificats
    proxy -.->|"Certificat et clé en lecture seule"| certificats
    redirection -.->|"Même certificat et clé en lecture seule"| certificats
    proxy -->|"HTTP : app:8000"| app
    app -->|"SQL : db:5432"| db
    init -->|"Migrations"| db
    db -->|"Lecture et écriture"| postgres_data
    init -->|"Écriture : collectstatic"| staticfiles
    proxy -->|"Lecture seule : /static/"| staticfiles
    secrets -->|"Écriture"| runtime_secrets
    app -.->|"Lecture seule"| runtime_secrets
    db -.->|"Lecture seule"| runtime_secrets
    init -.->|"Lecture seule"| runtime_secrets
```

Une requête vers le domaine public passe du navigateur à Cloudflare en HTTPS.
Le conteneur `cloudflared` établit une connexion sortante chiffrée vers Cloudflare,
qui transmet les requêtes par ce tunnel à nginx en HTTPS sur `proxy:8443`.
Cloudflared vérifie le certificat Let's Encrypt avec le domaine public configuré
comme **Origin Server Name**. Le port `8080` reste disponible en interne pour la
transition HTTP et les contrôles de santé. Le tunnel ne
nécessite aucun port entrant dédié sur EC2. nginx transmet les requêtes applicatives
à Gunicorn, qui exécute Django ; Django consulte PostgreSQL au besoin. Les réponses
reviennent par le même chemin. nginx sert directement `/static/` depuis le volume
`staticfiles`.

Le groupe de sécurité autorise les ports 80 et 443 depuis Internet et le port 22
uniquement depuis les adresses IP administratives configurées. Le port 80 de
l’instance est publié vers `8081` : `/healthz` répond directement pour les contrôles
de santé, et les autres chemins redirigent vers le domaine HTTPS. Le port public
443 est publié vers `8444`, qui redirige toutes les URL vers ce même domaine avec
un statut 308, en conservant le chemin et les paramètres. Le navigateur suit alors
le chemin Cloudflare et tunnel ; nginx ne relaie pas lui-même la requête vers
Cloudflare. L’entrée interne `8443` sert l’application sans redirection, ce qui
évite une boucle. Les ports de Gunicorn et de PostgreSQL restent internes au
réseau Compose. La configuration des accès AWS est définie dans
[infra/app/main.tf](../infra/app/main.tf).

Certbot obtient le certificat par validation DNS-01 et le timer systemd vérifie
son renouvellement deux fois par jour. Les deux écoutes HTTPS de nginx utilisent
la même paire certificat/clé montée en lecture seule et rechargée après
renouvellement. Un accès HTTPS par IP affiche un avertissement avant la redirection,
car le certificat couvre le domaine et non l’IP. Les redirections publiques ne
fournissent pas d’accès de secours si Cloudflare est indisponible.
L’[ADR-0017](adr/0017-CLOUDFLARE.md) explique le choix du tunnel au D4.
Le [transfert vers la V5](deploiement.md#transférer-les-données-du-d4)
retire ce tunnel et confie la terminaison HTTPS dans AWS à l’ALB.

Lors du déploiement, `secrets` prépare les secrets, puis PostgreSQL démarre. Le
service `init` applique les migrations et collecte les fichiers statiques avant le
démarrage de Gunicorn, de nginx et du tunnel. Docker démarre au boot de l’instance
et les services permanents utilisent `restart: unless-stopped`. Un redémarrage de
l’instance réutilise les volumes et ne relance pas les services ponctuels terminés.
Les données, fichiers statiques et secrets sont conservés tant que les volumes et
le disque EC2 sont conservés.

### Clients


Un client est constitué des éléments suivants :

- **id** : La clé primaire du client.
- **nom_complet** : Le nom complet du client.
- **telephone** : Le numéro de téléphone du client (UNIQUE).
- **courriel** : Le courriel du client (UNIQUE).
- **nombre_cafes_prepayes** : Le nombre de cafés prépayés qu'il possède.
- **nombre_cafes_achetes** : Le nombre total de cafés achetés.
- **nombre_cafes_fidelite** — Total des étampes communes, y compris les bonus V5. Les promotions historiques ont leur propre progression.
- **nombre_cafes_gratuits** : Le nombre de cafés gratuits disponibles.
- **compteurs_promotion** — Suivi des bonus nets par promotion V5 et des anciennes réserves promotionnelles.
- **est_actif** : Indique si le client est actif.

Lors de l'inscription, le client doit donner son courriel ou son numéro de téléphone. Il est aussi possible de donner les deux.
Cette vérification est faite à l'aide de la redéfinition de la fonction `clean` de la classe `Model`.
On peut chercher un client à l'aide de l'un de ces trois champs : nom, téléphone ou courriel.
Le téléphone et le courriel permettent de distinguer deux homonymes.

Pour faciliter l'inscription des clients, nous avons choisi de permettre la création d'un compte aussi bien avec le téléphone qu'avec le courriel.
Pour les cafés, nous avons préféré en faire des attributs du client puisqu'au final, ce ne sont que des chiffres incrémentés et décrémentés. Cela ne servait à rien de complexifier notre BD avec des tables séparées.
Les cafés gratuits ont été mis à part puisqu'ils ne sont pas considérés dans le nombre total de cafés : ils n'ont pas été achetés.

Un client peut être désactivé, auquel cas aucune transaction ne peut être ajoutée sur son profil. S'il est désactivé : `est_actif = false` ; sinon : `est_actif = true`.

#### Suppression d'un client

Avant d'effectuer une suppression, on vérifie les permissions de l'employé. On s'assure également que le client ne participe pas à une fusion en cours et que ses compteurs n'ont pas été modifiés depuis la dernière confirmation.
La suppression se déroule comme suit :

1. S'il n'existe pas, on crée le client fictif avec l'ID `-1`, nommé `Client Supprimé`.
2. Les transactions du client à supprimer sont transférées au client fictif.
3. On enregistre la suppression dans le journal d'administration.
4. On supprime la fiche du client avec `delete()`.

#### Fusion de deux clients

Lors d'une fusion, deux clients doivent être sélectionnés et il faut choisir quel compte conserver pour la fusion. Le client conservé est appelé `client conservé` et l'autre `client source`.
Avant d'effectuer la fusion, on vérifie les permissions de l'employé. On s'assure également que les deux clients sont actifs, qu'aucune autre fusion en cours ne les concerne et que leurs compteurs n'ont pas été modifiés depuis la dernière confirmation.
La fusion se déroule comme suit :

1. Les compteurs des deux clients sont additionnés (aucun café gratuit n'est accordé).
2. Les transactions du `client source` sont transférées au `client conservé`.
3. Le client source est désactivé.

Le retour en arrière est possible tant qu'aucune transaction n'est effectuée sur le `client conservé`. À la suite d'une transaction, la fusion est définitive et le `client source` est supprimé.

### Achat d'articles

Lorsqu'un client achète un café, le modèle `TransactionCafe` est utilisé.
Ce modèle contient les attributs suivants :

- **type_transaction** : Permet de savoir si la transaction est un achat, un café prépayé, un café gratuit ou l'utilisation d'un café prépayé ou gratuit.
- **client** : ID du client.
- **client_origine_id** : Si un client est supprimé, cet attribut permet de le différencier des autres.
- **quantite** : Nombre de cafés.
- **date_creation** : Date de la transaction.
- **employe** : Employé ayant enregistré la transaction.
- **operation_id** : UUID commun aux lignes d’une même opération, permettant de les regrouper pour une annulation.
- **variation_achetes** : Variation du compteur de cafés achetés causée par cette transaction.
- **variation_prepayes** : Variation du compteur de cafés prépayés causée par cette transaction.
- **variation_gratuits** : Variation du compteur de cafés gratuits causée par cette transaction.
- **variation_fidelite** — Variation de la fidélité commune, bonus compris.
- **variation_progression_promotion** : Variation de la progression du client dans la promotion causée par cette transaction.
- **variation_gratuits_promotion** : Variation du nombre de cafés gratuits disponibles dans la promotion causée par cette ligne.
- **succursale** — Succursale qui a enregistré la transaction.
- **promotion** — Promotion appliquée à cette ligne, le cas échéant.
- **etampes_bonus** — Part des étampes qui dépasse une étampe par café acheté directement.
- **seuil_fidelite_applique** — Seuil enregistré lors de l’achat bénéficiant d’une promotion V5.


Les variations mémorisent les effets de chaque ligne pour pouvoir les inverser lors d’une annulation. Une valeur positive ajoute des cafés, une valeur négative en retire et zéro laisse le compteur inchangé. Pour les anciennes transactions, ces champs peuvent être à `NULL` : leurs effets doivent alors être renseignés par un gérant avant l’annulation.

Le champ `type_transaction` permet de savoir quoi faire selon le type de transaction via la vue `ajouter_cafes_client`, qui utilise la fonction `ajouter_cafes`.

- **ACHAT** -> Achat classique : on incrémente de *quantite* le nombre de cafés et on vérifie si un café doit être gratuit.
- **PREPAYE** -> Ajout de *quantite* × 10 cafés prépayés au compte du client + *quantite* cafés gratuits.
- **GRATUIT** — Ligne de récompense créée par le service lorsqu’un ou plusieurs seuils sont franchis.
- **UTILISE** — Consommation de cafés gratuits ou prépayés. Le surplus donne lieu à une ligne d’achat direct.


#### Onzième café gratuit et cartes prépayées

##### Calcul des cafés gratuits

Hors promotion, le nombre de cafés gratuits accordés au client est calculé à partir du compteur de fidélité habituelle :

- **gratuit** : Nombre de cafés gratuits accordés lors de la transaction ;
- **total** : Valeur de `nombre_cafes_fidelite` avant la transaction ;
- **achat** : Nombre de nouveaux achats admissibles à la fidélité habituelle, excluant les cafés consommés à partir des réserves gratuites ou prépayées ;
- **regle** : Seuil de fidélité habituelle en vigueur, donné par `seuil_gratuite_actif`.

```math
gratuit = (total + achat)\;\mathrm{DIV}\;regle - total\;\mathrm{DIV}\;regle
```

La caisse effectue ce calcul dans `ajouter_cafes` de
[services.py](../src/CafeDolbeau/services.py). Elle lit le seuil actif de
`ParametresCafe` une fois par opération. Le modèle expose aussi la formule
dans `calculer_cafes_gratuits`. Les étampes restantes correspondent à
`nombre_cafes_fidelite % seuil_gratuite_actif`. Pour une promotion V5,
`achat` est remplacé par le nombre d’étampes obtenu
[après application de la promotion](#programme-de-fidélité).

Le compteur `nombre_cafes_achetes` conserve tous les achats, y compris ceux
effectués pendant une promotion. Dans le **régime historique**, ces achats font avancer
le compteur promotionnel et la fidélité habituelle reste inchangée. Par exemple,
un client ayant 9 achats admissibles qui achète 4 cafés en promotion passe à
13 achats au total, mais conserve 9 étampes habituelles pour un seuil de 10.


##### Explication de la logique

Une carte ajoute dix cafés prépayés et un café gratuit, quel que soit le
seuil de fidélité. Ces deux réserves sont distinctes. Leur utilisation
n’augmente ni le total des achats ni les étampes. Les récompenses de la
réserve commune n’expirent pas. Les anciennes promotions ont leur propre
réserve, utilisable seulement pendant leur période de validité.

###### Tableau explicatif

| Situation                             | Résultat attendu pour regle = 10                   |
| ------------------------------------- | -------------------------------------------------- |
| 9 achats admissibles, puis achat de 1 café hors promotion | Compteur de fidélité : 10 ; ajout de 1 récompense |
| Utilisation de cette récompense       | Solde gratuit diminué de 1 ; total acheté inchangé |
| Achat de 2 cartes                     | +20 prépayés, +2 gratuits             |

##### Consommation

À la demande du client, la caisse utilise d’abord les cafés gratuits d’une
ancienne promotion active, puis les cafés gratuits communs et les crédits
prépayés. Le service enregistre automatiquement le reste en achat direct
dans la même opération. Pour conserver une partie des crédits, on peut
séparer la consommation voulue et l’achat direct en deux opérations.

#### Annuler une transaction

Une annulation se déroule ainsi :

1. Une vérification des permissions est effectuée.
   - Si les transactions datent de la V1, seul le gérant peut les annuler.
2. Regroupement des lignes de la transaction grâce à leur UUID commun.
   - Si les transactions datent de la V1, c'est à l'employé de lier les transactions manuellement.
   - Si les paramètres de variation sont NULL, l'employé doit les spécifier.
3. Les opérations sont inversées dans le bon client.
   - Les compteurs ne descendent jamais sous 0.
4. L'annulation est enregistrée dans le modèle `AnnulationTransaction`.


### Paramètres des cafés gratuits

Pour simplifier la gestion des paramètres des cafés gratuits, une section complète a été ajoutée dans l'administration. Cette section découle du modèle `ParametresCafe`. Ce modèle a les attributs suivants :

- **id** : Identifiant numérique.
- **cafes_pour_gratuite** : Le nombre de cafés pour en avoir un gratuit (*quantite*).
- **cafes_pour_gratuite_precedent** : Le nombre précédent de cafés pour en avoir un gratuit.
- **date_application** : La date à laquelle on utilise `cafes_pour_gratuite` au lieu de `cafes_pour_gratuite_precedent`.

Il a les méthodes suivantes :

- `calculer_cafes_gratuits()` -> Permet de calculer le nombre de cafés gratuits à accorder
- `charger` -> Permet de charger le modèle en objet et de le retourner
- `seuil_gratuite_actif` -> Retourne le bon seuil de cafés selon la date courante

Il permet d'avoir une certaine flexibilité si de nouvelles règles ou contraintes doivent être implémentées.

### Création des rapports

Pour créer des rapports :

1. Le gérant doit sélectionner les types de transactions et la période.
2. Les paramètres sont validés à l'aide de la classe `RapportForm`.
3. Une requête récupère les informations associées aux paramètres sélectionnés.
4. Les quantités nettes sont calculées en soustrayant les quantités annulées des quantités enregistrées.
5. Les données sont regroupées dans un objet `Rapport` et les détails par transaction sont dans des objets `EvenementRapport`. Tous ces objets sont en mémoire ; aucun n'est en BD.
6. La vue transmet un résultat en HTML. Il est possible d'exporter le rapport en Excel grâce à la bibliothèque `openpyxl`.

### Gestion des permissions

Trois rôles applicatifs sont définis à l’aide des groupes et des permissions Django :

| Rôle | Permissions applicatives principales | Périmètre |
| --- | --- | --- |
| Barista | `acces_base` | Les succursales auxquelles il est affecté. |
| Gérant | `acces_base`, `acces_gerant` | Ses succursales pour les opérations, les annulations et les rapports. |
| Propriétaire | `acces_base`, `acces_gerant`, `acces_proprietaire` | Toutes les succursales, y compris celles créées ultérieurement, sans affectation nécessaire. |

Les décorateurs `@acces_base_requis`, `@gerant_requis` et `@proprietaire_requis`
protègent les vues selon le rôle. Pour les pages de caisse, `@succursale_requise`
vérifie aussi la succursale indiquée dans l’URL. Les fonctions
`succursales_autorisees` et `verifier_acces_succursale`, dans
[permissions.py](../src/CafeDolbeau/permissions.py), centralisent ce contrôle.

Les vérifications sont effectuées côté serveur. Le formulaire de connexion
refuse un employé sans accès à la succursale mémorisée pour la caisse. Les
services revérifient ses droits avant l’enregistrement, et les rapports avant
leur génération, afin de tenir compte d’un retrait d’affectation.

Dans l’administration, les méthodes comme `has_add_permission` et
`has_delete_permission`, les requêtes filtrées et les validations des formulaires
limitent les actions et les données accessibles. Le Propriétaire gère les
succursales, les comptes applicatifs, leurs rôles et leurs affectations. Un
Gérant ne peut créer que des Baristas et gérer leurs affectations dans son
périmètre. La fiche client reste commune au réseau, comme expliqué dans
l’[ADR-0010](adr/0010-ROLES.md).

Le Propriétaire est distinct du superutilisateur Django : il ne peut ni gérer
les comptes superutilisateurs ni modifier les privilèges techniques. Le premier
Propriétaire est désigné par un superutilisateur.

### Gestion des différentes succursales

La gestion des succursales se fait à l'aide des modèles `Succursale` et `AffectationEmployeSuccursale`.

Le choix d’identifier la succursale dans l’URL de la caisse est justifié dans
l’[ADR-0009 — Comment différencier deux succursales](adr/0009-SUCCURSALE.md). Se choix prend en compte que les employés ont accès au raccourcis de la caisse qui redirige vers le site web. Ils n'ont pas accès à l'URL. Dans un cas réel, on aurait planifié l'utilisation d'un VPN pour éviter que n'importe qui puisse accéder à l'application et on baserait la succursale selon l'ip de la caisse.

Une succursale est constituée des attributs suivants :

- **id** : La clé primaire de la succursale.
- **nom** : Le nom attribué à la succursale.

Le modèle `AffectationEmployeSuccursale` permet de garder une trace des lieux de travail de chaque employé. Ce modèle est constitué des attributs suivants :

- **id** : La clé primaire de la relation entre un employé et une succursale.
- **employe_id** : Une clé étrangère qui permet de retrouver l'employé.
- **succursale_id** : Une clé étrangère qui permet de retrouver la succursale.

On peut représenter cette relation entre un employé et une succursale de la manière suivante :

##### Représentation graphique de la relation employé - succursale

```mermaid
erDiagram
    Employe ||--o{ AffectationEmployeSuccursale : "est affecté"
    Succursale ||--o{ AffectationEmployeSuccursale : "accueille"

    Employe {
        int id PK
        string username
    }

    Succursale {
        bigint id PK
        string nom
    }

    AffectationEmployeSuccursale {
        bigint id PK
        int employe_id FK
        bigint succursale_id FK
    }
```
#### Gestion des rôles

Cette relation est, entre autres, utile pour empêcher un gérant de consulter ou de gérer une succursale qui ne fait pas partie de son périmètre. En effet, avec l'arrivée des succursales et du rôle de **Propriétaire**, la gestion des permissions devient plus restrictive. Il faut vérifier si l'employé peut accéder au *tableau de bord* de la succursale et aux autres fonctionnalités. 

##### Tableau des permissions de Café Dolbeau

| Fonction                                    | Propriétaire     | Gérant          | Barista                                                    |
| ------------------------------------------- | ---------------- | --------------- | ---------------------------------------------------------- |
| Dix dernières transactions d’un client      | Tout le réseau   | Tout le réseau  | Tout le réseau                                             |
| Enregistrer une opération                   | Toute succursale | Ses succursales | Ses succursales                                            |
| Annuler une transaction                     | Tout le réseau   | Ses succursales | Ses propres transactions récentes, dans la succursale active |
| Liste des transactions dans l’administration | Tout le réseau   | Ses succursales | Aucun accès                                                |
| Rapports et exports                         | Tout le réseau   | Ses succursales | Refusés                                                    |
| Gérer une promotion V5                      | Un ou plusieurs cafés, ou tout le réseau | Un de ses cafés par promotion | Refusé |
| Choisir entre deux promotions               | Tout le réseau et choix locaux | Choix local dans ses cafés | Refusé |

#### Programme de fidélité

La gestion des promotions et de leurs compteurs partagés entre les succursales
participantes est justifiée dans l’[ADR-0011 — Gestion de la fidélité avec plusieurs succursales](adr/0011-PROMOTIONS.md).

Le Devoir 5 ajoute les promotions à **étampes communes**, documentées dans
les ADR [0018 — configuration](adr/0018-PROMOTIONS_CONFIGURABLES.md),
[0019 — fidélité](adr/0019-FIDELITE_PROMOTIONS.md) et
[0020 — coût](adr/0020-COUT_PROMOTIONS.md).

```mermaid
erDiagram
    Promotion ||--o{ PromotionSuccursale : concerne
    Succursale ||--o{ PromotionSuccursale : participe
    Promotion ||--o{ ChoixPromotion : autorise
    Succursale ||--o{ ChoixPromotion : choisit
    Client ||--o{ CompteurPromotion : possede
    Promotion ||--o{ CompteurPromotion : suit
    Client ||--o{ TransactionCafe : effectue
    Succursale ||--o{ TransactionCafe : enregistre
    Promotion |o--o{ TransactionCafe : appliquee
    TransactionCafe ||--o| AnnulationTransaction : compensee
```

Les nouvelles promotions utilisent le régime `bonus`. `Promotion.frequence`
définit une période avec fin obligatoire ou un jour de la semaine avec fin
facultative. Les [dates](adr/0027-DEBUT_PROMOTION.md) sont inclusives dans
le fuseau de Toronto. La portée `reseau` inclut les futures succursales.
Une sélection de cafés utilise `PromotionSuccursale`. La fréquence, le jour,
le nombre d’étampes et la portée sont configurables dans l’administration
avant [utilisation](adr/0028-MODIFICATION_PROMOTION.md).

Il n’y a aucun cumul. Une limitée peut remplacer une récurrente selon son choix
explicite `priorite_recurrence`, éventuellement remplacé par un `ChoixPromotion`
local. Le choix est figé au premier achat direct dans le café pendant la période.
Après fin ou arrêt de la limitée, la récurrence reprend automatiquement. Si la
récurrente est retenue, la limitée reste inactive pendant toute sa période. Les
gérants peuvent gérer les nouvelles promotions locales et les choix de leurs
cafés, sans modifier les promotions réseau.

**Calcul à la caisse.** [`promotion_courante`](../src/CafeDolbeau/promotions.py)
choisit l’offre applicable à la succursale. Dans la transaction atomique,
[`ajouter_cafes`](../src/CafeDolbeau/services.py) détermine la quantité `q`
achetée directement après consommation éventuelle des réserves. Pour une
offre de `N` étampes par achat, le client reçoit `q × N` étampes communes,
dont `q × (N − 1)` bonus. Sans offre, `N = 1`. Seule la partie achetée
augmente `nombre_cafes_achetes`. Le service compte les seuils franchis
et crédite les récompenses dans la réserve commune.

Par exemple, une carte de dix cafés avec son gratuit couvre onze cafés sur
douze. Avec une offre triple, la ligne de consommation des onze cafés
n’a aucune promotion. La ligne d’achat du douzième reçoit trois étampes,
dont deux bonus. Si le client avait neuf étampes au seuil de dix, il en a
maintenant douze et reçoit un gratuit. Cette récompense porte aussi la
promotion, sans bonus supplémentaire. Voir l’[ADR-0026](adr/0026-CREDITS_ET_TRACE_PROMOTION.md).

`CompteurPromotion.etampes_bonus` suit les bonus nets du client pour cette
promotion. Une [annulation](adr/0029-ANNULATION_BONUS.md) retire les
variations enregistrées sans créer de dette. L’arrêt de la promotion
laisse les récompenses communes disponibles.

**Rapports.** [`generer_rapport`](../src/CafeDolbeau/rapports.py) compte les
bonus à la date d’achat et les retraits à la date d’annulation. Il additionne
les bonus signés divisés par le seuil de chaque achat. Dans l’exemple,
deux bonus au seuil de dix valent 0,2 café théorique. Le rapport HTML et
l’export Excel séparent chaque café du total de la sélection. Ce calcul est
indépendant du filtre des types de transactions.

**Compatibilité :** les paragraphes suivants décrivent les promotions du régime
historique, conservées sans conversion. Elles remplacent la fidélité normale par
leur seuil propre pendant leur validité et utilisent les trois modèles
`Promotion`, `PromotionSuccursale` et `CompteurPromotion`.

Le modèle `Promotion` est constitué des attributs suivants :

- **id** : La clé primaire.
- **nom** : Le nom donné à la promotion.
- **cafes_pour_gratuite** : Le nombre de cafés à acheter pour en obtenir un gratuit pendant la promotion.
- **date_debut** : La date de début de la promotion.
- **date_fin** : La date de fin de la promotion.
- **annulee_le** : La date d'annulation de la promotion (`NULL` si elle n'est pas annulée).
- **annulee_par** : L'identifiant de l'employé qui a annulé la promotion (`NULL` si elle n'est pas annulée).
- **motif_annulation** — Motif facultatif de l’arrêt.

Pour affecter les promotions aux succursales, le modèle `PromotionSuccursale` est utilisé. Ce modèle est constitué des attributs suivants :

- **id** : La clé primaire.
- **promotion_id** : L’identifiant de la promotion référencée par la clé étrangère `promotion`.
- **succursale_id** : L’identifiant de la succursale participante référencée par la clé étrangère `succursale`.

Lorsqu'une promotion est affectée à une succursale, elle ne peut pas être retirée d'une seule succursale pendant sa période de validité. Ce choix a été fait pour éviter certaines confusions chez les clients. Soit on l'annule pour toutes les succursales, soit on ne l'annule pas. En cas d'annulation, le propriétaire qui l'a annulée est enregistré, ainsi que la date et le motif de l'annulation.

Chaque promotion a son propre compteur, indépendant du compteur de base des cafés gratuits. Pour faire le lien avec les clients, le modèle `CompteurPromotion` est utilisé. Ce modèle est constitué des attributs suivants :

- **id** : La clé primaire.
- **promotion_id** : L’identifiant de la promotion référencée par la clé étrangère `promotion`.
- **client_id** : L’identifiant du client référencé par la clé étrangère `client`.
- **cafes_gratuits** — Nombre de cafés gratuits disponibles dans cette promotion historique.
- **progression** — Nombre de cafés accumulés vers la prochaine récompense.


De cette manière, un même client retrouve son compteur dans les différentes
succursales participantes. Ses anciens compteurs restent consultables, mais une
seule promotion s’applique à un achat dans une succursale donnée.

#### Les rapports

L’attribution des transactions aux rapports de chaque succursale, notamment pour
les cafés gratuits gagnés et utilisés dans des cafés différents, est justifiée
dans l’[ADR-0012 — Gestion des rapports avec plusieurs succursales](adr/0012-RAPPORTS_SUCCURSALES.md).

La gestion des rapports comprend une section supplémentaire : la sélection des succursales. Un gérant a accès aux succursales de son périmètre, tandis qu'un propriétaire a accès à toutes les succursales. Dans le rapport, la synthèse et le détail des totaux sont présentés séparément pour chaque succursale sélectionnée, puis pour l'ensemble de la sélection.


## Choix techniques

### Centralisation de la logique métier

Les opérations sur les cafés, les annulations, les suppressions et les fusions sont centralisées dans [services.py](../src/CafeDolbeau/services.py).

### Cohérence des données

Les opérations qui modifient plusieurs données utilisent la fonction `_avec_clients_verrouilles`. Celle-ci utilise `transaction.atomic()` pour garantir que toutes les données sont enregistrées ou que l'opération est complètement annulée. Cela évite de modifier les compteurs d'un client sans enregistrer la transaction correspondante.


### Migration des données (V1 -> V2)

Pour préserver l'intégrité des données de la `V1`, les champs ajoutés acceptent la valeur `NULL`. Les opérations qui nécessitent ces champs ajoutés se font manuellement pour les lignes qui datent de la `V1`.

### Migration des données (V2 -> V3)

La migration rattache les transactions de la V2 à la succursale nº 1.
Les employés existants y sont affectés. Les nouveaux champs facultatifs
sans valeur historique restent à `NULL`.

Les étapes, les précautions et les résultats de notre vérification sont
présentés dans la [procédure de migration V2 → V3](migration.md#migrer-les-données-de-la-v2-vers-la-v3).

### Migration des données du D4 vers la V5

La [migration 0021](../src/CafeDolbeau/migrations/0021_promotions_etampes.py)
conserve le régime historique des promotions existantes. Les anciennes
transactions ont zéro bonus et aucun seuil promotionnel enregistré. Les
nouvelles promotions créées par l’administration utilisent le régime `bonus`.
Le [test de migration](../src/CafeDolbeau/test/test_promotions_etampes.py)
vérifie la conservation des soldes sur PostgreSQL de test. Le
[transfert vers RDS](deploiement.md#transférer-les-données-du-d4) exige en
plus de comparer les données réelles des deux bases.
