# ADR-0026 — Quelle partie d’une consommation porte la promotion ?

- **Statut :** Décision de l’équipe
- **Date :** 2026-12-19
- **Demande concernée :** §5.2.2
- **Complète :** [ADR-0019](0019-FIDELITE_PROMOTIONS.md)

## Décision

L’achat d’une carte et l’utilisation de cafés prépayés ou gratuits ne
donnent aucune étampe. Pour les nouvelles promotions, ces lignes ne portent
aucun lien vers la promotion. Si les réserves ne suffisent pas, seuls l’achat
direct du reste et la récompense éventuelle portent ce lien. Seule la ligne
d’achat enregistre les bonus et le seuil. Les anciennes promotions gardent
leurs propres compteurs et leurs traces.

## Option écartée

Rattacher la promotion du jour à toutes les lignes de la même opération
la ferait apparaître dans le rapport même sans achat. Une consommation
entièrement couverte pourrait aussi empêcher le gérant de modifier la promotion.

## Conséquences

Pour trois cafés dont deux prépayés, une promotion triple donne trois
étampes au total, dont deux bonus. L’annulation porte toujours sur toute
l’opération. Aucun achat passé n’est réécrit.
