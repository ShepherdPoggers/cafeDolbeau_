# ADR-0027 — Peut-on antidater une promotion ?

- **Statut :** Accepté
- **Date :** 2026-12-17
- **Demande concernée :** §5.2.1
- **Complète :** [ADR-0018](0018-PROMOTIONS_CONFIGURABLES.md) (précisions du 19 décembre 2026)

## Décision

Une nouvelle promotion à étampes commence aujourd’hui ou plus tard, selon
la date de Toronto. Les deux bornes sont inclusives. Déplacer le début
dans le passé est interdit. Conserver la date initiale en modifiant le nom
reste permis, même si la promotion a déjà commencé.

## Option écartée et conséquences

Accepter un début hier aurait imposé de choisir quels achats recalculer,
avec des récompenses parfois déjà consommées. Les achats enregistrés restent
donc inchangés. Le modèle vérifie la date lors de l’enregistrement.

Le test `test_dates_inclusives_et_debut_passe_refuse` dans
[les tests des promotions](../../src/CafeDolbeau/test/test_promotions_etampes.py)
vérifie les bornes.
