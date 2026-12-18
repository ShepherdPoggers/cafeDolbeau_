# ADR-0023 — Un seul environnement GitHub pour D5 §4

- **Statut :** décision humaine confirmée; implémentation à revoir
- **Date :** 2026-12-18
- **Demande concernée :** D5 §4, complément des ADR-0021 et 0022

L'équipe choisit explicitement de conserver uniquement l'environnement
`production`. Ce choix remplace le mécanisme de revue dans un second
environnement proposé lors de l'implémentation initiale. Les secrets et les
variables restent dans `production`; aucun changement du sujet OIDC n'est requis.

Chaque étape utilise deux exécutions du workflow : calcul et contrôles du
plan, puis application du plan sauvegardé après sa revue et confirmation dans
le lanceur. Celui-ci affiche le plan intégral et demande `APPLIQUER`. La seconde
exécution reçoit l'ID du plan et l'empreinte du paquet approuvé. Le workflow
contrôle sa provenance, son SHA, son mode, sa configuration et ses empreintes
avant toute opération AWS modificatrice. Un plan absent, altéré, périmé ou
incohérent est refusé; un changement d'état invalide le plan Terraform.

Les protections EC2/EBS/RDS et la validation IAM restent obligatoires. La
confirmation est tracée par l'exécution d'application et sa référence au plan.
Ce mécanisme n'impose pas techniquement un second relecteur distinct; la revue
humaine du cours reste à documenter par l'équipe. L'ancien environnement
`production-apply` n'est plus consulté et n'a pas à être créé ni supprimé.

Option écartée : appliquer immédiatement après le calcul dans la même exécution
sans pause de revue. Les parcours D4, installation neuve et mises à jour sont
conservés; aucun déploiement réel n'est effectué par cette modification.
