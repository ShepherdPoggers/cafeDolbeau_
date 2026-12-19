# ADR-0034 — Récupérer les EC2 manquantes

- **Statut :** besoin humain confirmé; implémentation à revoir
- **Date :** 2026-12-19
- **Demande concernée :** §5.4, reprise des serveurs applicatifs; complète les ADR-0021 et 0032

## Besoin et demande humaine

L'équipe demande d'ajouter un script pour pouvoir relancer le service après
la suppression d'une ou des deux EC2. Cette demande ne valide aucune
suppression réelle pendant le travail de l'agent.

## Implémentation proposée pour revue

Le lanceur reçoit le mode `recover` et une version explicite. Le workflow
conserve la phase Terraform `rolling`, prépare un plan et exige sa revue
avant application. Le contrôle historique du plan reste inchangé. Un contrôle
supplémentaire n'accepte que la création des EC2 manquantes; RDS, les volumes
et les autres ressources ne peuvent pas être modifiés dans ce parcours.

La récupération exige une V5 déjà ouverte, la base RDS existante disponible
et les sauvegardes automatiques configurées. Elle conserve la configuration
GitHub commune. Elle vérifie le SHA de l'éventuel serveur sain et le dernier
marqueur de déploiement en base avant activation. Elle ne lance ni transfert
D4, ni initialisation de base, ni migration de schéma.

Le serveur sain continue de servir. Les cibles à récupérer reçoivent les
images de la version demandée puis sont activées successivement. La première
doit être saine avant l'activation de la seconde. Les scripts de coordination
proviennent du workflow publié sur main, pour récupérer aussi une version
applicative antérieure à cette fonctionnalité.

## Options écartées et conséquences

- Retirer `prevent_destroy` ou modifier le contrôle historique du plan :
  contraire aux protections du dépôt.
- Recréer RDS ou restaurer une sauvegarde sur la base active : inutile pour
  une perte limitée aux EC2 et risque pour les données actuelles.
- Utiliser le mode `rolling` sans autre contrôle : il exige deux cibles saines.
- Ajouter un groupe Auto Scaling : changement d'architecture hors de cette demande.

La perte des deux EC2 interrompt le service jusqu'au retour d'une cible.
La reprise est déclenchée manuellement et nécessite GitHub Actions, son runner,
l'état Terraform, les secrets de production et RDS disponibles. Les fichiers
locaux des anciennes EC2 ne sont pas restaurés. Une suppression volontaire
reste soumise au périmètre et à la sauvegarde/restauration validés par l'équipe
selon AGENTS.md. La revue humaine du diff et l'essai réel restent à réaliser.
