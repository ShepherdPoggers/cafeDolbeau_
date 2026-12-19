# Rétrospective du D4

*Nous avons reconstitué ce bilan après avoir commencé le D5.*

## Ce qui nous a servi

Au D4, une carte achetée dans un café pouvait déjà servir dans l’autre.
On a aussi réutilisé les rôles et les rapports par succursale de la V3
pour permettre au gérant de choisir une promotion locale et d’en suivre
le coût.

## Notre principale limite

On avait tenu pour acquis qu’il n’y aurait qu’un serveur. Nginx, Django
et PostgreSQL tournaient sur la même EC2. Le disque conservait les données
quand on remplaçait un conteneur, mais une panne de la machine arrêtait
les deux caisses.

Dupliquer la pile du D4 aurait créé deux bases et lancé les migrations
deux fois. Il fallait partager la base, les sessions et la clé Django,
appliquer les migrations une seule fois et servir les mêmes fichiers
statiques sur les deux machines. RDS reste un point de panne commun.

## Ce qu’on ferait autrement

Dès la V3, on aurait dû séparer l’attribution des étampes du suivi des
bonus. Chaque promotion avait son propre seuil et sa propre réserve.
Pour intégrer les étampes doubles du mardi à la carte commune sans
modifier les anciens soldes, on a conservé le régime historique.
Enregistrer les bonus et le seuil à l’achat permet aussi de garder
les rapports cohérents si le seuil change.

On testerait plus tôt une panne en pleine commande. L’employé reste-t-il
connecté et retrouve-t-il le bon solde à l’autre caisse ? On comparerait
aussi les soldes avec `balances` avant et après une restauration.
