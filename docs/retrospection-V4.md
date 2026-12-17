# Rétrospection V4 — Devoir 5

## Une base qui prenait déjà en compte une grande partie des besoins

Notre code prenait déjà en compte une grande partie des mécanismes nécessaires
au Devoir 5. Dès la V3, nous avions prévu des promotions temporaires avec une
date de début, une date de fin et une sélection de succursales. Les clients
avaient un compteur partagé entre les cafés participant à une même promotion.
Les rôles, les affectations des employés, les annulations et les rapports par
succursale étaient aussi déjà présents.

Nous n'avons donc pas eu à repartir de zéro. Le travail a surtout consisté à
faire évoluer ces mécanismes pour répondre aux nouvelles règles. Cette base
couvrait déjà beaucoup de besoins, mais certaines différences demandaient de
vraies modifications, particulièrement dans le calcul de la fidélité et la
planification des promotions.

## Problèmes d'implémentation

### Configurer les promotions

Le modèle de promotion existant permettait déjà de choisir une période et les
succursales participantes. Il a fallu ajouter les récurrences hebdomadaires,
la possibilité de ne pas fixer de fin à une récurrence et une portée réseau
incluant les futures succursales. Les permissions existantes ont servi de base
pour permettre au gérant de gérer une promotion locale dans son café, tout en
réservant les promotions réseau au propriétaire.

La difficulté principale était de déterminer quelle promotion appliquer lorsque
plusieurs programmations se rencontrent. L'ancien fonctionnement refusait les
chevauchements. Le nouveau permet à une promotion limitée de remplacer
temporairement une récurrente, avec un choix explicite et une exception locale.
Une seule promotion s'applique à chaque achat et la récurrente reprend après
la fin ou l'arrêt de la limitée.

### Intégrer les bonus à la fidélité

La fidélité habituelle était déjà commune au réseau, ce qui facilitait l'ajout
des étampes promotionnelles. Par contre, les anciennes promotions avaient leur
propre seuil et leur propre réserve de cafés gratuits. Il ne suffisait donc pas
de modifier une valeur : les nouvelles promotions devaient alimenter la
fidélité commune, tout en conservant le fonctionnement et les soldes des anciennes.

Nous avons conservé les compteurs par promotion pour suivre les bonus. Les
transactions enregistrent les bonus accordés et le seuil utilisé au moment de
l'achat. Les mécanismes existants d'annulation et de fusion ont été adaptés pour
inclure ces informations, en préservant les opérations atomiques et l'absence
de soldes négatifs. L'achat et l'utilisation des cartes prépayées conservent leurs
règles habituelles.

### Mesurer le coût des promotions

Les rapports et les exports Excel existaient déjà. Nous avons pu réutiliser leur
structure et leurs filtres de période et de succursales pour ajouter le suivi des
promotions. Il fallait toutefois conserver davantage d'informations à l'achat
pour que les résultats historiques restent cohérents après un changement du
seuil de fidélité.

Le rapport présente les bonus accordés, annulés et nets, puis leur équivalent
théorique en cafés. Par exemple, 25 étampes bonus avec un seuil de 10 représentent
2,5 cafés théoriques. Cette estimation ne correspond pas au nombre de cafés
réellement consommés, puisque les bonus se mélangent aux étampes habituelles.

## Ce que cette évolution met en évidence

L'ajout des promotions temporaires dès la V3 avait préparé une grande partie du
terrain. La séparation entre les opérations métier, les permissions, les
promotions et les rapports permettait de faire évoluer chaque responsabilité
sans réécrire toute l'application.

Cette évolution montre aussi qu'une structure déjà adaptée ne couvre pas
automatiquement toutes les nouvelles règles. La récurrence, le remplacement
temporaire et la conservation des données historiques nécessitaient des choix
explicites et des validations supplémentaires.

## Décision de la V3 qu'on changerait

Avec le recul, nous aurions intérêt à distinguer dès le départ la règle qui
accorde des étampes et le suivi des effets de chaque promotion. Notre premier
modèle associait une promotion à un seuil et à une réserve indépendants. Cette
décision convenait aux promotions temporaires de la V3, mais rendait moins
directe l'intégration de bonus dans la fidélité commune.

Une séparation plus claire aurait facilité cette évolution. Pour les données
déjà enregistrées, nous avons conservé l'ancien régime et ajouté le nouveau
sans réinterpréter les soldes historiques. La principale leçon est de conserver
les effets et les paramètres d'une opération au moment où elle est effectuée :
ils servent ensuite aux annulations, aux fusions et aux rapports.
