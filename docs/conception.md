# Conception de Café Dolbeau

Une fiche client, une carte de fidélité et des réserves de cafés suivent le
client dans tout le réseau. Chaque opération conserve la succursale où elle
a eu lieu. Une récompense gagnée à la succursale Centre peut donc servir à la
succursale Nord. Chaque opération apparaît dans le rapport du bon café.

[Programme de fidélité](#programme-de-fidélité) ·
[Opérations de caisse](#opérations-de-caisse) ·
[Clients](#clients) · [Rôles et succursales](#rôles-et-succursales) ·
[Rapports](#rapports) · [Architecture et migrations](#architecture-et-migrations)

## Programme de fidélité

La règle de calcul des étampes se trouve dans
[`ajouter_cafes`](../src/CafeDolbeau/services.py). À chaque opération, le
service demande à [`promotion_courante`](../src/CafeDolbeau/promotions.py)
quelle offre appliquer dans la succursale. Les employés configurent les
offres dans l’administration sans modifier le code.

### Modèle des promotions

Les [modèles Django](../src/CafeDolbeau/models.py) relient les offres, les
choix des cafés et les lignes enregistrées à la caisse.

```mermaid
erDiagram
    Promotion ||--o{ PromotionSuccursale : concerne
    Succursale ||--o{ PromotionSuccursale : participe
    Promotion ||--o{ ChoixPromotion : autorise
    Succursale ||--o{ ChoixPromotion : choisit
    Client ||--o{ CompteurPromotion : possede
    Promotion ||--o{ CompteurPromotion : suit
    Client ||--o{ TransactionCafe : effectue
    Succursale ||--o{ TransactionCafe : enregistre
    Promotion |o--o{ TransactionCafe : appliquee
    TransactionCafe ||--o| AnnulationTransaction : compensee
```

| Modèle | Rôle dans la V5 |
| --- | --- |
| `Promotion` | Définit les dates, la fréquence, le jour de la semaine, le nombre d’étampes par achat et la priorité en cas de chevauchement. |
| `PromotionSuccursale` | Associe une offre aux cafés sélectionnés. Avec `reseau=True`, l’offre couvre aussi les futures succursales. |
| `ChoixPromotion` | Enregistre le choix d’un café pour une offre limitée et l’instant où ce choix devient définitif. |
| `CompteurPromotion` | Suit les bonus nets d’un client pour une offre, tous cafés participants confondus. |
| `TransactionCafe` | Conserve la promotion appliquée à une ligne. La ligne d’achat enregistre les bonus et le seuil de fidélité utilisé. |

### Quelle offre appliquer le mardi ?

Une offre limitée a une date de fin obligatoire. Une récurrence hebdomadaire
peut rester sans date de fin. Les dates sont inclusives, à l’heure de Toronto.
On peut commencer aujourd’hui ou plus tard. On ne peut pas
[antidater une offre](adr/0027-DEBUT_PROMOTION.md).

Supposons que le réseau donne deux étampes le mardi et que Sud en propose
trois pour sa semaine d’ouverture. Les offres ne se cumulent pas.

| Choix à Sud | Le mardi | Les autres jours de la semaine d’ouverture |
| --- | --- | --- |
| Appliquer l’offre limitée | 3 étampes | 3 étampes |
| Garder la récurrence | 2 étampes | 1 étampe par achat en l’absence d’autre offre applicable |

[`verifier_planification`](../src/CafeDolbeau/promotions.py) refuse deux offres
de même fréquence applicables le même jour au même café. Une offre limitée
qui chevauche une récurrence exige un choix explicite. Le choix local du
gérant prévaut sur `priorite_recurrence` dans sa succursale. Les autres cafés
conservent leur propre choix ou celui prévu par défaut dans
[l’offre limitée](adr/0018-PROMOTIONS_CONFIGURABLES.md).

Le premier achat direct dans un café pendant la période limitée fige le
choix local, même si la récurrence a priorité. Acheter une carte ou utiliser uniquement
des crédits laisse le choix modifiable. Annuler le premier achat ne le
déverrouille pas.

Après utilisation de l’offre ou dès qu’un choix local est figé, on peut encore
[modifier son nom, la prolonger avant expiration ou l’arrêter](adr/0028-MODIFICATION_PROMOTION.md).
L’arrêt est définitif. L’application enregistre l’auteur, la date et le
motif éventuel. À la fin ou à l’arrêt de l’offre limitée, la récurrence
reprend aux jours prévus si elle est encore valide.

### Calcul des étampes et des récompenses

Pour les promotions V5, les étampes supplémentaires vont sur la
[carte commune](adr/0019-FIDELITE_PROMOTIONS.md). On appelle `q` le
nombre de cafés achetés directement et `N` le nombre d’étampes par café.
Sans offre, `N = 1`. Le service lit une fois le seuil actif de
`ParametresCafe` pour toute l’opération.

```text
étampes ajoutées = q × N
bonus            = q × (N − 1)
récompenses      = (total avant + étampes ajoutées) // seuil − total avant // seuil
```

La division entière `//` permet de compter les seuils franchis pendant
l’achat. Le total cumulé reste dans `nombre_cafes_fidelite`. La progression
affichée sur la carte est le reste de sa division par le seuil. Un
[changement de seuil](adr/0005-REGLE_CAFE_GRATUIT.md) prend effet à la
date prévue sans recalculer les récompenses passées.
Les récompenses communes restent disponibles après la fin ou l’arrêt de l’offre.

**Exemple d’achat mixte.** Une carte prépayée couvre onze cafés sur douze,
dont un gratuit. Le dernier café est acheté directement avec une offre triple.
Le client avait neuf étampes et le seuil est de dix.

| Ligne | Quantité | Lien avec l’offre V5 | Effet |
| --- | --- | --- | --- |
| `UTILISE` | 11 | Aucun | Retrait du gratuit et des dix crédits prépayés |
| `ACHAT` | 1 | Oui | Trois étampes, dont deux bonus. Le total passe de 9 à 12. |
| `GRATUIT` | 1 | Oui | Une récompense en réserve et deux étampes sur la carte, sans bonus supplémentaire |

Seul l’achat direct augmente `nombre_cafes_achetes`. Si les réserves
couvrent toute la commande, aucune ligne ne porte la nouvelle promotion.
Ce comportement est décrit dans l’[ADR-0026](adr/0026-CREDITS_ET_TRACE_PROMOTION.md)
et vérifié par les [tests des promotions](../src/CafeDolbeau/test/test_promotions_etampes.py).

### Anciennes promotions

Les [offres historiques](adr/0011-PROMOTIONS.md) conservent leur seuil,
leur progression et leur propre réserve dans `CompteurPromotion`. Pendant
leur validité, un achat augmente le total des achats et fait progresser
ce compteur. La fidélité commune reste inchangée. Les cafés participants
partagent ce compteur et les gratuits de l’offre sont utilisables pendant
sa validité. La planification refuse tout chevauchement avec une telle offre.

## Opérations de caisse

Un achat, une consommation ou l’achat d’une carte produit une ou plusieurs
lignes `TransactionCafe`. Un même `operation_id` les relie. Chaque ligne
conserve l’employé, la succursale, le client, la date, la quantité et les
variations de compteurs nécessaires à une annulation.

- **Achat direct.** Le service enregistre l’achat et ajoute une ligne de
  récompense si au moins un seuil est franchi.
- **Carte prépayée.** Chaque carte ajoute dix crédits et un gratuit à la
  réserve commune, quel que soit le seuil. La ligne `PREPAYE` ne rapporte
  aucune étampe.
- **Consommation.** La caisse utilise d’abord les gratuits d’une offre
  historique active, puis les gratuits communs et les crédits prépayés.
  Elle enregistre le reste comme achat direct dans la même opération.

### Annulation

[`annuler_operation`](../src/CafeDolbeau/services.py) contrôle les droits,
regroupe les lignes et inverse leurs variations. Chaque ligne d’origine
reste consultable avec son `AnnulationTransaction`, l’auteur et la date.
Pour une ancienne transaction sans identifiant d’opération, un gérant
doit [regrouper les lignes et préciser les effets manquants](adr/0003-ANNULATION.md).

L’annulation retire les bonus du compteur de la promotion. Aucun solde
ne descend sous zéro. Si la récompense a déjà été consommée et que la
réserve est vide, [le commerce absorbe ce café](adr/0029-ANNULATION_BONUS.md).
Une seconde annulation de la même opération reste sans effet.

### Écritures simultanées

Dans [`services.py`](../src/CafeDolbeau/services.py), `_avec_clients_verrouilles`
ouvre une transaction atomique et verrouille les fiches concernées dans
l’ordre de leurs identifiants. En caisse, le service verrouille également
la succursale et les promotions applicables. En cas d’échec, les lignes
et les compteurs reviennent ensemble à leur état précédent.

## Clients

Le nom, le téléphone ou le courriel permettent de rechercher une fiche.
Le client fournit au moins un moyen de contact. Chaque numéro ou adresse
renseigné doit être unique. La fiche porte les achats cumulés, les étampes
communes et les réserves de cafés gratuits et prépayés.

- **[Fusion](adr/0007-FUSIONNER.md).** Le service additionne les soldes sans
  accorder de nouveau gratuit, conserve les compteurs avant fusion et
  transfère les transactions à la fiche retenue. La fiche source devient
  inactive. Tant que la fusion est en attente, on peut rétablir les deux
  fiches. La prochaine opération de caisse sur la fiche retenue rend la
  fusion définitive et supprime la fiche source.
- **[Suppression](adr/0006-EFFACER_CLIENT.md).** Le service rattache les
  transactions au client fictif `-1` en conservant `client_origine_id`.
  Il journalise la suppression avant d’effacer la fiche.

Le service vérifie les droits et les soldes présentés à la confirmation.
Une fusion en attente bloque la suppression et l’annulation de transactions
sur les fiches concernées.

## Rôles et succursales

L’[adresse de la caisse](adr/0009-SUCCURSALE.md) indique la succursale
demandée. [`permissions.py`](../src/CafeDolbeau/permissions.py) vérifie
le rôle et les affectations `AffectationEmployeSuccursale` côté serveur.
Les services revérifient les accès à l’enregistrement et à la génération
des rapports pour tenir compte d’un retrait d’affectation.

| Action | Barista | Gérant | Propriétaire |
| --- | --- | --- | --- |
| Consulter les dix dernières transactions d’un client | Réseau | Réseau | Réseau |
| Enregistrer une opération | Cafés affectés | Cafés affectés | Tout le réseau |
| Annuler une opération | Ses propres transactions dans la succursale active, parmi les dix dernières du client | Ses cafés | Tout le réseau |
| Consulter les transactions dans l’administration, les rapports et les exports | Aucun accès | Ses cafés | Tout le réseau |
| Gérer une promotion V5 | Aucun accès | Un de ses cafés par promotion | Un ou plusieurs cafés, ou le réseau |
| Choisir entre deux promotions | Aucun accès | Choix local pour ses cafés | Choix par défaut et choix locaux |

Les [rôles applicatifs](adr/0010-ROLES.md) reposent sur les permissions
Django `acces_base`, `acces_gerant` et `acces_proprietaire`. Le gérant peut
créer des comptes de barista et gérer leurs affectations dans ses cafés.
Le propriétaire gère les succursales, les rôles et les affectations de tout
le réseau. Un superutilisateur Django désigne le premier propriétaire et
conserve la gestion des privilèges techniques.

## Rapports

Le formulaire [`RapportForm`](../src/CafeDolbeau/forms/forms_rapports.py)
valide la période, les succursales et les types
de transactions. Dans [`rapports.py`](../src/CafeDolbeau/rapports.py),
`generer_rapport` regroupe les opérations et leurs annulations
[par succursale](adr/0012-RAPPORTS_SUCCURSALES.md), puis calcule le total
de la sélection. Les mêmes résultats alimentent la page HTML et l’export
Excel produit par `exporter_excel`.

Le suivi des promotions est indépendant du filtre des types de transactions.
Il présente les bonus accordés à la date d’achat, les retraits à la date
d’annulation et le solde net par offre. Une période peut donc avoir un net
négatif si les achats annulés datent d’une période antérieure.

Pour estimer le [coût en cafés](adr/0020-COUT_PROMOTIONS.md), le rapport
additionne les bonus signés de chaque achat divisés par son seuil
`seuil_fidelite_applique`. Dans l’exemple des douze cafés, les deux bonus
valent **0,2 café théorique**, même si le client a obtenu un gratuit.
Un changement ultérieur du seuil laisse ce résultat intact. Les offres
historiques sont identifiées séparément.

## Architecture et migrations

Au D4, [une seule EC2](adr/0017-CLOUDFLARE.md) hébergeait le tunnel
Cloudflare, Nginx, Django et PostgreSQL. La V5 prévoit deux EC2 derrière
un ALB et une base PostgreSQL privée sur RDS. Les sessions et les soldes
sont partagés. Les deux serveurs reçoivent la
[même configuration](adr/0031-CONFIGURATION_COMMUNE.md) et servent leurs
fichiers statiques localement. Les migrations s’exécutent
[une seule fois](adr/0030-MIGRATIONS_UNIQUES.md) avant la
[mise à jour successive des instances](adr/0032-MISE_A_JOUR_SUCCESSIVE.md).

La [migration 0021](../src/CafeDolbeau/migrations/0021_promotions_etampes.py)
préserve le régime des offres existantes. Les anciennes transactions ont
zéro bonus et aucun seuil promotionnel enregistré. L’[administration](../src/CafeDolbeau/admin/admin_promotions.py)
crée les nouvelles offres dans le régime `bonus`.

- Le [guide de déploiement](deploiement.md#diagramme-de-déploiement) détaille
  l’architecture, le [transfert du D4 vers RDS](deploiement.md#transférer-les-données-du-d4)
  et les [preuves de vérification](deploiement.md#vérification).
- Les [migrations de la V1 à la V3](migration.md) expliquent les champs
  historiques incomplets et le rattachement des transactions à la première
  succursale.
