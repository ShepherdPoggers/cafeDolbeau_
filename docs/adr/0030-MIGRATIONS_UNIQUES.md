# ADR-0030 — Appliquer les migrations une seule fois

- **Statut :** Décision confirmée par l’équipe
- **Date :** 2026-12-19
- **Demande concernée :** §5.4.7 (B7)
- **Complète :** [ADR-0021](0021-DEPLOIEMENT_D5.md)

## Décision

Le coordinateur lance [`migrate_deployment --release SHA`](../../src/CafeDolbeau/management/commands/migrate_deployment.py)
sur la première EC2 avant la mise à jour des serveurs. La commande prend
un verrou consultatif PostgreSQL non bloquant, consulte le marqueur de
version dans `django_migrations` et ne l’inscrit qu’après succès, sous
`d5_deployment`. Elle libère le verrou même en cas d’échec.

## Options écartées et conséquences

Lancer `migrate` au démarrage de chaque serveur créerait une concurrence.
Le verrou seul laisserait une reprise séquentielle rejouer la commande.
Avec le marqueur, le même SHA déjà traité est ignoré. Un échec interrompt
le déploiement avant le retrait des cibles. Le schéma doit rester compatible
avec la version précédente.

[Tests de concurrence, de reprise et d’échec](../../src/CafeDolbeau/test/test_d5_deployment.py)
