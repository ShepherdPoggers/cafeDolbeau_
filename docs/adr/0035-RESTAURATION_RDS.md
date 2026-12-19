# ADR-0035 — Script de restauration RDS

- **Statut :** demande humaine confirmée; implémentation à revoir
- **Date :** 2026-12-19
- **Demande concernée :** §5.4.8; complète les ADR-0021 et 0024

## Besoin et demande humaine

L'équipe demande un script pour la restauration RDS. L'échange décrit la
restauration à un instant donné dans une instance distincte, le contrôle des
données et la question d'une éventuelle bascule de l'application.

## Implémentation proposée

Le script automatise la création d'une copie privée à partir de la base
existante et de ses sauvegardes, après vérification du compte, de la région,
de l'instant et de l'absence de la cible. Il conserve la base source, reprend
son réseau, active la protection contre la suppression et vérifie l'état de la
copie. La confirmation interactive précède la création facturable.

L'équipe précise ensuite vouloir restaurer après suppression de RDS. Le script
utilise alors la sauvegarde automatique conservée et l'identifiant immuable
de l'ancienne instance. Il vérifie la sauvegarde et le réseau, puis restaure
dans une instance distincte. Les comptages et soldes restent à comparer selon
la procédure existante. La bascule de production et le rapprochement de
l'état Terraform restent à décider et à effectuer séparément.

L'équipe choisit finalement de garder la production active pour B8 et demande
un parcours complet depuis le terminal de VS Code. Le plan est d'utiliser
SSM pour mesurer les soldes et les comptages sur une EC2 du projet, d'attendre
que la fenêtre de sauvegarde couvre le relevé, puis de restaurer et comparer
la copie. Seules les empreintes des relevés et les métadonnées de contrôle
reviennent sur le poste. La création reste soumise à confirmation et la
suppression de la copie reste une opération distincte.

## Options écartées et conséquences

- Écraser ou supprimer la base source : incompatible avec les protections et
  les consignes de conservation des données.
- Utiliser le réseau RDS par défaut : la copie doit conserver le réseau privé
  de la source.
- Basculer automatiquement sans vérifier les écritures manquantes : la copie
  représente un instant antérieur et peut perdre des opérations ultérieures.

La copie entraîne des frais et reste conservée jusqu'à une décision humaine
sur sa suppression. En cas de résultat incertain, vérifier la cible dans AWS
avant de relancer. Revue humaine, comparaison des données et essai réel restent
à effectuer. Aucune intervention AWS n'est attestée par cet ADR.
