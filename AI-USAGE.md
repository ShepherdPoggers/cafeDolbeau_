# AI-USAGE

Le modèle utilisé dans ce projet est `GPT6-ASTRA`

Pour ce projet la majorité du code écrit à été généré. Cependant, il n'a pas été généré en une seule fois, nous avons guidé l'IA générative pas à pas pour s'assurer que tout fonctionne comme on le souhaitais.
Les test automatisés ont tous étés écrit par le modèle en même temps pour valider sa sortie, nous n'avons aucune participation dans cette partie.

Le README.MD à premièrement été écrit à la main puis retravailler par le llm. 

## Devoir 5

### D5 §4 — contrôle public bloqué par Browser Integrity Check — 18 décembre 2026

- **Preuves :** le journal du plan `50414203321`, job `155547952848`, montre
  dix tests Terraform réussis, puis HTTP 403 du contrôle public en `rolling`
  avec ouverture demandée. L'équipe transmet l'événement Cloudflare
  18:58:41 EST, Ray `a6c21df5b9e6dd26` : service Browser Integrity Check,
  client `Python-urllib/3.12`, méthode GET, chemin `/healthz`. La cause est
  ainsi confirmée par l'événement, sans l'inférer du seul statut HTTP.
- **Correction :** les contrôles préalables et finaux envoient le client
  descriptif `CafeDolbeau-Deployment/1.0` et acceptent JSON, suivant la
  recommandation officielle Cloudflare. Diagnostic HTTP masquant corps,
  cookies et détails réseau; statut, Ray ID filtré et défi éventuel conservés.
  Réponse 200 et contrôle public toujours obligatoires avant ouverture.
- **Validation :** 145 tests d'infrastructure, 143 réussis et 2 ignorés;
  20 tests de protection réussis. Aucun changement Terraform ou applicatif.
  Aucune règle Cloudflare modifiée par l'agent; aucun pipeline relancé, commit
  ou push effectué. Acceptation du nouveau client et revue humaine à effectuer.

### D5 §4 — test D4 hérité pendant le plan de bascule — 18 décembre 2026

- **Preuves observées :** HTTPS est créé dans `50410911029`; le plan de
  bascule `50411058554` échoue dans `terraform test`, avant tout transfert
  ou application. Journal GitHub du job `155537316929` : test D4 attendant
  t3.small et ports 80/443, mais héritant de la phase `cutover`. Les erreurs
  d'index viennent des règles D4 absentes dans cette phase, conformément au D5.
- **Correction :** phase `prepare` explicitement définie dans les variables
  des tests, sans retirer les assertions D4. Scénario `cutover` explicite
  ajouté à côté des scénarios D5 déjà présents. Aucun comportement déployé
  ni contrôle du plan n'est changé pour faire passer les tests.
- **Reprise :** `--retry-plan --ref main` vérifie le run et ses jobs, refuse
  toute application exécutée ou incertaine, archive le suivi et reprend la
  même étape avec un nouveau SHA publié et un nouveau plan à revoir. Aucune
  progression réelle modifiée par l'agent, aucune relance AWS/GitHub effectuée.
- **Décision humaine conservée :** après discussion, l'équipe confirme le
  plan initial avec proxy Cloudflare devant ALB; aucune modification visant
  à conserver le tunnel n'a été effectuée. Les confirmations par Entrée
  restent celles de l'ADR-0025. Revue humaine du diff à effectuer; résultats
  réellement exécutés consignés dans le rapport de validation.

### D5 §4 — confirmations par Entrée — 18 décembre 2026

- **Décision humaine :** l'équipe demande de confirmer les vérifications du
  lanceur par Entrée, sans devoir écrire `APPLIQUER`. L'ADR-0025 consigne
  cette décision avant modification et complète l'ADR-0023 sans le réécrire.
- **Implémentation :** Entrée accepte les confirmations; le mot historique
  sans distinction de casse et `oui`/`o` sont acceptés. `non`/`n` arrête en
  conservant la progression. Une réponse inconnue redemande la confirmation;
  EOF et Ctrl+C n'approuvent rien. Le plan reste affiché et lié à l'application
  par son ID et ses empreintes; aucun contrôle du plan n'est retiré.
- **Reprise :** après refus de revue, la commande sans options reprend sur
  le plan conservé. `--replan-prepare` reste réservé à une application échouée.
  Documentation et tests de confirmation adaptés; résultats dans le rapport
  de validation. Aucun déploiement, commit ou push effectué par l'agent.
  Revue humaine du diff et essai interactif réel restent à effectuer.

### D5 §4 — abandon de l'exigence de sept jours — 18 décembre 2026

- **Décision humaine :** après explication que les sept jours viennent du
  plan initial et non de B8, l'équipe demande de retirer cette contrainte.
  L'[ADR-0024](docs/adr/0024-RETENTION_RDS_D5.md) consigne cette décision avant
  modification du code et remplace cette partie de l'ADR-0021, sans réécrire
  les anciens ADR. Les sauvegardes automatisées et la restauration restent
  exigées par le devoir.
- **Implémentation :** un jour de rétention dans Terraform; seuil positif
  obligatoire dans le contrôle du plan. Les tests acceptent un jour ou plus,
  refusent zéro, valeur négative, absente ou inconnue, et conservent les refus
  des autres protections RDS. Guide de restauration adapté à un jour.
- **Limite :** AWS documente un jour comme valeur par défaut API et zéro
  comme désactivation des sauvegardes; la limite exacte du plan gratuit du
  compte n'est pas attestée. L'acceptation de cette création reste à vérifier
  dans AWS. Aucun déploiement, commit ou push lancé par l'agent; nouveau plan
  et revue humaine du diff requis. Résultats réels dans le rapport de validation.

### D5 §4 — commit refusé pour deux ADR existants — 18 décembre 2026

- **Signalement :** le hook Git refuse les modifications des ADR-0022 et
  ADR-0023. Leur diff remplace uniquement le libellé `D5 §4` par `§5.4`.
- **Correction :** retirer ces deux modifications de l'index sans changer
  leurs fichiers locaux, puis indexer explicitement les autres corrections.
  Les ADR historiques ne sont pas réécrits dans le commit; aucun hook n'est
  désactivé. Ne pas utiliser `git add .` tant que ces modifications locales
  restent présentes. Aucun commit ni push effectué par l'agent.

### D5 §4 — préparation partielle, permission ALB et reprise — 18 décembre 2026

- **Preuve :** l'équipe a approuvé le plan puis lancé l'application
  `50403555572`. Le journal du job `155511974634`, consulté via GitHub,
  montre des créations réussies (dont EC2 #2 et ACM), puis un refus ALB pour
  `ec2:ValidateSecurityGroupQuotasForInterface` et un refus RDS
  `FreeTierRestrictionError` sur la rétention de sept jours.
- **Correction :** ajout de la seule action EC2 manquante dans la politique
  limitée à la région. Option `--replan-prepare` pour vérifier l'échec distant,
  archiver le suivi et demander un nouveau plan après échec partiel, avec
  nouvelle revue et confirmation; refus pendant une bascule ou un run actif.
  Aucun état Terraform, ressource ou historique supprimé.
- **Décision en attente :** conserver les sept jours et changer le plan du
  compte AWS, ou décider explicitement d'une autre rétention après vérification
  des restrictions. La question a été présentée à l'équipe; aucune réponse ni
  modification de cette décision n'est inventée. Protection RDS inchangée.
- **Validation réelle :** 127 tests d'infrastructure (125 réussis, 2 ignorés),
  20 tests de protection réussis, format Terraform conforme. Access Analyzer
  tenté sur la politique candidate sans attachement : connexion au service
  AWS Sign-In impossible, même hors bac à sable; politique non validée.
  `terraform validate` échoue au démarrage du fournisseur, également hors
  bac à sable. Le vérificateur des fichiers protégés refuse deux modifications
  d'ADR déjà indexées avant cette intervention; l'agent ne les a pas touchées.
  Revue humaine, validation IAM et nouveau plan restent à effectuer.

### D5 §4 — préparation de la mise à jour IAM D4 — 18 décembre 2026

- **Preuve transmise par l'équipe :** la liste des actions de la politique
  `terraform-and-deployment` installée dans AWS n'inclut ni RDS, ALB, ACM ni
  Access Analyzer; c'est la politique D4, alors que le code bootstrap D5 est
  présent dans Git. Aucune politique gérée attachée n'a été inspectée.
- **Correction et procédure :** mode `bootstrap.py --plan-existing` qui exige
  le bucket/état D4 et le bon compte, sauvegarde cet état dans un dossier privé,
  refuse création/suppression/remplacement et changement de confiance OIDC,
  produit le plan sauvegardé puis lance la validation IAM avant sa revue.
  L'application reste une commande distincte sur le plan exact après revue.
- **Validation :** quatre tests ciblés (garde-fous, compte/état, absence de
  mutation de bucket et d'application) réussis. Résultats complets et limites
  dans `docs/validation-D5.md`. Aucun accès IAM modifié par l'agent et aucun
  résultat Access Analyzer réel inventé; revue humaine à effectuer.

### D5 §4 — diagnostic du premier plan distant — 18 décembre 2026

- **Signalement :** le plan GitHub `50398458736` échoue après les tests.
  Lecture du journal par le connecteur GitHub après échec réseau de la CLI.
- **Constats :** runner actif, 371 tests Django et 11 JavaScript réussis,
  contrôle proxy D5 réussi, Terraform valide et 9 tests Terraform réussis.
  Le précontrôle échoue sur `rds describe-db-engine-versions`; son message
  masquait le code AWS. Une permission RDS manquante est une hypothèse,
  pas encore un refus AccessDenied confirmé.
- **Correction :** le précontrôle restitue seulement le code AWS et des
  indications ciblées pour permissions ou session expirée, sans imprimer
  l'erreur arbitraire complète. Aucun droit IAM ni ressource AWS modifié.
- **Reprise :** l'état local contient bien l'ID de cette exécution en échec;
  aucune suppression de progression ni nouvelle demande effectuée par l'agent.
  Revue humaine du diff à faire, puis diagnostic des permissions réellement
  attachées au rôle avant de redemander un plan.

### D5 §4 — environnement `production` unique — 18 décembre 2026

- **Décision humaine :** l'équipe choisit explicitement l'environnement
  `production` existant, après proposition d'une revue dans le terminal.
  [ADR-0023](docs/adr/0023-ENVIRONNEMENT_PRODUCTION.md) rédigé avant le changement.
- **Implémentation :** deux exécutions par étape (plan puis application),
  affichage du plan et confirmation `APPLIQUER`, paquet lié au SHA, options,
  configuration et ID d'exécution par empreintes. Le contrôle de provenance
  et les protections Terraform/IAM restent requis avant application. L'ancien
  contrôle d'environnement de revue est remplacé conformément à la décision.
- **Portée :** aucune configuration GitHub/AWS modifiée par l'agent; aucun
  déploiement déclenché. La confirmation locale ne garantit pas un second
  relecteur distinct; revue humaine du diff et du plan à consigner par l'équipe.
- **Validation :** tests adaptés au nouveau mécanisme et cas d'altération,
  refus, interruption et changement de configuration ajoutés; résultats
  réels dans `docs/validation-D5.md`. Les entrées antérieures sont historiques.

### D5 §4 — diagnostic de l'environnement de revue — 18 décembre 2026

- **Retour humain :** le lancement `initial` s'arrête sur l'API
  `production-apply` avec une erreur générique qui masque le diagnostic.
- **Correction :** messages ciblés pour environnement absent/inaccessible,
  authentification, droits/forfait et réseau; lien vers les réglages et
  rappel qu'aucun secret n'est à recopier. Le contrôle de revue est conservé.
- **Limite observée :** les deux essais de lecture API depuis l'agent, dont un
  hors du bac à sable, échouent sur la connexion à `api.github.com`. L'absence
  de l'environnement dans le compte n'est donc pas confirmée. Aucun réglage
  GitHub ni déploiement AWS modifié; revue humaine du diff à faire.

### D5 §4 — installation sans D4 — 18 décembre 2026

- **Demande et décision humaines :** après explication de la dépendance au D4,
  l'équipe demande d'ajouter le mode d'installation neuve. Décision consignée
  avant l'implémentation dans l'[ADR-0022](docs/adr/0022-INSTALLATION_D5_NEUVE.md),
  qui complète le parcours de transfert sans modifier l'ADR précédent.
- **Implémentation :** choix `fresh` dans le lanceur, phases pipeline et
  Terraform `fresh_prepare`/`fresh`, refus d'état D4/D5 existant, création
  directement en t3.micro avec accès EC2 filtrés, contrôle de base vide puis
  migrations uniques, maintenance jusqu'à validation DNS et ouverture explicite.
  Les protections EC2/EBS/RDS et la revue du plan sont conservées.
- **Limites :** backend/IAM, runner et configuration GitHub préalables; premier
  compte via SSM et commande Django interactive, aucune donnée de démonstration.
  Une installation neuve ne prouve pas le transfert B4 d'un D4 existant. Aucun
  appel AWS de déploiement ni modification GitHub exécuté par l'agent.
- **Validation et revue :** nouveaux tests sur les états existants, le refus
  d'une base non vide/injoignable, l'ordre des migrations et l'absence d'import.
  Résultats réels dans `docs/validation-D5.md`; revue humaine du diff à faire.

### Lanceur unique D5 — 18 décembre 2026

- **Demande humaine :** retrouver une commande qui déploie correctement depuis
  le même dépôt, comme auparavant; conserver la configuration GitHub existante.
- **Implémentation :** `infra/scripts/deployer.py` enchaîne les phases initiales
  sur un SHA distant figé, suit les pipelines et conserve leur ID pour la
  reprise; après bascule, propose le déploiement courant. Les variables et noms
  de secrets sont vérifiés dans `production`, sans copie de secrets. Le suivi
  historique expose aussi les entrées D5 et ne lit plus de fichier privé.
- **Limites conservées :** bootstrap IAM et règles de revue préalables; revue
  des plans et changements DNS guidés; arrêt sur échec ou dispatch incertain,
  sans nouvelle tentative de transfert automatique. Aucun déploiement réel
  lancé par l'agent. Revue humaine du diff à effectuer.
- **Validation :** tests du parcours et des échecs ajoutés; résultats réellement
  obtenus consignés dans `docs/validation-D5.md`.

### Correction de la configuration GitHub D5 — 18 décembre 2026

- **Retour humain :** l'équipe conteste la recopie des variables et rappelle
  qu'elle réutilise le même dépôt et sa configuration existante.
- **Correction :** les jobs de plan et d'application utilisent tous deux
  `production`. Les variables sont chargées dans une étape, après activation de
  cet environnement, puis transmises aux étapes suivantes par `GITHUB_ENV`.
  Le job de revue dans `production-apply` ne requiert aucune recopie de variable
  ou de secret et ne reçoit aucun accès AWS. Le sujet OIDC reste `production`.
  Aucun secret ou paramètre GitHub réel n'a été lu ni modifié par l'agent.
- **Revue humaine et vérification :** voir le complément du rapport de
  validation; 81 tests d'infrastructure (79 réussis, 2 ignorés), 20 tests de
  protection et les contrôles statiques passent. La revue humaine du nouveau
  diff reste à faire.

### D5 §4 — Deux EC2, ALB et RDS — 18 décembre 2026

- **Besoins :** préparer dans le dépôt l'architecture et les preuves B1–B10,
  sans modifier de ressource AWS. Conserver les données et les protections D4.
- **Questions et décisions humaines :** l'équipe confirme l'annonce de correction
  du D4; choisit Cloudflare en proxy devant ALB, les secrets GitHub existants,
  des EC2 publiques filtrées et une maintenance pour le transfert. Elle a ensuite
  explicitement demandé l'implémentation du plan détaillé proposé.
- **Plan retenu :** conserver l'EC2/disque/VPC D4, ajouter une seconde EC2,
  ALB/ACM et RDS privé; centraliser les migrations, déployer successivement,
  comparer comptages et soldes, documenter restauration et vidéo. Décisions
  consignées avant le code dans l'[ADR-0021](docs/adr/0021-DEPLOIEMENT_D5.md).
- **Implémentation :** Terraform D5 avec préparation conservant D4, groupe cible
  et RDS protégé; pipeline de plan sauvegardé et application après revue;
  production D5 distincte des scripts historiques; configuration commune privée;
  transfert vers une cible vide avec arrêt des écrivains, conservation du dump
  et comparaisons; verrou PostgreSQL et marqueur de migration; drainage, contrôles
  et reprise de bascule sans réimport. Maintenance conservée jusqu'à confirmation
  du routage Cloudflare. Guide et scénario vidéo dans
  [docs/deploiement-D5.md](docs/deploiement-D5.md).
- **Correction pendant les vérifications :** cinq tests historiques de suivi
  n'isolaient pas la racine du clone et ont tenté de lire sa configuration privée;
  l'accès a été refusé par les permissions, aucun contenu n'a été obtenu.
  Leur racine utilise maintenant un répertoire temporaire. Les assertions de
  comportement existantes ont été conservées.
- **Vérification :** résultats et limites dans
  [docs/validation-D5.md](docs/validation-D5.md). Les tests Docker/PostgreSQL,
  le fournisseur Terraform local et les preuves AWS ne sont pas déclarés réussis.
- **Revue humaine du diff :** à faire. Aucun nom de relecteur, avis, commit de
  revue ou résultat réel de bascule/restauration n'est inventé. Ajouter les SHA
  d'implémentation et de correction après création des commits et revue.

### Méthode retenue

Les consignes de l’agent sont versionnées dans [AGENTS.md](AGENTS.md), à relire à
chaque session. Pour chaque changement, nous conservons les besoins, les zones
grises, nos décisions, le plan, l’implémentation, les validations et une revue
humaine du **diff**. Les éléments ci-dessous marqués « À compléter » ne sont pas
des actions déjà réalisées.

### Mise en place du dispositif — 17 décembre 2026

- **Besoins :** encadrer l’agent pour le Devoir 5 avec des règles propres à Café
  Dolbeau et des preuves de la direction humaine du travail.
- **Questions et réponses :** l’agent a proposé des consignes seules, un journal
  seul ou un dispositif complet; l’équipe a choisi le dispositif complet. Elle
  a choisi de baser la revue sur le prochain changement plutôt que sur un ancien
  commit. Elle a accepté les critères issus de l’extrait du devoir et pourra
  fournir un barème plus précis.
- **Décision et plan :** l’équipe a demandé l’implémentation du plan « Encadrer et
  documenter l’utilisation de l’IA — Devoir 5 » : créer les consignes, préparer le
  journal et vérifier la protection existante sans déploiement.
- **Implémentation :** ajout de `AGENTS.md` et de cette section, sans modification
  du comportement applicatif. Commit de mise en place : **à compléter après
  création du commit**.
- **Validation :** résultats des vérifications consignés plus bas.
- **Revue humaine :** à faire; cette entrée ne constitue pas la revue obligatoire
  du prochain changement.

### Protection automatisée existante

Le workflow [.github/workflows/deploy.yml](.github/workflows/deploy.yml) soumet le
plan Terraform JSON à [infra/scripts/check-plan.py](infra/scripts/check-plan.py)
avant d’appliquer le plan sauvegardé. Le contrôle refuse :

- Toute action contenant `delete` pour `aws_instance`, `aws_ebs_volume` et
  `aws_volume_attachment`, y compris un remplacement dans les deux ordres.
- Une modification de `root_block_device` d’une instance lorsque les états
  avant et après sont présents.

Il autorise notamment les créations et les opérations sans changement. Son
périmètre est limité à ces contrôles du plan : il ne protège pas les suppressions
de données SQL, les commandes Docker manuelles ou les autres types de ressources.
Il ne remplace donc pas les sauvegardes ni la revue humaine.

Les cas synthétiques sont déjà définis par `PlanProtectionTests` dans
[infra/tests/test_pipeline.py](infra/tests/test_pipeline.py). Commande reproductible,
depuis la racine, sans appel AWS ni déploiement :

```bash
python3 -m unittest discover -s infra/tests -p test_pipeline.py -k PlanProtectionTests -v
```

### Vérifications de la mise en place — 17 décembre 2026

- La commande ciblant `PlanProtectionTests` ci-dessus a réussi : **3 tests**,
  couvrant les créations et absences de changement autorisées, les suppressions
  et remplacements refusés des trois types protégés, et la modification refusée
  du disque racine.
- Vérification locale par script Python : les chemins et liens locaux cités
  existent; le contenu initial de `AI-USAGE.md` est conservé intégralement.
- `git diff --check` et `git diff --cached --check` : aucune erreur d’espacement
  dans les modifications. Les deux fichiers documentaires sont indexés pour le
  prochain commit; aucun commit n’a été créé par l’agent.
- Suite applicative non exécutée : seuls des fichiers de documentation ont été
  modifiés. Aucun déploiement ni accès AWS n’a été effectué.
- Ces vérifications ont été effectuées par l’agent; la revue humaine reste à
  effectuer et les réponses personnelles restent à rédiger par l’équipe.

### Renforcement demandé par l’équipe — 17 décembre 2026

- **Besoin et décision humaine :** l’équipe demande des hooks, interdit à l’agent
  de lire `.env` et impose de conserver les migrations et ADR déjà versionnés.
  Seul `.env.example` sert à consulter la configuration.
- **Plan retenu par l’agent :** hook Codex avant les outils, profil de permissions
  local, hook Git avant commit et contrôle CI. Une nouvelle migration ou un
  nouvel ADR reste permis. Les limites et étapes d’activation sont décrites dans
  [docs/hooks.md](docs/hooks.md).
- **Implémentation :** scripts de vérification sans lecture des secrets,
  configurations des hooks et du profil, workflow CI, tests dans des dépôts
  jetables et mise à jour des consignes. Références Git : à compléter après commit.
- **Validation :** les 20 tests de `scripts/tests/test_protections.py` passent,
  dont un vrai commit refusé par le hook Git dans un dépôt temporaire. La commande
  est `python3 -m unittest discover -s scripts/tests -p test_protections.py -v`.
  Aucun `.env` réel n’a été ouvert pour cette intervention.
- **Activation :** `core.hooksPath=.githooks` est configuré sur ce clone. Le hook
  Codex est installé, mais reste à approuver dans `/hooks`; le profil de
  permissions doit être chargé dans une nouvelle session. Le contrôle CI sera
  disponible après publication; son caractère obligatoire doit être configuré
  dans les règles de branche GitHub. Aucun commit ni déploiement n’est effectué.
- **Revue humaine et bilan de délégation :** à compléter par l’équipe après
  lecture du diff. Les vérifications de l’agent ne constituent pas cette revue.

### Promotions du Devoir 5 — 17 décembre 2026

**Statut : implémentation et validation par l’agent; revue humaine à effectuer.**

#### Besoins, questions et décisions de l’équipe

La demande porte sur les promotions configurables (§2.1–2.4) : périodes,
récurrences, droits locaux/réseau, fidélité commune, trace des bonus et rapport
du coût. L’agent a inspecté le code, les tests, la conception et l’ADR-0011 avant
de présenter les écarts. L’existant utilisait des seuils et réserves indépendants,
interdisait les chevauchements et réservait l’administration au propriétaire.

Les échanges ont fixé les règles suivantes :

- conserver les compteurs par promotion pour le suivi et utiliser la fidélité
  commune pour les nouvelles récompenses;
- conserver le prépayé et l’ancien régime sans conversion des soldes;
- refuser les débuts passés; après utilisation, autoriser seulement le nom,
  la prolongation et l’arrêt;
- permettre une récurrence sans fin et une portée réseau incluant les futurs cafés;
- appliquer une seule promotion, avec choix pour la période et exception locale
  du gérant, y compris face à une récurrente réseau;
- reprendre automatiquement la récurrence après fin ou arrêt de la limitée;
- annuler sans dette pour une récompense déjà consommée;
- présenter un équivalent théorique avec le seuil enregistré à l’achat.

Le plan final « Promotions : une seule appliquée, avec remplacement temporaire »
a été explicitement demandé en implémentation par l’équipe. Il remplace la
première proposition de cumul. Les décisions détaillées sont conservées dans
l’[ADR-0018](docs/adr/0018-PROMOTIONS_CONFIGURABLES.md); les anciens ADR ne sont pas réécrits.

| Proposition non retenue | Décision de l’équipe | Conséquence dans le code |
| --- | --- | --- |
| Addition des bonus des promotions simultanées, initialement envisagée | Une seule promotion doit être appliquée; une récurrente peut céder temporairement sa place | Conservation de la référence unique sur chaque transaction et ajout des choix locaux. |
| Calculer le suivi uniquement depuis les transactions | Conserver des compteurs de suivi par promotion | Ajout des bonus nets au compteur existant, avec conservation des instantanés de fusion. |
| Recalculer l’équivalent historique au seuil actuel | Utiliser le seuil lors de l’achat | Le seuil est enregistré sur la transaction et repris dans le rapport. |

#### Implémentation et preuve à relire

- Base Git de l’application : `f054d7933599c02d5bb238f110c8cda0f2de1f8c`.
- Ajout du régime à étampes, des récurrences, de la portée réseau et des choix
  locaux. Les créations de l’administration utilisent le nouveau régime;
  les anciennes promotions gardent leurs seuils et soldes.
- Calcul commun des récompenses, bonus et seuil enregistrés sur les achats,
  compensation des annulations et suivi réversible des fusions.
- Administration locale pour le gérant, exception de remplacement réseau,
  affichage à la caisse et rapport HTML/Excel par promotion.
- Nouvelle migration `0021_promotions_etampes`; aucune migration ancienne modifiée.
- Le diff de l’application avant revue humaine est conservé dans
  [docs/revues/devoir5-promotions-initial.diff](docs/revues/devoir5-promotions-initial.diff).
  Les SHA du commit initial et des corrections humaines seront ajoutés après
  leur création. Aucun commit n’est créé par l’agent.

#### Vérification technique par l’agent

Cette vérification **ne constitue pas la revue humaine du cours**.

| Constat de l’agent | Correction effectuée et vérification |
| --- | --- |
| La récurrente retenue pour toute la période laissait encore la limitée s’appliquer les autres jours | La limitée reste inactive toute la période; test dédié ajouté. |
| Les formulaires de l’administration affichaient un champ historique absent du nouveau formulaire | Liste des champs adaptée au régime; tests de création et consultation de l’administration. |
| Deux tests de migration comparaient toutes les colonnes et ignoraient les nouvelles données de trace | Vérification explicite des valeurs historiques `etampes_bonus=0` et `seuil_fidelite_applique=None`, sans retirer les assertions existantes. |
| Un choix devenu utilisé entre validation et sauvegarde pouvait provoquer une erreur serveur | Refus de l’écriture, annulation de la transaction et message dans l’administration; test du conflit ajouté. |
| Une récurrence soumise sans jour pouvait échouer pendant la recherche de conflits | Erreur de validation explicite et test de soumission incomplète. |

Les tests applicatifs utilisent un projet Compose isolé, avec ses propres volumes :

```bash
docker compose --env-file .env.example -f docker/compose.yaml -p cafe-d5-tests --profile test run --build --rm tests
```

Les tests locaux ciblés et la vérification de cohérence des migrations ont été
lancés avec `PYTHON_DOTENV_DISABLED=1`, un `SECRET_KEY` fictif et une base SQLite
dans `/tmp`, afin de ne pas charger `.env`. Aucun `.env` privé n’a été ouvert.
Résultats définitifs : **366 tests Django sur PostgreSQL réussis, 11 tests
JavaScript réussis et 20 tests des protections réussis**. `manage.py check` ne
signale aucun problème; `makemigrations --check --dry-run` ne détecte aucun
changement manquant. Le diff conservé est sans lignes de contexte et sa cohérence
avec l’application a été vérifiée en lecture seule avec :

```bash
git apply --reverse --check --unidiff-zero docs/revues/devoir5-promotions-initial.diff
```

Aucun déploiement ni migration sur une base réelle n’est effectué.

#### Revue humaine et réflexion personnelle

À compléter par l’équipe : relecteur, date, critères examinés, emplacements dans
le diff, constats, corrections demandées et vérification des corrections. Ne pas
présenter les constats de l’agent ci-dessus comme une lecture humaine.

- Quelle décision avons-nous refusé de laisser à l’agent, et pourquoi ?
  **Réponse personnelle à rédiger par l’équipe.**
- Quelle décision lui avons-nous laissée, et le regrettons-nous ?
  **Réponse personnelle à rédiger par l’équipe.**

### Un ADR par demande — 17 décembre 2026

L’équipe demande un ADR distinct par demande. L’agent ajoute la règle dans
`AGENTS.md` et documente séparément :

- [§2.1 — ADR-0018 : promotions configurables](docs/adr/0018-PROMOTIONS_CONFIGURABLES.md);
- [§2.2 — ADR-0019 : fidélité et annulations](docs/adr/0019-FIDELITE_PROMOTIONS.md);
- [§2.3 — ADR-0020 : coût des promotions](docs/adr/0020-COUT_PROMOTIONS.md);

Les références de cette entrée ont été corrigées le 19 décembre 2026 pour
correspondre aux fichiers présents : ADR-0018 à ADR-0020. Aucun ADR de périmètre
n’est présent; les ADR versionnés sont conservés intégralement. Les liens de
consultation du README et de la conception pointent vers les ADR par demande.
Le code applicatif et le diff conservé pour la revue humaine ne sont pas modifiés.
La vérification porte sur les liens locaux, la conservation des ADR existants
et le diff documentaire; aucune nouvelle exécution des tests applicatifs n’est
nécessaire pour ce changement uniquement documentaire. La revue humaine reste
à effectuer.

### Rédaction de la rétrospection V3 — 17 décembre 2026

- **Demande humaine :** rédiger la rétrospection en expliquant que le code
  prenait déjà en compte une grande partie des besoins.
- **Plan et rédaction par l'agent :** reprendre le format des rétrospectives
  précédentes dans [docs/retrospection-V4.md](docs/retrospection-V4.md), comparer
  les mécanismes de la V3 aux ajouts du Devoir 5 et ajouter un lien au README.
  Le texte distingue les bases réutilisées des changements de règles nécessaires.
- **Sources :** rétrospectives V1/V2, conception, ADR-0011 et ADR-0018 à 0020,
  ainsi que le journal existant. Aucun résultat de test applicatif ni aucune
  revue humaine supplémentaire ne sont attribués à cette rédaction.
- **Revue humaine :** texte proposé à relire par l'équipe, notamment le bilan
  rédigé à la première personne et la décision qu'elle changerait avec le recul.
- **Validation documentaire :** liens des rétrospectives vérifiés par script
  Python (4 liens, aucun manquant); `git diff --check` et
  `git diff --cached --check` sans erreur. Les 20 tests de protection
  (`python3 -m unittest discover -s scripts/tests -p test_protections.py -v`)
  et `python3 scripts/verifier_fichiers_proteges.py` réussissent. La suite
  applicative n'est pas relancée pour cette modification documentaire.

### Gabarit à copier pour le prochain changement

**Statut : à compléter lors du prochain changement réel.**

| Étape | Informations à consigner |
| --- | --- |
| Identification | Date, membres de l’équipe, outil et modèle réellement utilisés, titre du changement. |
| Besoins | Demande initiale, sources consultées, comportement attendu et critères d’acceptation. |
| Zones grises | Questions exactes ou résumé fidèle, options proposées et réponses de l’équipe. |
| Décisions | Propositions acceptées, modifiées ou refusées, auteur de la décision et justification. |
| Plan | Plan retenu avant l’implémentation et modifications du plan décidées ensuite. |
| Implémentation | Résumé, référence de base et commit initial produit par l’agent. |
| Validation | Commandes réellement exécutées, résultats, limites et scénarios non vérifiés. |
| Revue humaine | Nom du relecteur, date, références exactes du diff, constats et corrections demandées. |
| Corrections | Commits de correction, vérifications exécutées et résultat de la nouvelle revue. |

Pour retrouver la preuve, conserver les SHA de `BASE`, `INITIAL` et `FINAL` dans
l’entrée. `INITIAL` désigne l’implémentation avant les corrections issues de la
revue. Lire `git diff BASE INITIAL` pour le travail initial, puis
`git diff INITIAL FINAL` pour les corrections, en remplaçant ces noms par les SHA
consignés. Ne pas fusionner ou écraser ces références avant d’avoir conservé les
diffs nécessaires à l’évaluation. Si aucune correction n’est nécessaire,
l’indiquer et utiliser la même référence pour `INITIAL` et `FINAL`.

#### Revue humaine du diff

La grille provisoire porte sur les règles métier, les permissions, l’intégrité
des données, la lisibilité et la pertinence des tests. Pour chaque critère,
consigner les fichiers ou passages examinés et les scénarios vérifiés; justifier
les critères non applicables. Adapter cette grille si le barème du cours est
fourni.

| Emplacement dans le diff | Constat et impact | Correction demandée par l’équipe | Commit de correction | Vérification finale |
| --- | --- | --- | --- | --- |
| À compléter | À compléter après lecture humaine | À compléter | À compléter | À compléter |

Un test réussi ou une revue automatisée ne prouve pas une lecture humaine du
diff. Ne pas inventer de défaut : si aucun défaut n’est trouvé, noter les critères
examinés et ce résultat. Si des défauts sont trouvés, documenter ce que l’équipe a
fait corriger et sa vérification après correction.

#### Propositions de l’agent non acceptées

À remplir à partir des échanges réels du changement; les choix de format du
journal ne remplacent pas une décision sur le travail produit.

| Proposition de l’agent | Décision de l’équipe et justification | Solution finalement retenue | Référence de l’échange ou du diff |
| --- | --- | --- | --- |
| À compléter lors d’un refus réel | À compléter | À compléter | À compléter |

#### Réflexion personnelle de l’équipe

- **Quelle décision avons-nous refusé de laisser à l’agent, et pourquoi ?**
  À rédiger par l’équipe à partir d’une décision réelle.
- **Quelle décision lui avons-nous laissée, et le regrettons-nous ?**
  À rédiger par l’équipe : décision, résultat observé et bilan. L’agent peut aider
  à reformuler notre réponse sans en inventer le contenu.
