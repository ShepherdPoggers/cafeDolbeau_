# Validation du 18 décembre 2026 — [résultats actualisés le 19 décembre](deploiement.md#vérification)

## Complément — client HTTP du déploiement et refus BIC

Le [plan 50414203321](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50414203321)
réussit les dix tests Terraform puis échoue sur HTTP 403 lors du contrôle public
en `rolling`. L'événement Cloudflare transmis par l'équipe identifie Browser
Integrity Check et `Python-urllib/3.12` (Ray `a6c21df5b9e6dd26`, 18:58:41 EST).
La correction identifie explicitement le client dans les deux vérifications
HTTP et fournit un diagnostic masqué sans accepter un refus comme un succès.

- `python3 -m unittest discover -s infra/tests -v` : **145 tests**, 143 réussis,
  2 intégrations Docker ignorées. Les cinq nouveaux tests vérifient l'identité
  du client, le refus des statuts non 200 et des réponses sans version, le Ray
  ID et le défi diagnostiqués sans fuite de corps/cookie, les erreurs réseau
  masquées et les autres erreurs HTTP sans attribution abusive à Cloudflare.
  Le test de vérification finale contrôle aussi le même User-Agent.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**; vérificateur des fichiers protégés et contrôles des
  diffs réussis après mise à jour documentaire. Aucun contrôle Terraform ou applicatif
  relancé : seules les vérifications HTTP du déploiement ont changé.

Les échanges HTTP des tests sont simulés. Aucun résultat de contrôle public
réussi après correction n'est encore attesté. Aucun changement de règle
Cloudflare effectué, aucune application ou réouverture déclenchée par l'agent.
Revue humaine, publication et reprise par `--retry-plan --ref main` nécessaires.

## Complément — phase des tests Terraform et reprise d'un plan échoué

Le journal du job `155537316929`, [plan 50411058554](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50411058554),
confirme l'échec de `ubuntu_small_encrypted_disk` sous l'environnement
`TF_VAR_deployment_phase=cutover`. Les assertions D4 attendaient t3.small
et accédaient aux règles HTTP/HTTPS absentes en D5. Les assertions sont
conservées; les variables de tests fixent désormais `prepare` et un scénario
`cutover` vérifie explicitement les micro-instances et les accès filtrés.
Ce run de plan n'a exécuté aucune application ni transfert de données.

- `python3 -m unittest discover -s infra/tests -v` : **140 tests**, 138 réussis,
  2 intégrations Docker ignorées. Les six nouveaux tests de reprise couvrent
  le nouveau SHA et l'étape conservée, l'archive du suivi, le refus d'une
  application/approbation ou d'un dispatch incertain, les runs actifs ou
  étrangers, les jobs incomplets ou exécutés, le refus humain et le branchement
  CLI de `--retry-plan --ref main`.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**. Vérificateur des fichiers protégés, aide CLI et
  contrôles des diffs réussis; aucun ADR existant modifié.
- `terraform -chdir=infra/app fmt -check` : réussi.
- `TF_VAR_deployment_phase=cutover terraform -chdir=infra/app test -no-color` :
  échec de démarrage du fournisseur AWS, dans et hors bac à sable. Aucun
  résultat Terraform vert n'est déclaré pour cette correction; les dix
  scénarios simulés doivent être exécutés sur le runner au prochain plan.

Aucun changement applicatif ou de workflow : suite Docker non relancée.
La reprise est testée avec des réponses GitHub simulées. La revue humaine,
la publication et le nouveau plan restent à effectuer; aucune progression
réelle, application AWS ou exécution GitHub modifiée par l'agent.

## Complément — confirmations par Entrée

Selon la demande humaine et l'ADR-0025, le lanceur accepte désormais Entrée
à ses confirmations, conserve les mots historiques sans distinction de casse
et permet l'annulation explicite par `non` ou `n`.

- `python3 -m unittest discover -s infra/tests -v` : **134 tests**, 132 réussis,
  2 intégrations Docker ignorées. Cinq nouveaux tests couvrent Entrée pour
  chaque étape, casse et espaces, refus explicite, nouvelle demande après
  réponse inconnue et absence d'accord sur EOF ou Ctrl+C. Les tests existants
  de reprise, refus de revue et provenance du paquet restent réussis.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**; vérificateur des fichiers protégés réussi.
- `git diff --check` et `git diff --cached --check` : réussis.
  Pas de changement Terraform, workflow ou applicatif : leurs suites ne sont
  pas relancées pour cette modification du lanceur et de sa documentation.

Aucun déploiement AWS déclenché. Revue humaine du diff et essai interactif
réel restent à effectuer. Un refus de revue se reprend avec la commande sans
options, sans recalcul ni approbation automatique d'un autre plan.

## Complément — rétention minimale selon la décision humaine

L'équipe abandonne les sept jours non imposés par B8 après le nouveau refus
RDS dans l'application `50405860549`. L'ADR-0024 consigne cette décision et
retient un jour de sauvegardes automatisées. Les mentions antérieures de
sept jours dans ce rapport décrivent les validations historiques.

- `python3 -m unittest discover -s infra/tests -v` : **129 tests**, 127 réussis,
  2 intégrations Docker ignorées. Le contrôle du plan accepte un jour et les
  durées supérieures, refuse zéro, négatif, absent ou inconnu; les autres
  protections RDS et EC2 restent vérifiées.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**. Vérificateur des fichiers protégés réussi; aucun ADR
  existant modifié. `terraform -chdir=infra/app fmt -check` réussi.
- `terraform -chdir=infra/app validate -no-color` et
  `terraform -chdir=infra/app test -no-color` : bloqués par l'échec de démarrage
  du fournisseur AWS, dans et hors bac à sable. Aucun test Terraform déclaré
  réussi pour cette correction; à exécuter sur le runner lors du nouveau plan.
- Contrôles `git diff --check` et `git diff --cached --check` réussis.
  Pas de suite Docker applicative relancée : aucun changement applicatif.

Aucune mutation AWS, création RDS ni restauration effectuée par l'agent.
La documentation AWS confirme qu'une rétention positive active les sauvegardes,
mais pas la limite exacte du plan gratuit du compte. Son acceptation réelle,
le nouveau plan depuis l'état partiel, la restauration B8 et la revue humaine
restent à réaliser après publication des corrections.

## Complément — échec partiel de préparation et recalcul

Journal réel : [application 50403555572](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50403555572),
job `155511974634`. Des ressources ont été créées avant les erreurs : seconde
EC2, certificat ACM et ressources réseau. ALB refuse une action EC2 dépendante;
RDS refuse sept jours de rétention avec le plan gratuit du compte. Cela ne
prouve ni une bascule, ni un RDS créé, ni un ALB fonctionnel. Aucun appel de
déploiement n'a été lancé par l'agent.

- `python3 -m unittest discover -s infra/tests -v` : **127 tests**, 125 réussis,
  2 intégrations Docker ignorées. Les nouveaux cas vérifient l'action EC2 et
  sa restriction de région, l'archivage du suivi, l'obligation d'un nouveau
  plan et d'une nouvelle approbation, le changement explicite de SHA, le refus
  d'une bascule, d'un dispatch incertain, d'un run actif ou étranger, ainsi
  que la conservation du suivi quand l'opérateur refuse le recalcul.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**. `terraform -chdir=infra/bootstrap fmt -check` réussi.
- `terraform -chdir=infra/bootstrap validate -no-color` : échec de démarrage
  du fournisseur AWS, dans et hors bac à sable; aucune validation réussie
  n'est déclarée pour cette correction Terraform.
- IAM Access Analyzer tenté sur la politique candidate extraite du précédent
  plan bootstrap avec l'action ajoutée : échec de connexion à AWS Sign-In,
  dans et hors bac à sable. **Policy was NOT validated — manual review required
  before attachment**. Refaire un plan bootstrap et sa validation sur le
  poste authentifié, puis revoir le plan avant toute application distincte.
- `python3 scripts/verifier_fichiers_proteges.py` : refus des modifications
  déjà indexées de `docs/adr/0022-INSTALLATION_D5_NEUVE.md` et
  `docs/adr/0023-ENVIRONNEMENT_PRODUCTION.md`, présentes avant l'intervention.
  Aucun de ces ADR n'a été modifié par l'agent; résoudre ce point sans
  contourner la protection avant publication. Contrôles des diffs réussis.

La rétention de sept jours et les protections du plan restent inchangées,
en attente d'une décision humaine sur la restriction du compte. La revue
humaine du diff, la validation IAM réelle et les essais AWS de reprise restent
à effectuer; les tests du lanceur utilisent des réponses GitHub simulées.

## Complément — plan de mise à jour du bootstrap existant

Le retour humain montre une politique installée sans actions RDS/ALB/ACM.
`bootstrap.py --plan-existing` prépare maintenant un plan sans appliquer les
droits ni modifier la configuration du bucket existant. La validation réelle
Access Analyzer sera exécutée par cette commande sur le poste authentifié de
l'équipe; aucun résultat AWS de validation n'est encore déclaré ici.

- Suite `infra/tests` : **121 tests, 119 réussis et 2 ignorés**.
- Nouveaux tests ciblés : **4 réussis**, couvrant l'absence de création ou
  modification de bucket/application Terraform, l'état et le compte exigés,
  les ressources autorisées et l'interdiction de modifier la confiance OIDC.
- Tests de protection : **20 réussis**; vérificateur des fichiers protégés,
  aide CLI et contrôles du diff réussis.
- Aucun fichier Terraform ou applicatif modifié dans ce complément : pas de
  relance de leurs suites. Aucun plan réel calculé ni permission attachée par
  l'agent. Revue humaine du code, validation IAM réelle et revue du plan restent
  à effectuer avant application distincte du fichier sauvegardé.

## Complément — échec du précontrôle RDS et preuves CI observées

Journal de l'exécution [50398458736](https://github.com/ShepherdPoggers/cafeDolbeau_/actions/runs/50398458736),
job `155494409834`, lu via le connecteur GitHub : runner `PcDeVraiGamer2`
actif, **371 tests Django réussis**, **11 tests JavaScript réussis**, contrôle
Nginx D5 réussi, `terraform validate` réussi et **9 tests Terraform réussis**.
Ces résultats proviennent du runner de l'équipe, pas d'une réexécution locale
par l'agent. Le précontrôle a ensuite échoué sur l'appel AWS
`rds describe-db-engine-versions`; aucun plan ni application n'a été effectué.
Le code AWS était masqué, donc AccessDenied n'est pas encore attesté.

Après ajout du diagnostic masquant les détails mais conservant le code AWS :
**117 tests d'infrastructure, 115 réussis et 2 ignorés**; **20 tests de
protection réussis**; vérificateur des fichiers protégés et contrôles du diff
réussis. Les tests couvrent les codes de permissions, session et throttling,
avec un marqueur privé qui doit rester absent. Aucun changement IAM effectué,
aucune nouvelle exécution distante déclenchée par l'agent. Revue humaine du
diff et vérification des permissions réelles restent à réaliser.

## Complément — `production` unique et revue du plan dans le terminal

Selon la nouvelle décision humaine (ADR-0023), le contrôle d'un second
environnement est remplacé par une revue locale suivie d'une exécution
d'application distincte. Les entrées suivantes décrivant cet ancien contrôle
sont conservées comme historique.

- `python3 -m unittest discover -s infra/tests -v` : **113 tests**, 111 réussis,
  2 intégrations Docker ignorées. Les cas couvrent le refus de confirmation,
  la reprise sans redéclenchement, l'affichage avant confirmation, l'absence
  d'appel à un second environnement, les empreintes du binaire et du texte,
  les changements de configuration/SHA/options et les exécutions étrangères,
  échouées ou relancées. Un premier essai a révélé un défaut du test de lecture
  YAML textuelle (confusion entre l'entrée et le job `apply`); son découpage a
  été corrigé avant la suite réussie.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**; vérificateur des fichiers protégés réussi.
- Syntaxe Python et YAML, `bash -n` des blocs du workflow, aides CLI,
  `git diff --check` et `git diff --cached --check` : réussis.
- Aucun fichier Terraform ou applicatif modifié pour ce complément : pas de
  relance de Terraform ni de la suite Docker applicative. Aucun workflow réel,
  déploiement AWS, configuration GitHub ou secret modifié par l'agent.

Les tests d'approbation simulent GitHub et les artefacts. Le parcours distant
doit être essayé après revue humaine et push sur `main`; cette validation
locale n'atteste pas encore son exécution réelle.

## Complément — diagnostic `production-apply`

La suite d'infrastructure compte **106 tests : 104 réussis, 2 ignorés** après
ajout des cas API 401/403/404, connexion et erreur inconnue. Les réponses
arbitraires ne sont pas reproduites dans les messages; un marqueur privé est
vérifié absent. Les **20 tests de protection**, le vérificateur de fichiers
protégés et les deux contrôles `git diff --check` passent.

La lecture réelle de l'environnement GitHub a été tentée dans le bac à sable,
puis hors du bac à sable : connexion à `api.github.com` impossible dans les
deux cas. Aucun diagnostic HTTP réel du compte n'a été obtenu; l'environnement
absent reste une possibilité, pas un fait confirmé. Aucun déploiement déclenché.
La suite applicative n'a pas été relancée pour ce diagnostic du lanceur.

## Complément — installation neuve `fresh`

- `python3 -m unittest discover -s infra/tests -v` : **105 tests**, 103 réussis,
  2 intégrations Docker ignorées. Après suppression d'une dépendance de test
  inutile à PyYAML, la suite ciblée `test_d5_fresh.py` a été relancée :
  **13 tests réussis**. Les tests simulent AWS/GitHub et un client Docker;
  ils ne constituent pas une création réelle d'infrastructure ou de base.
- Nouveaux contrôles : état vide et modules imbriqués, refus d'un D4/D5
  existant, protections EC2/EBS/RDS dans les nouvelles phases, absence d'import,
  base vide/non vide/injoignable, migrations avant activation, maintenance et
  ouverture explicitement confirmée, raccordement des phases dans le workflow.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**; `python3 scripts/verifier_fichiers_proteges.py` réussi.
- `terraform fmt -check -recursive infra`, syntaxe Python/YAML, `bash -n`
  des scripts et blocs du workflow, aide CLI, contrôles du diff : réussis.
- Les nouveaux liens D5 sont vérifiés. Un contrôle global des liens a aussi
  détecté une référence antérieure cassée dans `docs/conception.md` vers
  `adr/0019-PROMOTIONS_CONFIGURABLES.md`, hors du changement d'installation.
- `terraform -chdir=infra/app validate` et `terraform -chdir=infra/app test` :
  échec de démarrage du fournisseur AWS local (handshake du plugin), également
  après nouvelle tentative hors du bac à sable. Le nouvel essai Terraform
  `fresh_preparation_is_micro_and_filtered` est ajouté mais n'est **pas déclaré
  réussi**. Refaire `validate` et `test` sur le poste de l'équipe avant déploiement.

Aucun fichier applicatif modifié dans ce complément, donc pas de relance de
la suite applicative Docker. Aucun déploiement AWS réel effectué; revue humaine
du diff, exécution du parcours et preuves de fonctionnement restent à réaliser.

## Complément — lanceur unique et reprise

- `python3 -m unittest discover -s infra/tests -v` : **91 tests**, 89 réussis,
  2 intégrations Docker ignorées. Les nouveaux tests simulent GitHub : ordre
  des phases, SHA constant, transmission des entrées, refus sans relecteur,
  reprise du même ID après interruption/échec et refus de nouvelle demande
  lorsque le résultat du dispatch est inconnu. Ils vérifient aussi le dépôt
  courant, la résolution d'une référence distante et les noms des secrets.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**. `python3 scripts/verifier_fichiers_proteges.py` : réussi
  (une première invocation avec le préfixe de chemin erroné `infra/` a échoué,
  puis la commande correcte a été exécutée).
- Aides CLI de `deployer.py` et `suivre-deploiement.py` : exécutées avec succès.
  `git diff --check` et `git diff --cached --check` : réussis.
- Le suivi historique ne lit plus de fichier privé pour sélectionner le dépôt;
  ses tests ont été adaptés à ce changement explicite demandé par les consignes.
  Le lanceur n'a été exécuté qu'en aide CLI ou avec des services simulés : aucune
  variable GitHub ni ressource AWS réelle modifiée. Pas de changement applicatif
  dans ce complément; la suite Docker applicative n'a pas été relancée.

La revue humaine du nouveau diff et un essai réel du parcours restent à faire.

## Complément — réutilisation de la configuration GitHub existante

Après le retour de l'équipe, le workflow a été corrigé pour charger les
variables dans les étapes des jobs `production`, sans copie vers le dépôt ni
vers `production-apply`. Le job intermédiaire de revue ne requiert aucun
secret et le job d'application reste dépendant de son succès.

- `python3 -m unittest discover -s infra/tests -v` : **81 tests**, 79 réussis,
  2 intégrations Docker ignorées. Les quatre nouveaux tests couvrent les valeurs
  existantes, les valeurs optionnelles par défaut, l'export multiligne et la
  dépendance du job d'application à la revue sans duplication des secrets.
- `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` :
  **20 tests réussis**; `python3 scripts/verifier_fichiers_proteges.py` réussi.
- `terraform fmt -check -recursive infra`, syntaxe Python et YAML, `bash -n`
  des blocs du workflow, `git diff --check` et `git diff --cached --check` :
  réussis. Aucun workflow réel ni déploiement AWS n'a été lancé.

L'équipe a également transmis un bilan Docker avec Django `OK` et 11 tests
JavaScript réussis, puis indiqué que les commandes Terraform proposées avaient
fonctionné sur son poste. Ces résultats transmis ne sont pas une réexécution
par l'agent et ne remplacent pas la revue humaine du nouveau diff.

Les sections suivantes conservent les résultats de l'implémentation initiale.

Ce compte rendu décrit les commandes réellement exécutées dans la session.
Il ne constitue ni une revue humaine ni une preuve de déploiement AWS.

## Résultats locaux

| Commande | Résultat observé |
| --- | --- |
| `python3 -m unittest discover -s infra/tests -v` | 77 tests découverts : 75 réussis, 2 ignorés (intégrations Nginx D4 et D5 sur Docker, activées explicitement dans leurs parcours respectifs) |
| `python3 -m unittest discover -s scripts/tests -p test_protections.py -v` | 20 tests réussis |
| `python3 scripts/verifier_fichiers_proteges.py` | Réussi : anciens ADR et migrations préservés |
| `terraform fmt -check -recursive infra` | Réussi |
| `node --test src/CafeDolbeau/tests_js/*.test.cjs` | 2 fichiers de tests réussis, aucun échec |
| `bash -n infra/app/user-data.sh infra/scripts/deploy-d5.sh infra/scripts/cutover-d5.sh` | Réussi |
| `sh -n infra/proxy-d5-entrypoint.sh` | Réussi |
| `git diff --check` et `git diff --cached --check` | Réussis; aucun fichier indexé |

Les nouveaux tests d'infrastructure couvrent notamment le séquencement des
cibles, l'arrêt après échec de migration ou de santé, le refus de toucher à
l'EC2 source en préparation, les protections RDS, les secrets contenant des
caractères spéciaux, la maintenance, la reprise de bascule, la revue du plan et
les réponses HTTPS de mauvaise version ou mises en cache. La bascule est aussi
exercée avec un faux Docker : cible non vide, restauration échouée, soldes
différents et transfert réussi conservant sa sauvegarde.

La première exécution de la suite historique a échoué dans cinq tests de suivi
qui tentaient de lire la configuration privée du clone. Les permissions ont
refusé l'accès; aucun contenu n'a été obtenu. Le défaut d'isolation des tests a
été corrigé avec une racine temporaire; leurs assertions existantes ont été
conservées. La suite complète a ensuite réussi comme indiqué ci-dessus.

Une vérification Python par `ast.parse` des sources modifiées/ajoutées, une
lecture syntaxique du workflow YAML, `bash -n` sur tous ses blocs `run`, et la
résolution des liens locaux des nouveaux documents D5 ont également réussi.
Ces contrôles statiques ne remplacent pas l'exécution GitHub Actions.

## Django ciblé sans base de production

Commande réellement exécutée avec l'interpréteur du venv existant :

```bash
DJANGO_LOAD_DOTENV=false SECRET_KEY=cle-fictive-pour-validation-locale CAFE_DB_ENGINE=sqlite CAFE_DB_PATH=:memory: .venv/bin/python src/manage.py test CafeDolbeau.test.test_d5_deployment CafeDolbeau.test.test_production --noinput -v 1
```

Résultat : **12 tests, 9 réussis et 3 ignorés** car ils exigent PostgreSQL.
La session authentifiée partagée entre deux clients, la configuration TLS RDS,
la désactivation de la lecture dotenv, les contrôles de santé et la configuration
des secrets passent. Les trois tests de verrou réseau PostgreSQL sont écrits
mais n'ont pas été exécutés ici. SQLite en mémoire n'est qu'une vérification
complémentaire, pas un remplacement de la suite prescrite sur PostgreSQL.

## Vérifications bloquées le 18 décembre et preuves restantes à cette date

La commande prescrite a été tentée, puis retentée avec demande d'escalade :

```bash
docker compose --env-file .env.example -f docker/compose.yaml --profile test run --build --rm tests
```

Les deux tentatives ont échoué : accès refusé au socket Docker. Aucun test
Django/PostgreSQL de cette commande n'a démarré. Les tests réels de verrou
PostgreSQL et Nginx D5 restent obligatoires sur un environnement disposant de
Docker; le pipeline contient les commandes correspondantes.

Commandes Terraform tentées :

```bash
terraform -chdir=infra/app init -backend=false -input=false -lockfile=readonly
terraform -chdir=infra/app validate -no-color
terraform -chdir=infra/app test -no-color
terraform -chdir=infra/bootstrap validate -no-color
```

L'initialisation a échoué sur l'accès réseau au registre, y compris après
demande d'escalade. Le fournisseur AWS déjà présent localement ne démarre pas
(`Unrecognized remote plugin message`); les validations de schéma app/bootstrap
et les tests Terraform sont donc **non validés**. La tentative escaladée de
validation app a rencontré le même problème. Le contrôle de format a réussi.

**Policy was NOT validated — manual review required before attachment.**
Access Analyzer, les précontrôles du compte, l'application Terraform et les
commandes SSM n'ont pas été exécutés contre AWS. Aucun secret ou fichier privé
n'a été publié, aucun ancien ADR ni aucune migration versionnée n'a été modifié.

La tentative de compléter `.env.example` a été refusée par son accès en lecture
seule dans le profil de cette session. Les variables D5 et leurs exemples
fictifs sont documentés dans le guide de déploiement D5.

Restent à réaliser après revue humaine du diff : validations Terraform et IAM,
suite Docker/PostgreSQL, déploiement effectif, comparaison réelle des données,
configuration DNS/ACM, restauration RDS et preuve vidéo de continuité après
arrêt d'une EC2. Suivre [le guide D5](deploiement-D5.md) et consigner les
résultats réels dans le journal, sans compléter fictivement ces preuves.
