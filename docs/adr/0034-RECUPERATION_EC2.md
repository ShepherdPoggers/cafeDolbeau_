# ADR-0034 — Rétablir le service après la perte d’une ou des deux EC2

- **Statut :** Besoin confirmé par l’équipe, implémentation à revoir
- **Date :** 2026-12-19
- **Demande concernée :** §5.4 (reprise des serveurs applicatifs)
- **Complète :** [ADR-0021](0021-DEPLOIEMENT_D5.md) et [ADR-0032](0032-MISE_A_JOUR_SUCCESSIVE.md)

## Décision

Si la V5 était en service et que RDS reste disponible, l’équipe lance
le mode `recover` avec le SHA de la version déployée. Le [contrôle du plan](../../infra/scripts/check-recovery-plan.py)
autorise uniquement la création des EC2 manquantes. Le [coordinateur](../../infra/scripts/deploy-d5.py)
laisse toute cible saine en service et vérifie sa version. Il compare le
SHA demandé au dernier SHA enregistré dans RDS, puis remet les instances
en service une à la fois, sans relancer les migrations.

## Options écartées et conséquences

Une mise à jour ordinaire exige deux cibles saines au départ. Quand seuls
les serveurs sont touchés, revenir à une sauvegarde de RDS ferait perdre
les écritures plus récentes. Si les deux EC2 ont disparu, le site reste
indisponible jusqu’à ce que l’ALB déclare la première cible saine. Les
fichiers locaux des instances supprimées ne sont pas récupérés.

[Tests de récupération d’une ou des deux EC2](../../infra/tests/test_ec2_recovery.py)
