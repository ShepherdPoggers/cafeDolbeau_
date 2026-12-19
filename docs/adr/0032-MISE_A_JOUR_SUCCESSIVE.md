# ADR-0032 — Mettre à jour une instance à la fois

- **Statut :** Décision confirmée par l’équipe
- **Date :** 2026-12-19
- **Demande concernée :** §5.4 (section 4.1, ordre de déploiement)
- **Complète :** [ADR-0021](0021-DEPLOIEMENT_D5.md)

## Décision

Après les [migrations](0030-MIGRATIONS_UNIQUES.md), le coordinateur vérifie
que l’autre cible est saine, retire une instance de l’ALB, laisse finir
les requêtes et met à jour ses conteneurs et ses fichiers statiques. Il
vérifie sa santé locale, la réinscrit et attend la confirmation de l’ALB
avant de passer à la suivante.

## Option écartée et conséquences

Un redémarrage simultané couperait les deux caisses. En cas d’échec sur la
première instance, la seconde reste en place. Les deux versions coexistent
brièvement. Une migration incompatible exige une maintenance planifiée.
Le transfert initial du D4 impose aussi une interruption des écritures.

[Tests de l’ordre des opérations et des arrêts sur erreur](../../infra/tests/test_d5.py)
