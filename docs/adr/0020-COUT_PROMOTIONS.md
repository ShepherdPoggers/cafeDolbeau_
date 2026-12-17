# ADR-0020 — Mesurer le coût des promotions

- **Statut :** Accepté
- **Date :** 2026-12-17
- **Demande concernée :** §5.2.3
- **Complète :** [ADR-0012](0012-RAPPORTS_SUCCURSALES.md)

## Contexte

Le propriétaire veut mesurer les cafés gratuits attribuables aux promotions.
Comme leurs bonus se mélangent aux étampes normales, le nombre de récompenses
déclenchées ne constitue pas une attribution exacte du coût à chaque promotion.

## Décision

Pour la période et les cafés sélectionnés, afficher par promotion les bonus
accordés, annulés et nets, ainsi qu’un **équivalent théorique en cafés**. Présenter
les résultats par café puis pour la sélection entière, en HTML et dans Excel.
Les lignes globales ne s’ajoutent pas aux lignes individuelles.

Calculer l’équivalent en additionnant, pour chaque attribution, les bonus divisés
par le seuil enregistré lors de l’achat. Exemple : 25 bonus au seuil 10 valent
2,5 cafés théoriques. Un changement ultérieur du seuil ne modifie pas cette
estimation historique. Ce nombre ne représente pas des cafés réellement consommés.

Les attributions sont comptées à la date d’achat et les retraits à la date
d’annulation. Une période peut donc présenter un net négatif. Ce suivi est
indépendant du filtre des types de cafés du rapport général.

Le gérant voit uniquement ses cafés autorisés; le propriétaire peut consulter
tout le réseau. Les anciennes promotions sont identifiées comme régime
historique, sans leur inventer des bonus.

## Options écartées

- Utiliser le seuil actuel : le résultat d’une ancienne période changerait.
- Compter les cafés consommés comme coût exact : la provenance des récompenses mélangées ne le permet pas.
- Afficher uniquement les bonus : l’équipe retient aussi une conversion théorique explicite.

## Conséquences

Le seuil et les bonus sont conservés sur la transaction conformément à
l’[ADR-0019](0019-FIDELITE_PROMOTIONS.md). Les rapports utilisent ces événements
plutôt que les soldes actuels et contrôlent les accès côté serveur.
