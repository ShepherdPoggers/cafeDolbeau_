# ADR-0022 — Installation D5 sans déploiement D4

- **Statut :** demande humaine confirmée; implémentation à revoir
- **Date :** 2026-12-18
- **Demande concernée :** D5 §4, complément de l'ADR-0021

L'équipe demande explicitement d'ajouter un mode d'installation neuve au
lanceur. Le parcours D4 → D5 de l'ADR-0021 reste disponible et inchangé dans
son principe. Aucun déploiement réel n'est demandé à l'agent.

Le mode `fresh` du lanceur prépare l'infrastructure avec `fresh_prepare`,
valide ACM, initialise une base RDS vide avec `fresh`, puis utilise `rolling`
après validation du DNS et confirmation d'ouverture. Le premier plan exige un
état applicatif vide; les reprises de préparation exigent un état identifié
`fresh_prepare`. Deux EC2 t3.micro sont créées directement, sans entrées SSH ou
HTTP/HTTPS publiques sur les instances. Les migrations sont exécutées une fois
par le coordinateur existant. Aucun dump, import D4 ou comparaison de soldes
historiques n'est inventé. Une base non vide est refusée sans purge.

Le bootstrap IAM/backend, le runner et la configuration GitHub demeurent des
prérequis. Les protections EC2/EBS/RDS et la revue du plan restent obligatoires.
La maintenance est conservée jusqu'à validation du domaine. Après une erreur
d'initialisation ayant créé des tables, la récupération exige une analyse
humaine; le script ne réinitialise pas la base. Le premier compte est créé
séparément par une commande Django interactive via SSM, sans identifiant par
défaut ni données de démonstration.

Option écartée : simuler un D4 vide ou réutiliser son mode de transfert. Cela
masquerait l'absence de source et pourrait viser un déploiement existant.
L'installation neuve ne prouve pas l'exigence B4 de transfert sans perte d'un
D4 réel; cette preuve reste nécessaire lorsque D4 existe.
