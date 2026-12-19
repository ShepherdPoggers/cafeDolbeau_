# ADR-0031 — Distribuer la même configuration aux deux instances

- **Statut :** Décision confirmée par l’équipe
- **Date :** 2026-12-19
- **Demande concernée :** §5.4 (section 4.1, configuration commune)
- **Complète :** [ADR-0021](0021-DEPLOIEMENT_D5.md)

## Décision

Le [pipeline](../../.github/workflows/deploy.yml) lit les variables et secrets
de l’environnement GitHub `production`. Il [prépare une fois](../../infra/scripts/prepare-d5.py)
le fichier privé `runtime.conf`, le manifeste Compose et les images du SHA.
Les deux machines reçoivent le même paquet via S3 et vérifient ses empreintes.
Django utilise la même clé et la même base RDS pour les sessions. La lecture
automatique d’un fichier local de variables est désactivée dans la V5.

## Options écartées et conséquences

Saisir les valeurs séparément sur chaque EC2 exposerait les deux serveurs
à des écarts de configuration. L’affinité de session masquerait le problème
jusqu’à une panne. Le paquet contient des secrets et reste privé. Une rotation
demande une mise à jour coordonnée. Chaque EC2 collecte ses fichiers statiques.

[Tests du paquet](../../infra/tests/test_d5.py) et
[test de session partagée](../../src/CafeDolbeau/test/test_d5_deployment.py)
