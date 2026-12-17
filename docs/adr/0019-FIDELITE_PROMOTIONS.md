# ADR-0019 — Intégration des promotions à la fidélité et aux annulations

- **Statut :** Accepté
- **Date :** 2026-12-17
- **Demande concernée :** §5.2.2
- **Complète :** [ADR-0011](0011-PROMOTIONS.md) et [ADR-0003](0003-ANNULATION.md)

## Contexte

Le régime historique possède un seuil, une progression et une réserve gratuite
par promotion. La nouvelle demande impose que les bonus comptent avec les
étampes normales et que les transactions gardent la promotion appliquée.

## Décision

Un achat direct bénéficiant d’une nouvelle promotion donne N étampes au total,
dont N − 1 bonus, dans la fidélité commune. Les récompenses vont dans la réserve
commune et restent disponibles après la fin ou l’arrêt de la promotion.

Chaque transaction d’achat conserve sa promotion unique, les bonus accordés et
le seuil appliqué. Les compteurs par promotion sont conservés pour suivre les
bonus nets, sans réserve gratuite séparée dans le nouveau régime.

L’achat d’une carte conserve dix crédits et un café gratuit. Ni cet achat ni la
consommation des crédits ou des récompenses ne donne de bonus. Si les réserves
ne couvrent pas toute une consommation, seuls les cafés achetés directement
sont admissibles.

Une annulation inverse les effets enregistrés, y compris les étampes bonus et
leur suivi, sans recalcul des achats ultérieurs. Les soldes ne deviennent pas
négatifs : le commerce absorbe les récompenses déjà consommées, sans dette du
client. L’arrêt d’une promotion ne réécrit pas les transactions.

Les anciennes promotions conservent le fonctionnement de l’ADR-0011 : seuils,
progressions, réserves, expirations et annulations. Elles restent gérées par le
propriétaire. Les nouvelles créations dans l’administration utilisent la fidélité
commune. Les deux régimes ne s’appliquent pas simultanément à un achat.

## Options écartées

- Convertir les anciens soldes : leur signification historique doit être préservée.
- Supprimer les compteurs par promotion : l’équipe souhaite conserver ce suivi.
- Accorder des bonus sur le prépayé : ses règles existantes sont maintenues.
- Créer une dette après annulation : la règle sans pénalité du devoir précédent est conservée.

## Conséquences

Une nouvelle migration conserve les données existantes et ajoute les traces du
nouveau régime. Les achats, annulations et fusions mettent à jour les compteurs
atomiquement. Les instantanés de fusion préservent aussi le suivi des bonus.
Le calcul du coût est défini dans l’[ADR-0020](0020-COUT_PROMOTIONS.md).
