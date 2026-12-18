# ADR-0021 — Deux EC2, ALB et RDS

- **Statut :** Décisions humaines confirmées; implémentation à revoir
- **Date :** 2026-12-18
- **Demande concernée :** §5.4 (B1 à B10)

## Besoins et décisions humaines

L'équipe a demandé l'implémentation du plan D5 §4 dans le dépôt, sans action
réelle sur AWS. Elle confirme la publication de la correction du D4, choisit
Cloudflare en proxy devant l'ALB, des EC2 en sous-réseaux publics filtrés,
les secrets GitHub communs et une maintenance pendant le transfert final.

Le déploiement conserve l'EC2 D4 et son disque, ajoute une EC2 dans une autre
zone et transfère PostgreSQL vers RDS privé Single-AZ. Le type cible est
t3.micro pour les deux EC2, db.t3.micro pour RDS, sous réserve des vérifications
de disponibilité et d'admissibilité du compte avant application.

Les images sont construites une fois par SHA. Une étape centralisée applique
les migrations sous verrou PostgreSQL avant la mise à jour successive des
instances, avec drainage et contrôles de santé. Les sessions restent en base,
la clé Django et la configuration sont communes. HTTPS se termine sur l'ALB
avec ACM; Cloudflare utilise Full (strict). SSH est fermé après bascule.

## Décisions remplacées et options écartées

Ce document remplace pour D5 le tunnel et Certbot de l'ADR-0017 et précise les
ADR-0013 (images), 0014 (IP), 0015 (migrations) et 0016 (sauvegardes).
Les fichiers historiques restent inchangés pour expliquer le D4.

- Cloudflare Load Balancing seul : ne répond pas à l'ALB explicitement demandé.
- EC2 privées avec NAT : coût et remplacement de l'EC2 existante évités.
- Secrets Manager : l'équipe conserve les secrets GitHub.
- Migration à chaque démarrage : concurrence entre deux serveurs évitée.
- Bascule sans interruption : l'équipe accepte une maintenance pour figer les écritures.
- Auto Scaling, Multi-AZ RDS et répliques : hors périmètre.

## Conséquences et validation

Les modes préparation, bascule et déploiement courant sont distincts. La base
D4 et ses volumes sont conservés, arrêtés après comparaison des soldes. Après
réouverture des écritures sur RDS, revenir à la base D4 exige un transfert des
nouvelles écritures. Les sauvegardes RDS ont une rétention de sept jours; le
test de restauration utilise une nouvelle instance privée. Sa suppression
exige une validation distincte du périmètre et de la conservation des preuves.

L'ALB, les IP publiques et RDS peuvent être facturés; admissibilité ne signifie
pas gratuité de toute l'architecture. Le service doit rester disponible au
moins jusqu'au 22 décembre 2026. Revue humaine du diff, transfert réel,
restauration et démonstration de panne : à réaliser, pas encore attestés.
