# ADR-0035 — Restaurer et vérifier une copie privée de RDS

- **Statut :** Besoin confirmé par l’équipe, implémentation à revoir
- **Date :** 2026-12-19
- **Demande concernée :** §5.4.8 (B8)
- **Complète :** [ADR-0021](0021-DEPLOIEMENT_D5.md) et [ADR-0024](0024-RETENTION_RDS_D5.md)

## Décision

Pour l’essai B8, la production reste en ligne. Le [lanceur](../../infra/scripts/tester-b8.py)
relève les soldes et le nombre de lignes de chaque table publique via SSM.
Dès que la fenêtre de restauration couvre l’instant du relevé, l’équipe
confirme la création d’une copie privée et chiffrée à cet instant. Le
lanceur compare les empreintes des soldes et des comptages de la copie à
celles du relevé initial. Le rapport local conserve le résultat sans
rapatrier les fichiers clients.

## Options écartées et conséquences

Une bascule automatique vers la copie risquerait de faire perdre les
écritures postérieures au relevé. La copie entraîne des
frais jusqu’à son retrait. Si la source a déjà été supprimée, une sauvegarde
automatique conservée permet de [restaurer une base distincte](../../infra/scripts/restaurer-rds.py).
La vérification des données, la bascule de l’application et la mise à jour
de l’état Terraform restent à effectuer séparément.

[Tests de restauration](../../infra/tests/test_restaurer_rds.py) et
[tests de comparaison et de reprise](../../infra/tests/test_b8.py)
