# ADR-0029 — Annuler un achat après utilisation du café gratuit

- **Statut :** Accepté
- **Date :** 2026-12-17
- **Demande concernée :** §5.2.2
- **Complète :** [ADR-0019](0019-FIDELITE_PROMOTIONS.md) (précisions du 19 décembre 2026)

## Décision

L’annulation inverse les variations de l’opération entière et retire ses
bonus du suivi par promotion. On conserve les lignes d’origine et la trace
de l’annulation. Le commerce absorbe un café gratuit déjà consommé si la
réserve ne permet plus de le reprendre.

## Options écartées et conséquences

Une dette imposerait un solde négatif. Rejouer les achats suivants changerait
des transactions déjà enregistrées. Avec neuf étampes au seuil de dix, un
achat double porte le total à onze et accorde un café. Si le client le boit
puis que l’achat est annulé, il retrouve neuf étampes et zéro café gratuit.
Une seconde annulation reste sans effet.

Voir `test_annulation_apres_consommation_sans_dette_et_idempotente` dans
[les tests des promotions](../../src/CafeDolbeau/test/test_promotions_etampes.py).
