# Utilisation de l’IA — Café Dolbeau

L’IA a généré la majorité du code de Café Dolbeau sous notre direction,
étape par étape. Nous lui avons aussi confié la rédaction de tous les tests
automatisés. Nous avons rédigé nous-mêmes la première version du
[README](README.md), puis demandé à l’IA de la retravailler.

**Modèle indiqué dans le journal initial —** `GPT6-ASTRA`.

## Devoir 5

Du 17 au 19 décembre 2026, nous avons travaillé avec Codex sur les promotions
et le déploiement de Café Dolbeau. Nous avons défini les règles métier,
tranché les questions soulevées par l’agent et choisi les solutions à mettre
en œuvre. L’agent a rédigé le code, les tests et une partie de la documentation.
Il a aussi mis en forme ce journal à partir de nos échanges.

- [Trois refus argumentés](#trois-refus-argumentés)
- [Déploiement et incidents](#déploiement-et-incidents)
- [Revue humaine du diff des promotions](#revue-humaine-du-diff-des-promotions)
- [Autres revues techniques](#autres-revues-techniques)
- [Vérification avant la remise](#vérification-avant-la-remise)
- [Réflexion personnelle](#réflexion-personnelle)

### Méthode de travail et protections

#### Script de restauration RDS — 19 décembre 2026

L'équipe a finalement choisi de tester B8 sans supprimer la production et
de tout piloter depuis VS Code. L'agent a ajouté [le lanceur B8](infra/scripts/tester-b8.py)
et [le relevé SSM](infra/scripts/releve-b8.sh), avec attente de la fenêtre RDS,
confirmation avant création, comparaison et rapport local. Ce parcours
automatise la comparaison laissée manuelle dans les étapes antérieures.

Les commandes `python3 -m unittest discover -s infra/tests -p test_b8.py -v`
et `python3 -m unittest discover -s infra/tests -p test_restaurer_rds.py -q`
ont réussi respectivement 6 et 9 tests avec AWS simulé. Le shell a été exécuté
avec Docker simulé et vérifié par `bash -n infra/scripts/releve-b8.sh`.
La suite `python3 -m unittest discover -s infra/tests -v` a exécuté 165 tests
avec deux ignorés et la même erreur de préparation du certificat TLS expiré.
Les 20 tests des protections, le contrôle des fichiers protégés, le format
Terraform et les vérifications du diff ont réussi. La revue humaine et le test
réel sur AWS restent à faire.

L'équipe précise ensuite que la restauration souhaitée concerne une base
supprimée. L'agent étend le script à une sauvegarde automatique conservée,
identifiée par le `DbiResourceId` de la source. La restauration produit une
base distincte; la bascule applicative et la réconciliation Terraform restent
à décider et à effectuer. Neuf tests ciblés et les trois tests de protection
du plan réussissent. La suite infrastructure complète exécute 159 tests,
avec deux ignorés et la même erreur OpenSSL du test TLS mentionnée ci-dessous.
La revue humaine et un essai réel restent à faire; aucune base n'a été supprimée.

L'équipe demande un script de restauration RDS. L'agent a ajouté
[`restaurer-rds.py`](infra/scripts/restaurer-rds.py) pour créer une copie
privée à un instant vérifié, puis contrôler son état et sa configuration. La
comparaison des soldes et comptages reste manuelle. La bascule de l'application
et le cas d'une source supprimée ne sont pas automatisés; voir
[l'ADR-0035](docs/adr/0035-RESTAURATION_RDS.md).

La commande `python3 -m unittest discover -s infra/tests -p test_restaurer_rds.py -v`
a réussi les six tests ciblés, avec AWS simulé. La suite
`python3 -m unittest discover -s infra/tests -v` a exécuté 156 tests, avec deux
ignorés et une erreur dans la préparation du test TLS existant : la commande
OpenSSL de certificat expiré refuse `-days -1`. Les 20 tests de protections,
le contrôle des fichiers protégés et `terraform fmt -check -recursive infra`
ont réussi. Aucune ressource AWS n'a été créée; l'essai réel et la revue
humaine du diff restent à faire.

#### Ajout de la récupération EC2 — 19 décembre 2026

L'équipe demande de pouvoir relancer le service après la suppression d'une
ou des deux EC2. L'agent ajoute le mode `recover` au lanceur et au workflow,
avec la version déjà déployée indiquée explicitement. Le plan conserve les
protections existantes et un contrôle supplémentaire limite les changements
aux créations des EC2 manquantes. La base RDS reste en place, sans migration
ni transfert SQL. Le serveur encore sain continue de servir. Le besoin et
l'implémentation à revoir sont consignés dans l'[ADR-0034](docs/adr/0034-RECUPERATION_EC2.md).

L'agent a exécuté `python3 -m unittest discover -s infra/tests -p
test_ec2_recovery.py -v` : les 12 tests de récupération réussissent. Le premier
passage de `python3 -m unittest discover -s infra/tests -v`, avant les trois
derniers tests ajoutés, a exécuté 147 tests avec deux tests ignorés et une
erreur dans la préparation de `TLSCertificateTests` : OpenSSL refuse
`x509 -days -1` pour le certificat expiré fictif. Aucun test TLS n'a été
modifié pour masquer ce problème.

Les 20 tests des protections, le contrôle des fichiers protégés,
`terraform fmt -check -recursive infra`, `git diff --check` et
`git diff --cached --check` ont réussi. Aucun déploiement, aucune suppression
EC2 et aucune lecture de fichier d'environnement privé n'ont été effectués.
La revue humaine du diff, la publication sur main et l'essai réel de reprise
restent à effectuer; aucune approbation humaine du code n'est attestée ici.

**17 décembre 2026.** L'agent nous a proposé de rédiger des consignes, de
tenir un journal ou de combiner les deux avec des contrôles automatisés.
Nous avons retenu la troisième option et décidé de relire le prochain
changement de l’application, celui des promotions.

Les [consignes du projet](AGENTS.md) demandent à l’agent de relever les
ambiguïtés avant de proposer un plan. Nous avons exigé une fiche de décision
(ADR) par demande numérotée. Après l’implémentation et les tests, nous
avons examiné des extraits du diff pour vérifier les choix retenus.

Nous avons interdit à l’agent de lire les fichiers d’environnement privés
et de réécrire les migrations ou les ADR déjà versionnés. Seul `.env.example`
peut servir de référence pour la configuration. Le commit `afa90a8` regroupe
les consignes, le journal, les [protections Codex, Git et CI](docs/hooks.md)
et les changements liés aux promotions.

Le [contrôle du plan Terraform](infra/scripts/check-plan.py) protégeait déjà
les instances EC2, les volumes EBS et leurs rattachements contre la suppression
et le remplacement. Il refusait aussi les modifications du disque racine.
Nous avons conservé ce contrôle. Il ne couvre ni les suppressions de données
SQL ni les commandes Docker exécutées manuellement.

L’agent a exécuté les commandes suivantes depuis la racine du dépôt.

```bash
python3 -m unittest discover -s infra/tests -p test_pipeline.py -k PlanProtectionTests -v
python3 -m unittest discover -s scripts/tests -p test_protections.py -v
```

Les [3 tests du plan](infra/tests/test_pipeline.py) et les
[20 tests des protections](scripts/tests/test_protections.py) ont réussi.
Un de ces tests vérifie que le hook Git bloque réellement un commit dans
un dépôt temporaire. La [revue du 19 décembre](#protections-et-documentation)
précise les limites observées dans notre copie du dépôt.

### Promotions configurables

**17 décembre 2026.** Nous voulions permettre aux gérants de programmer des
promotions dans leurs cafés et au propriétaire d’en mesurer le coût.
L’agent a comparé le code, les tests, la [conception](docs/conception.md)
et l’[ADR-0011](docs/adr/0011-PROMOTIONS.md). Dans la V3, seul le propriétaire
gérait les promotions. Chacune avait son seuil et sa réserve de cafés gratuits,
et deux promotions ne pouvaient pas se chevaucher dans un même café.

#### Trois refus argumentés

**Refus 1 — Additionner les bonus de deux promotions simultanées.**

L’agent avait d’abord proposé de cumuler les bonus. Nous avons refusé parce
que le client aurait aussi reçu les bonus de la promotion écartée par le
gérant. Nous avons retenu une seule promotion par achat. Dans le
[cas de remplacement local](docs/revues/devoir5-promotions-initial.diff#L951-L963),
le gérant choisit la promotion récurrente à trois étampes. Le client reçoit
exactement trois étampes dans ce café. L’autre succursale continue d’appliquer
la promotion à durée limitée. Voir l’[ADR-0018](docs/adr/0018-PROMOTIONS_CONFIGURABLES.md).

**Refus 2 — Reconstituer le suivi des bonus uniquement à partir des transactions.**

Sans compteur, il faudrait recalculer le total à partir des achats et des
annulations. Nous avons gardé un compteur de bonus nets par client et par
promotion, tout en versant les récompenses dans la réserve commune du réseau.
Dans le [test de fusion](docs/revues/devoir5-promotions-initial.diff#L1055-L1064),
les deux bonus du premier client et les trois du second sont regroupés sur
un même compte. Quand on annule la fusion, les valeurs enregistrées avant
l’opération permettent de rétablir les deux soldes d’origine.
Voir l’[ADR-0019](docs/adr/0019-FIDELITE_PROMOTIONS.md).

**Refus 3 — Recalculer le coût des promotions passées avec le seuil actuel.**

Un changement de seuil aurait modifié le rapport d’une période déjà terminée,
même sans nouvel achat ni annulation. Nous avons donc retenu le seuil
enregistré lors de chaque achat. Dans le [test du changement de seuil](docs/revues/devoir5-promotions-initial.diff#L1066-L1076),
cinq bonus accordés au seuil de dix étampes représentent toujours 0,5 café
théorique après le passage à vingt. Le nouveau seuil aurait ramené cette
estimation à 0,25 café. Voir l’[ADR-0020](docs/adr/0020-COUT_PROMOTIONS.md).

#### Autres décisions et mise en œuvre

Nous avons demandé à l’agent de mettre en œuvre le plan de remplacement
temporaire des promotions selon les règles convenues.

- Le propriétaire peut viser tout le réseau, y compris les futures succursales.
  Une récurrence hebdomadaire peut être programmée sans date de fin.
- Le gérant peut faire un choix local pour toute la période. Si la promotion
  limitée remplace la récurrente, cette dernière reprend automatiquement aux
  jours prévus à la fin ou à l’arrêt de la promotion limitée.
- On ne peut pas antidater une promotion. Après sa première utilisation,
  on peut seulement la renommer, la prolonger ou l’arrêter.
- Les cartes prépayées et les anciennes promotions conservent leurs règles
  et leurs soldes. L’annulation d’un achat ne crée aucune dette si le client
  a déjà consommé la récompense.

L’agent a adapté l’administration, l’affichage à la caisse et les rapports
HTML et Excel. Chaque achat admissible conserve la promotion appliquée, les
bonus et le seuil. La migration `0021_promotions_etampes` ajoute les données
nécessaires sans modifier les migrations précédentes.

#### Vérifications et corrections de l’agent

| Problème relevé pendant les tests | Correction et vérification |
| --- | --- |
| Le gérant avait retenu la promotion récurrente, mais la promotion limitée s’appliquait encore les autres jours. | La promotion limitée reste désormais inactive pendant toute la période. Un test couvre les jours sans récurrence. |
| L’administration affichait un champ réservé aux anciennes promotions. | L’agent a adapté les champs au régime choisi et testé la création et la consultation des promotions. |
| Deux tests de migration ne tenaient pas compte des nouveaux champs. | L’agent a vérifié les valeurs historiques `etampes_bonus=0` et `seuil_fidelite_applique=None` en conservant les assertions existantes. |
| Un achat pouvait figer le choix du gérant entre la validation du formulaire et son enregistrement. | L’administration refuse alors la modification et affiche un message au gérant. Un test reproduit ce conflit. |
| Une récurrence sans jour précis pouvait provoquer une erreur lors de la recherche de conflits. | Le formulaire signale le jour manquant. Un test couvre cette saisie incomplète. |

L’agent a lancé la suite applicative dans un projet Docker Compose isolé,
avec ses propres volumes.

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-d5-tests --profile test run --build --rm tests
```

Le 17 décembre, **366 tests Django** sur PostgreSQL, **11 tests JavaScript**
et **20 tests de protection** ont réussi. Pour les contrôles locaux ciblés,
l’agent a utilisé SQLite dans `/tmp`, une valeur fictive pour `SECRET_KEY`
et `PYTHON_DOTENV_DISABLED=1`.
La commande `manage.py check` n’a signalé aucun problème et
`makemigrations --check --dry-run` n’a détecté aucune migration manquante.
L’agent n’a appliqué aucune migration à la base de production.

#### Références Git des promotions

| Étape | Commit |
| --- | --- |
| `BASE` — avant les modifications | `f054d7933599c02d5bb238f110c8cda0f2de1f8c` |
| `INITIAL` et `FINAL` — version relue, sans correction demandée | `afa90a810a80ca958a1119bcd2f9a66c86cff15b` |

Le 19 décembre, l’agent a comparé les 16 fichiers du
[diff initial](docs/revues/devoir5-promotions-initial.diff) au résultat de
`git diff -U0 f054d79 afa90a8 -- src/CafeDolbeau`. Les modifications
correspondent fichier par fichier. La vérification inverse a aussi réussi
sur la version `d66a800`, avant la correction de la consommation des crédits.

```bash
git apply --reverse --check --unidiff-zero docs/revues/devoir5-promotions-initial.diff
```

### Déploiement et incidents

**18 décembre 2026.** Nous avons demandé à l’agent de préparer le déploiement
dans le dépôt en préservant les données du devoir 4 (D4). Nous avons gardé
la responsabilité d’approuver les plans et de déclencher leur application
dans AWS.

#### Architecture et installation

Nous avons retenu Cloudflare comme proxy devant un répartiteur de charge
AWS (ALB), deux serveurs EC2 et une base PostgreSQL privée sur RDS. Nous
avons choisi de conserver le serveur, le disque et le réseau du D4, de
filtrer les accès aux deux serveurs et de prévoir une période de maintenance
pour suspendre les écritures pendant le transfert. L’[ADR-0021](docs/adr/0021-DEPLOIEMENT_D5.md)
consigne ces décisions.

L’agent a préparé le transfert vers une base vide, la conservation de la
sauvegarde et la comparaison des données. Un verrou PostgreSQL empêche les
deux serveurs de lancer les migrations en même temps. Les mises à jour se
font ensuite un serveur à la fois. La maintenance reste active jusqu’à la
confirmation du routage Cloudflare et de la réouverture.

Nous avons aussi demandé une installation sans D4. L’agent a ajouté les phases
`fresh_prepare` et `fresh`, décrites dans l’[ADR-0022](docs/adr/0022-INSTALLATION_D5_NEUVE.md).
Les [tests de ce parcours](infra/tests/test_d5_fresh.py) vérifient que le
script refuse une installation sur une infrastructure existante et s’arrête
avant les migrations si la base est inaccessible ou contient déjà des données.

#### Du premier plan à la confirmation

Nous voulions conserver une seule commande de déploiement et réutiliser la
configuration GitHub du dépôt. L’agent a adapté le [lanceur](infra/scripts/deployer.py)
pour conserver la version du code et l’identifiant de chaque exécution.
Si GitHub ne confirme pas le lancement, le script s’arrête pour éviter
une seconde demande. Pendant ses vérifications, l’agent a corrigé cinq tests qui
tentaient d’accéder à la configuration privée du dépôt. Les permissions
ont bloqué cet accès. Les tests utilisent maintenant un répertoire temporaire.

Nous avons refusé de recopier les variables et les secrets GitHub. Une
première solution utilisait un second environnement, `production-apply`,
pour la revue. Le lancement s’est arrêté lors de la vérification de cet
environnement. L’agent n’a pas pu joindre `api.github.com` pour déterminer
si `production-apply` existait. Nous avons choisi de conserver uniquement
`production` et de relire le plan dans le terminal. L’[ADR-0023](docs/adr/0023-ENVIRONNEMENT_PRODUCTION.md)
décrit les deux exécutions distinctes, l’une pour calculer le plan et l’autre
pour appliquer le plan approuvé.

À notre demande, appuyer sur Entrée après la lecture du plan suffit pour
en autoriser l’application. La saisie de `APPLIQUER` reste facultative.
La réponse `non` arrête le parcours et conserve la progression. Le lanceur
repose la question en cas de réponse inconnue. Si la saisie est interrompue
ou si le flux d’entrée se ferme, le lanceur s’arrête sans donner son accord.
Voir l’[ADR-0025](docs/adr/0025-CONFIRMATIONS_DEPLOIEMENT.md).

#### Incidents observés et corrections

Le guide de déploiement regroupe les [exécutions GitHub Actions du 18 décembre](docs/deploiement.md#exécutions-github-actions-du-18-décembre-2026)
et les résultats de chaque étape.

1. **Précontrôle RDS.** Le message de la tâche `155494409834` masquait le
   code d’erreur AWS. On ne pouvait donc pas conclure à un refus d’accès.
   L’agent a corrigé le [diagnostic](infra/scripts/preflight-d5.py) pour
   afficher le code sans exposer la réponse complète.
2. **Permissions du D4.** La politique du rôle GitHub que nous avons fournie
   à l’agent ne couvrait pas RDS, l’ALB ni ACM. L’agent a ajouté l’option
   `--plan-existing` au [script de préparation IAM](infra/scripts/bootstrap.py).
   Le script vérifie le compte et sauvegarde l’état existant. Les
   [quatre tests initiaux](infra/tests/test_bootstrap_update.py) ont réussi.
   Ils vérifient notamment que le script laisse le bucket S3 intact et refuse
   tout remplacement du rôle ou changement de sa relation de confiance.
3. **Préparation partielle.** Après notre approbation, la tâche `155511974634`
   a échoué lors de la création de l’ALB. L’agent a ajouté la permission
   `ec2:ValidateSecurityGroupQuotasForInterface` dans la région configurée.
   L’option `--replan-prepare` permet de repartir des ressources déjà créées
   et de soumettre un nouveau plan à notre approbation.
4. **Sauvegardes RDS.** Après deux refus d’AWS, nous avons revu notre choix
   initial de sept jours. L’exigence B8 demande des sauvegardes automatiques
   et un essai de restauration. Nous avons retenu un jour de rétention dans
   l’[ADR-0024](docs/adr/0024-RETENTION_RDS_D5.md). L’agent a adapté Terraform,
   la vérification du plan et le guide de restauration.
5. **Test de bascule.** Dans la tâche `155537316929`, un test du D4 héritait
   de la phase `cutover`. L’agent a fixé la phase de ce test à `prepare` et
   ajouté un [scénario distinct pour la bascule](infra/app/tests/infrastructure.tftest.hcl)
   en conservant les assertions du D4.
6. **Réouverture du site.** L’événement Cloudflare que nous avons transmis
   (Ray ID `a6c21df5b9e6dd26`) a permis d’attribuer le refus HTTP 403 de la
   tâche `155547952848` à Browser Integrity Check. L’agent a remplacé
   `Python-urllib/3.12` par `CafeDolbeau-Deployment/1.0` dans les deux
   contrôles HTTP sans modifier les règles Cloudflare. Les [tests du client](infra/tests/test_public_health.py)
   vérifient aussi que le diagnostic n’expose ni le corps de la réponse
   ni les témoins de connexion.

#### Résultats et limites

Le 18 décembre, l’agent n’a pas pu accéder à Docker ni démarrer le fournisseur
AWS de Terraform sur son poste. Les trois tests du verrou PostgreSQL ont été
ignorés lors de l’essai sur SQLite. Sur les 145 tests d’infrastructure,
143 ont réussi et les deux intégrations Docker ont été ignorées. Les 20 tests
de protection ont réussi.

Le [bilan local du 19 décembre](docs/deploiement.md#contrôles-locaux-du-19-décembre-2026)
inclut les essais sur PostgreSQL, les deux intégrations Docker et les tests
Terraform avec un fournisseur simulé. Au moment de notre revue, nous n’avions
pas de nouvelle preuve pour la validation IAM, la bascule complète, la
restauration RDS, la continuité du service en cas de panne ou le succès du
contrôle public après la correction HTTP.

### Revue humaine du diff des promotions

**Relecteurs — Anthony et Elliot, le 19 décembre 2026.**

Nous avons relu trois extraits du [diff initial](docs/revues/devoir5-promotions-initial.diff).
L’agent nous a présenté un résumé des tests associés à chaque extrait.
Il a rédigé les comptes rendus et notre réflexion personnelle à partir de nos réponses.

- **Choix de la promotion.** Dans [`promotions.py`, lignes 476 à 478 du diff](docs/revues/devoir5-promotions-initial.diff#L476-L478),
  c’est le `else None` qui fait la différence. Par exemple, si le gérant
  retient la promotion du mardi pour toute la période, la promotion limitée
  ne s’applique pas le mercredi. C’est le cas que couvre le
  [test du jour sans récurrence](docs/revues/devoir5-promotions-initial.diff#L974-L977).
- **Droits du gérant et du barista.** Dans [`promotions.py`, lignes 501 à 503](docs/revues/devoir5-promotions-initial.diff#L501-L503),
  le serveur vérifie que le compte est actif, que l’employé a la permission
  de gérant et qu’il a accès à la succursale.
  Les [deux cas de refus](docs/revues/devoir5-promotions-initial.diff#L1097-L1100)
  nous paraissent pertinents. Un gérant ne peut pas choisir la promotion
  d’un café où il n’est pas affecté. Un barista ne peut pas faire ce choix
  même dans son propre café.
- **Coût des promotions.** Dans [`rapports.py`, lignes 603 à 605](docs/revues/devoir5-promotions-initial.diff#L603-L605),
  le calcul reprend le seuil enregistré sur la transaction. Le
  [test du rapport et de l’export Excel](docs/revues/devoir5-promotions-initial.diff#L1066-L1076)
  donne un exemple facile à vérifier. Avec cinq bonus au seuil de dix, on
  s’attend à retrouver 0,5 café dans les deux formats, même si le
  seuil passe ensuite à vingt.

Les trois comportements nous conviennent et les scénarios de test sont
clairs. Nous n’avons demandé aucune correction sur ces extraits.

### Autres revues techniques

**Relecteurs — Anthony et Elliot, le 19 décembre 2026.**

Nous avons examiné les extraits de code et de documentation présentés par
l’agent. Les numéros de ligne ci-dessous correspondent à la version `d66a800`.

#### Protections et documentation

- **Hook Git (`f054d79` → `afa90a8`).** Le
  [vérificateur](scripts/verifier_fichiers_proteges.py#L27-L39) distingue les
  nouveaux fichiers des migrations et ADR déjà présents dans la référence.
  Il refuse aussi les fichiers d’environnement privés. Ce contrôle nous
  convient. Par contre, la présence du script dans le dépôt ne garantit pas
  qu’il s’exécute sur chaque poste.
- **Historique des ADR.** Le hook avait bloqué une modification des libellés
  des ADR-0022 et ADR-0023. L’agent avait proposé de retirer ces changements
  de l’index. Ils figurent pourtant dans le commit `bdb2a46`. Le commit
  `d66a800` a aussi modifié les libellés des ADR-0024 et ADR-0025. Les décisions
  restent les mêmes, mais notre règle interdit toute modification d’un ADR
  déjà versionné. Nous ignorons pourquoi ces changements ont été acceptés.
- **Vérification locale de l’agent.** Le 19 décembre, le fichier
  `.githooks/pre-commit` était absent et sa suppression déjà indexée.
  La commande `git config --local --get core.hooksPath` n’a renvoyé aucune
  valeur dans ce clone. Nous avons d’abord demandé de laisser l’index intact,
  puis [autorisé la restauration de ce seul fichier](#vérification-avant-la-remise).
- **Un ADR par demande (`d122e81` → `d66a800`).** Les renvois du
  [README](README.md#promotions-du-devoir-5) et de la [conception](docs/conception.md#programme-de-fidélité)
  nous conviennent. On retrouve la configuration dans l’ADR-0018, la fidélité
  dans l’ADR-0019 et le coût dans l’ADR-0020. Au moment de cette revue,
  aucun ADR ne correspondait au point 2.4. Les exclusions imposées par le
  cours sont maintenant regroupées dans l’[ADR-0033](docs/adr/0033-PERIMETRE_PROMOTIONS.md).
- **Rétrospective du D4 (`afa90a8` → `346ed76`).** Nous avons demandé à l’agent
  de reprendre le format des rétrospectives précédentes et d’expliquer ce
  que nous avions pu réutiliser de la V3. Nous avons retenu cette
  [leçon sur les promotions](docs/retrospection-V4.md#ce-quon-ferait-autrement).
  En séparant plus tôt l’attribution des étampes du suivi des bonus, nous
  aurions facilité l’intégration des promotions à la fidélité commune.

#### Déploiement et données

Le diff entre `346ed76` et `96291b6` présente la première version du
déploiement. Notre revue tient compte des corrections du 18 décembre.

- **Deux EC2 derrière l’ALB.** Si un des serveurs ne répond plus, on ne
  veut pas retirer le seul qui sert encore les clients. En mode `rolling`,
  le [script de déploiement](infra/scripts/deploy-d5.py#L102-L111) vérifie
  que l’autre serveur répond avant de retirer celui qu’on veut mettre à jour.
- **Transfert D4.** On pourrait retrouver le bon nombre de clients avec de
  mauvais soldes. C’est pour cette raison que la comparaison des
  [comptages et des soldes après restauration](infra/scripts/cutover-d5.sh#L49-L52)
  nous convient. Le script [compare aussi les soldes après les migrations](infra/scripts/deploy-d5.sh#L33-L39).
- **Installation neuve.** Dans le [parcours `fresh`](infra/scripts/deploy-d5.py#L95-L101),
  le contrôle de la base vide précède les migrations. Nous gardons les deux
  parcours séparés. Réussir une installation neuve ne démontre pas qu’on a
  transféré les données du D4 sans perte.

#### Configuration GitHub et lanceur

Nous avons retenu la solution intégrée dans `96291b6`. Le
[calcul du plan](.github/workflows/deploy.yml#L55-L59) et son
[application](.github/workflows/deploy.yml#L154-L159) utilisent tous deux
`production`. On évite ainsi de recopier les variables et les secrets.
Nous avons relu le [parcours de revue du plan](#du-premier-plan-à-la-confirmation)
qui remplace le contrôle de `production-apply`.

Le [lanceur](infra/scripts/deployer.py#L132-L144) affiche le plan et attend
notre accord avant de [lancer son application](infra/scripts/deployer.py#L232-L235).
Nous gardons la [confirmation par Entrée](infra/scripts/deployer.py#L29-L37)
ajoutée dans `4d8e372`. La personne qui confirme doit avoir lu le plan.
Le contrôle de [l’empreinte du plan et de sa configuration](infra/scripts/check-review-gate.py#L41-L54)
permet de détecter un changement après la revue. Il ne garantit pas
qu’une deuxième personne a lu le plan.

#### Permissions et reprise

**Diagnostic AWS et mise à jour IAM (`96291b6` → `e021d08`).** Le
[message d’erreur](infra/scripts/preflight-d5.py#L39-L50) distingue un
problème de permission d’une session expirée sans afficher la réponse complète.
Pour la création de l’ALB, la [permission EC2 ajoutée](infra/bootstrap/main.tf#L108-L115)
reste limitée à la région configurée. Le [contrôle du plan IAM](infra/scripts/bootstrap.py#L23-L34)
empêche de modifier la liste des entités autorisées à utiliser le rôle.
Ces limites nous conviennent.

**Reprise après un échec.** Nous voulons éviter d’appliquer deux fois
le même plan. La reprise dépend donc de l’étape qui a échoué.

| Situation examinée | Comportement retenu |
| --- | --- |
| La préparation a échoué après la création de certaines ressources (`e021d08`). | [`--replan-prepare`](infra/scripts/deployer.py#L147-L178) archive le suivi précédent et demande un nouveau plan à partir de l’état actuel. Il faut le relire avant de l’appliquer. |
| Le calcul du plan a échoué (`4d8e372`). | [`--retry-plan`](infra/scripts/deployer.py#L181-L199) vérifie que ni l’approbation ni l’application n’ont eu lieu. En cas de doute, la reprise est refusée. |

Dans `4d8e372`, le test D4 utilise [`prepare` par défaut](infra/app/tests/infrastructure.tftest.hcl#L24-L26).
Un [test distinct de la bascule](infra/app/tests/infrastructure.tftest.hcl#L112-L125)
vérifie que les deux instances sont de type `t3.micro` et que les accès
directs du D4 ont été retirés du plan. On garde ainsi les exigences du D4
sans les imposer à la bascule du devoir 5.

#### Sauvegardes et contrôle public

- **Rétention RDS (`bdb2a46` → `29afddb`).** Nous acceptons la
  [rétention d’un jour](infra/app/d5.tf#L177-L184) et le
  [refus d’une durée nulle ou inconnue](infra/scripts/check-plan.py#L15-L25).
  La fenêtre est courte. Il faut [tester la restauration](docs/deploiement.md#sauvegardes-et-restauration)
  dès que l’instant choisi est disponible, avant l’expiration de ce délai.
- **Contrôle HTTP (`4d8e372` → `d122e81`).** Le
  [contrôle préalable](infra/scripts/preflight-d5.py#L12-L31) identifie le
  client de déploiement. Un refus 403 bloque toujours la réouverture. Même
  une réponse 200 sans indication de version est refusée. Nous gardons ce
  contrôle et la [vérification finale de la version attendue](infra/scripts/verify-d5.py#L17-L27).

**Conclusion de la revue.** Nous n’avons demandé aucune correction du code
après la lecture de ces extraits. La version initiale et la version finale
de cette revue sont donc identiques (`d66a800`). Notre avis sur le code
ne vaut pas approbation d’un plan Terraform.

### Vérification avant la remise

**19 décembre 2026.** Nous avons demandé à Codex de comparer le dépôt aux
consignes du devoir et de vérifier localement ce qui pouvait l’être, sans
intervenir sur AWS. Deux questions sont ressorties des premiers contrôles.

- **Une consommation sur la carte compte-t-elle comme une utilisation de
  la promotion ?** Le code associait la promotion à la consommation, même
  quand le client n’achetait rien. Cette trace pouvait bloquer une modification
  de la promotion. Nous avons demandé de réserver la trace au seul achat direct
  et à la récompense qu’il déclenche, même si le client utilise aussi des
  crédits. Nous gardons le fonctionnement des anciennes promotions.
- **Comment vérifier le montage des certificats du D4 ?** Avec Compose
  2.40.3, le résultat JSON peut omettre l’option `create_host_path` quand
  elle vaut `false`. Nous avons demandé de vérifier la valeur explicite dans
  le fichier et de refuser toute valeur vraie dans la configuration produite.

Nous avons aussi autorisé le rétablissement du seul fichier
`.githooks/pre-commit` depuis `HEAD` dans l’index et le répertoire de
travail. Pour la documentation, nous avons confirmé l’adresse publique et
demandé de détailler séparément les décisions de l’ADR-0021 sur les migrations,
la configuration et l’ordre des mises à jour. Notre bilan du D4 a été
reconstitué après coup. Sa principale limite était de supposer qu’il n’y
aurait qu’un seul serveur.

Le plan de l’agent était de reproduire les deux problèmes, de corriger les
cas relevés, de comparer la documentation aux scripts et de relancer les
vérifications locales.

**Corrections et vérifications de l’agent.** Les deux tests de consommation
échouaient avant la correction. Le [service de caisse](src/CafeDolbeau/services.py)
ne crée désormais le compteur de bonus qu’en cas d’achat direct. Dans le
[test de consommation mixte](src/CafeDolbeau/test/test_promotions_etampes.py),
la carte couvre onze cafés sur douze. Le douzième rapporte trois étampes,
dont deux bonus. L’annulation rend les crédits et retire les bonus. Le
[test de démonstration](src/CafeDolbeau/test/test_donnees_v3.py) vérifie
que les deux offres du README peuvent être créées avec les comptes locaux.

L’agent a aussi corrigé le [test du montage TLS](infra/tests/test_pipeline.py)
et adapté le fichier d’exemple au démarrage HTTP local. Les cookies de
production restent sécurisés. La présence du hook Git et son fonctionnement
dans un dépôt temporaire ont été vérifiés. Dans ce clone, `core.hooksPath`
reste sans valeur. La [procédure d’activation](docs/hooks.md) est distincte.

**Revue du diff par Anthony et Elliot, le 19 décembre 2026.** Nous avons
relu les extraits de `services.py` et de `test_pipeline.py`. La distinction
entre les crédits utilisés et les cafés achetés directement nous convient.
Le contrôle du montage TLS vérifie bien le fichier livré et le résultat de
Compose. Nous n’avons demandé aucune autre correction sur ces deux extraits.

L’agent a aussi relevé une faute dans le message de la caisse que le test
exigeait mot pour mot. Nous lui avons demandé d’afficher « Félicitations !
Un café gratuit est accordé. » et de conserver une vérification exacte du
texte, sans changer le calcul des récompenses.

L’agent a corrigé [le message de la caisse](src/CafeDolbeau/views/views.py)
et [les assertions sur le HTML et la réponse JSON](src/CafeDolbeau/test/tests.py).
Après cette correction, les 374 tests Django sur PostgreSQL et les 11 tests
JavaScript ont réussi.

À notre demande, l’agent a harmonisé les en-têtes des ADR-0026 à 0033
avant leur premier commit. Les décisions et les ADR déjà versionnés sont
restés inchangés.

Nous lui avons aussi demandé de réunir dans une seule [rétrospective du D4](docs/retrospection-V4.md)
le bilan du déploiement et les leçons tirées des promotions de la V3.

Nous avons demandé à l’agent de fusionner les trois guides de déploiement.
Le [guide V5](docs/deploiement.md) rassemble les prérequis communs et
distingue l’installation neuve, le transfert du D4 et les mises à jour.

À notre demande, l’agent a intégré les résultats du rapport de validation
au [guide V5](docs/deploiement.md#vérification) et les corrections au
[présent journal](#incidents-observés-et-corrections). Aucun résultat AWS
supplémentaire n’a été fourni pendant cette vérification.

Nous avons demandé à l’agent de recentrer la [conception](docs/conception.md)
sur les promotions et d’alléger les [migrations historiques](docs/migration.md).
Il a repris les conseils Docker encore utiles dans le
[README](README.md#persistance-et-dépannage-de-postgresql), puis retiré
le guide Docker V3. Nous lui avons finalement demandé de rétablir les
rétrospectives [V1](docs/retrospection-V1.md) et [V2](docs/retrospection-V2.md)
et de regrouper leurs liens avec celui de la V4 dans le [README](README.md#documentation).
Nous avons gardé le nom `retrospection-V4.md` pour rester cohérents avec
les versions précédentes.

### Réflexion personnelle

**Quelle décision avons-nous refusé de laisser à l’agent, et pourquoi ?**

Dans la V3, on empêchait deux promotions de se chevaucher dans un même café.
Pour le Devoir 5, on devait permettre au gérant de choisir laquelle garder
quand une promotion limitée tombait en même temps qu’une récurrente.
L’agent avait d’abord proposé d’additionner les bonus. Nous avons refusé
parce qu’on voulait que le choix du gérant soit respecté à la caisse.
Si le gérant choisit de donner trois étampes le mardi, le client doit en
recevoir trois, même si une autre promotion est prévue dans le réseau.
Le gérant doit pouvoir prendre cette décision pour son café sans changer
ce que les autres succursales offrent à leurs clients.

**Quelle décision lui avons-nous laissée, et le regrettons-nous ?**

Nous avons laissé l’agent écrire les tests automatisés en même temps que le
code. On ne le regrette pas. Par exemple, le [test de fusion](docs/revues/devoir5-promotions-initial.diff#L1055-L1064)
vérifie qu’après l’annulation, le premier client retrouve ses deux bonus et
le second, ses trois bonus. En vérifiant seulement que le total était de
cinq, on aurait pu inverser les deux soldes sans s’en rendre compte.

Par contre, on aurait dû vérifier les scénarios plus tôt. Un test qui
vérifie le nombre d’étampes accordées le mardi peut réussir même si la caisse
en accorde trop le mercredi. L’agent a justement dû corriger ce cas pendant
ses vérifications. Si c’était à refaire, on écrirait d’abord ce qu’on s’attend
à voir à la caisse chacun de ces deux jours, puis on laisserait l’agent
automatiser les deux scénarios.
