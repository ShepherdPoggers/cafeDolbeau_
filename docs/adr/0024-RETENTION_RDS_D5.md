# ADR-0024 — Rétention minimale des sauvegardes RDS

- **Statut :** abandon des sept jours confirmé par l'équipe; implémentation à revoir
- **Date :** 2026-12-18
- **Demande concernée :** D5 §4, B8; remplace la rétention de l'ADR-0021

## Besoin et décision humaine

L'application `50405860549` crée l'ALB mais AWS refuse la création RDS avec
`FreeTierRestrictionError` sur les sept jours de rétention. Après clarification
que B8 exige des sauvegardes automatisées et une restauration testée, sans
imposer sept jours, l'équipe demande explicitement d'abandonner cette durée.
Cette décision autorise l'adaptation de la configuration et du seuil du
contrôle du plan; elle n'autorise pas la désactivation des sauvegardes.

## Implémentation retenue et options écartées

Configurer un jour de rétention, durée positive minimale, et exiger au moins
un jour dans le contrôle du plan. Selon la [documentation RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.BackupRetention.html),
une durée nulle désactive les sauvegardes et la valeur par défaut de l'API
est un jour. Cette source ne confirme pas la limite particulière du plan
gratuit du compte : l'acceptation réelle d'un jour reste à vérifier dans AWS.

- Sept jours et changement de plan AWS : durée non imposée par le devoir,
  abandonnée à la demande de l'équipe.
- Zéro jour : écarté, car ne répond pas aux sauvegardes automatisées de B8.
- Suppression du contrôle RDS : écartée; il exige toujours une durée positive,
  une base privée, chiffrée et protégée, avec snapshot final.

## Conséquences et validation

La fenêtre de restauration passe à un jour. Effectuer le test de restauration
vers une nouvelle instance privée dès que `LatestRestorableTime` couvre
l'instant choisi, avant expiration de cette fenêtre. Les anciens ADR restent
inchangés. Les protections contre suppression et remplacement sont conservées.

Après revue humaine et publication, recalculer un plan depuis l'état actuel
avec `deployer.py --replan-prepare --ref main`, puis revoir ce nouveau plan.
Ne pas réutiliser l'ancien plan après la création partielle des ressources.
Aucune ressource AWS n'est modifiée par cette préparation du code.
