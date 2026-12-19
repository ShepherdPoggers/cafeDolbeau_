# ADR-0028 — Modifier une promotion en cours

- **Statut :** Accepté
- **Date :** 2026-12-17
- **Demande concernée :** §5.2.1
- **Complète :** [ADR-0018](0018-PROMOTIONS_CONFIGURABLES.md) (précisions du 19 décembre 2026)

## Décision

Le début de la période ne fige pas à lui seul les paramètres. Dès qu’une
promotion a servi ou qu’un choix local a été figé, on peut encore corriger
son nom, prolonger sa durée avant expiration ou y mettre fin avec l’action
d’arrêt. Le choix de chaque café se fige à son premier achat direct pendant
la période limitée, même si la récurrente a priorité. Annuler cet achat
ne permet pas de revenir sur le choix.

## Options écartées et conséquences

Bloquer dès le début aurait empêché de corriger une erreur avant le premier
achat. Changer le nombre d’étampes après usage aurait donné deux significations
à la même offre. On arrête donc l’offre avant d’en créer une autre. La
récurrente suspendue reprend aux jours prévus si elle est encore valide.

Les [tests des promotions](../../src/CafeDolbeau/test/test_promotions_etampes.py)
couvrent le choix local, la modification après utilisation et l’arrêt anticipé.
