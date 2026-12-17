# ADR-0018 — Promotions configurables et remplacement temporaire

- **Statut :** Accepté
- **Date :** 2026-12-17
- **Demande concernée :** §5.2.1

## Contexte

L’application possède déjà des promotions limitées, configurées par le
propriétaire. Il faut ajouter la récurrence, les droits des gérants et le choix
entre une récurrente et une promotion limitée, sans modification du code à chaque
opération de gestion.

## Décision

Le gérant gère une nouvelle promotion locale dans un de ses cafés autorisés.
Le propriétaire peut sélectionner plusieurs cafés ou tout le réseau. La portée
réseau inclut automatiquement les futures succursales.

Une promotion accorde N étampes par achat direct. Elle couvre une période avec
une fin obligatoire, ou un jour hebdomadaire avec une fin facultative. Les dates
sont inclusives, dans le fuseau de Toronto. Une création ou une modification du
début ne peut pas antidater la promotion; un début inchangé reste valide.

Une seule promotion s’applique à un achat. Deux limitées ou deux récurrentes
applicables le même jour sont incompatibles dans un café. Une limitée peut
rencontrer une récurrente si le choix pour la période est explicite. Si la
récurrente est retenue, la limitée reste inactive pendant toute sa période,
y compris les jours sans récurrence. Sinon, la limitée suspend la récurrente.

Le propriétaire définit le choix par défaut d’une limitée réseau. Le gérant peut
définir une exception dans son café, sans modifier les autres cafés ni la
programmation réseau. Les futurs cafés héritent du défaut réseau.

Le choix local se fige au premier achat direct dans le café pendant la période
limitée, même si la récurrente est retenue. Un achat de carte ou une consommation
entièrement couverte par les réserves ne fige pas le choix. Annuler un achat ne
défige pas la programmation. Après utilisation, seuls le nom, la prolongation et
l’arrêt restent modifiables.

L’arrêt est définitif et tracé. Après fin ou arrêt anticipé de la limitée, la
récurrente reprend automatiquement à ses jours prévus si elle reste valide.

## Options écartées

- Cumuler ou multiplier les bonus : l’équipe impose une seule promotion appliquée.
- Choisir à chaque achat : la décision est enregistrée pour la période.
- Réactiver manuellement la récurrente : sa programmation est conservée.
- Autoriser les débuts passés : aucun recalcul rétroactif n’est prévu.

## Conséquences

La planification nécessite une fréquence, une portée réseau et des choix locaux.
Les formulaires et services contrôlent les droits côté serveur. L’administration
et la caisse indiquent la promotion appliquée et les suspensions temporaires.
Les règles de fidélité sont définies séparément dans l’[ADR-0019](0019-FIDELITE_PROMOTIONS.md).
