# ADR-0025 — Confirmer le déploiement avec Entrée

- **Statut :** demande humaine confirmée; implémentation à revoir
- **Date :** 2026-12-18
- **Demande concernée :** D5 §4; complète l'ADR-0023

## Besoin et décision humaine

L'équipe demande que les vérifications interactives des scripts acceptent
une pression sur Entrée, sans imposer la saisie du mot `APPLIQUER`. Une
confirmation rejetée conserve actuellement le plan mais arrête le parcours,
ce qui rend la reprise difficile à comprendre.

## Implémentation et options écartées

Les confirmations du lanceur `deployer.py` acceptent une réponse vide comme
accord après affichage de la question. Le mot historique reste accepté,
sans distinction de casse; `oui` et `o` sont également acceptés. `non` et
`n` arrêtent le parcours en conservant sa progression. Une autre réponse
affiche une indication et redemande la confirmation. Une fin d'entrée ou
une interruption arrête le suivi sans accord implicite.

Le plan est toujours affiché et vérifié avant cette interaction; son ID et
ses empreintes restent liés à l'application. Entrée signifie que l'opérateur
confirme la vérification annoncée, y compris les pauses ACM, DNS, maintenance
et ouverture. Elle ne réalise pas ces vérifications à sa place.

L'application sans pause est écartée : la demande concerne une validation
par Entrée, pas un déploiement automatique sans interaction. La saisie exacte
et obligatoire des mots historiques est remplacée à la demande de l'équipe.

## Conséquences

La revue humaine reste nécessaire avant de confirmer, mais aucun mot spécial
n'est requis. Une annulation de revue se reprend avec `deployer.py` sans
options, sur le plan conservé; elle ne constitue pas une application échouée
autorisant `--replan-prepare`. Aucun ancien ADR, contrôle du plan Terraform
ou mécanisme de provenance n'est modifié.
