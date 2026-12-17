# AI-USAGE

Le modèle utilisé dans ce projet est `GPT6-ASTRA`

Pour ce projet la majorité du code écrit à été généré. Cependant, il n'a pas été généré en une seule fois, nous avons guidé l'IA générative pas à pas pour s'assurer que tout fonctionne comme on le souhaitais.
Les test automatisés ont tous étés écrit par le modèle en même temps pour valider sa sortie, nous n'avons aucune participation dans cette partie.

Le README.MD à premièrement été écrit à la main puis retravailler par le llm. 

## Devoir 5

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
l’[ADR-0018](docs/adr/0018-PROMOTIONS_ETAMPES.md); les anciens ADR ne sont pas réécrits.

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

- [§2.1 — ADR-0019 : promotions configurables](docs/adr/0019-PROMOTIONS_CONFIGURABLES.md);
- [§2.2 — ADR-0020 : fidélité et annulations](docs/adr/0020-FIDELITE_PROMOTIONS.md);
- [§2.3 — ADR-0021 : coût des promotions](docs/adr/0021-COUT_PROMOTIONS.md);
- [§2.4 — ADR-0022 : hors périmètre](docs/adr/0022-PERIMETRE_PROMOTIONS.md).

L’ADR-0018 déjà indexé est conservé intégralement comme synthèse initiale. Chaque
nouvel ADR indique qu’il le remplace pour sa demande. Les liens de consultation
du README et de la conception pointent désormais vers les ADR par demande.
Le code applicatif et le diff conservé pour la revue humaine ne sont pas modifiés.
La vérification porte sur les liens locaux, la conservation des ADR existants
et le diff documentaire; aucune nouvelle exécution des tests applicatifs n’est
nécessaire pour ce changement uniquement documentaire. La revue humaine reste
à effectuer.

### Rédaction de la rétrospection V3 — 17 décembre 2026

- **Demande humaine :** rédiger la rétrospection en expliquant que le code
  prenait déjà en compte une grande partie des besoins.
- **Plan et rédaction par l'agent :** reprendre le format des rétrospectives
  précédentes dans [docs/retrospection-V3.md](docs/retrospection-V3.md), comparer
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
