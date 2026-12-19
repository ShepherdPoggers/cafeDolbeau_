# ADR-0033 — Périmètre des promotions

- **Statut :** Limite imposée par l’énoncé du cours
- **Date :** 2026-12-19
- **Demande concernée :** §5.2.4

## Décision

Une promotion modifie le nombre d’étampes d’un achat direct. Le système
enregistre les opérations de fidélité effectuées par le personnel. La fiche
d’un client sert à retrouver ses soldes et ne lui donne aucun accès au site.

## Options exclues et conséquences

Les paiements, rabais en dollars, comptes de connexion clients et campagnes
par courriel, texto ou publicité sortent du mandat. Le coût présenté au
gérant reste un [équivalent en cafés](0020-COUT_PROMOTIONS.md).
Les [tests d’accès](../../src/CafeDolbeau/test/test_auth.py) vérifient que
les pages de caisse et les écritures exigent une connexion.
