# Consignes de l’agent — Café Dolbeau

## À chaque session

Relire ce fichier avant toute modification. Lire la demande de l’équipe, les
sections pertinentes de `docs/conception.md` et les décisions dans `docs/adr/`.
Consulter `README.md` pour les commandes et `AI-USAGE.md`, section « Devoir 5 »,
pour le journal de collaboration. Examiner l’état Git et préserver le travail
déjà présent.

Si les besoins, les ADR et le code se contredisent, exposer le désaccord à
l’équipe. Ne jamais trancher seul une zone grise ou inventer une règle métier.
Consigner la question et la décision humaine avant l’implémentation concernée.

Rédiger un ADR distinct pour chaque demande numérotée du devoir. Indiquer la
demande concernée et ses décisions, options écartées et conséquences. Ne pas
regrouper plusieurs demandes dans un nouvel ADR; les relier si nécessaire.

## Organisation et règles métier

- Les opérations métier vivent dans `src/CafeDolbeau/services.py`, les accès
  dans `src/CafeDolbeau/permissions.py`, les promotions dans
  `src/CafeDolbeau/promotions.py` et les calculs et exports de rapports dans
  `src/CafeDolbeau/rapports.py`. Les vues et formulaires doivent utiliser ces
  responsabilités plutôt que dupliquer leurs règles.
- Les soldes et la fidélité d’un client sont communs au réseau. Ne pas créer
  de solde indépendant par succursale.
- Vérifier les permissions et les affectations côté serveur pour la succursale
  demandée; une URL ou un bouton masqué ne constitue pas une autorisation.
  Préserver les différences entre Barista, Gérant et Propriétaire décrites dans
  les ADR et les tests.
- Préserver les transactions atomiques, les verrouillages et les invariants des
  compteurs lors des achats, consommations, fusions et annulations. Ne pas
  permettre de soldes négatifs en contournant les contrôles existants.
- Une annulation doit conserver la trace de l’opération et de son auteur.
  Respecter les règles documentées de compensation, sans effacer l’historique.

## Interdictions

- Ne jamais lire, ouvrir, copier ou afficher `.env`, y compris via une commande,
  un script, un lien symbolique ou un outil connecté. Consulter uniquement
  `.env.example` pour comprendre la configuration; ne pas ouvrir non plus les
  variantes privées comme `.env.local`. Éviter les recherches récursives dans les
  fichiers ignorés et les commandes qui chargent automatiquement `.env`.
- Ne jamais versionner de secrets ni afficher leur contenu dans les journaux.
  Ne pas copier `.env`, les identifiants locaux ou les sauvegardes dans le dépôt.
  Documenter les variables avec des valeurs fictives dans `.env.example`.
- Ne jamais modifier, supprimer ou renommer une migration déjà versionnée,
  même pour corriger son style. Faire évoluer le schéma par une nouvelle
  migration et vérifier la conservation des données.
- Ne jamais modifier, supprimer ou renommer un ADR déjà versionné. Documenter
  une décision nouvelle ou remplacée dans un nouvel ADR qui référence l’ancien.
- Ne jamais supprimer des données ou des volumes pour résoudre une erreur.
  Ne pas lancer `docker compose down -v`, purger une base ou écraser une
  sauvegarde. Une opération destructive demandée exige un périmètre et une
  procédure de sauvegarde/restauration explicitement validés par l’équipe.
- Ne jamais modifier les règles métier ou affaiblir un test pour obtenir un
  résultat vert sans décision explicite de l’équipe sur le changement attendu.
- Ne pas contourner la protection du plan Terraform dans
  `infra/scripts/check-plan.py` pour faire passer un déploiement refusé.

## Méthode et validation

Pour chaque changement du Devoir 5, suivre : besoins → questions → décisions
humaines → plan → implémentation → revue humaine du diff → corrections →
nouvelle vérification. Mettre à jour le journal sans inventer de décision,
de refus, de résultat de test ou de revue humaine.

Depuis la racine, pour un changement applicatif :

```bash
docker compose --env-file .env.example -f docker/compose.yaml --profile test run --build --rm tests
```

Cette commande utilise le PostgreSQL de test et lance les tests Django de
`src/CafeDolbeau/test/` ainsi que tous les tests JavaScript de
`src/CafeDolbeau/tests_js/`, via `docker/test.sh`. Ajouter des tests ciblés pour
les comportements modifiés, notamment les refus d’accès et la cohérence des
soldes. Ne pas utiliser la base de production pour les tests.
L’option `--env-file` explicite empêche Compose de charger le `.env` privé.

Pour un changement d’infrastructure, exécuter les vérifications pertinentes du
workflow `.github/workflows/deploy.yml` (tests dans `infra/tests/`, validations
Terraform ou syntaxe shell selon les fichiers touchés). La protection du plan
peut être vérifiée seule, sans AWS ni déploiement :

```bash
python3 -m unittest discover -s infra/tests -p test_pipeline.py -k PlanProtectionTests -v
```

Pour un changement uniquement documentaire, vérifier les chemins, les commandes
par rapport aux scripts et le diff; ne pas lancer la suite applicative sans
raison. Terminer par `git diff --check` et, si des fichiers sont indexés,
`git diff --cached --check`.

Le compte rendu doit préciser ce qui a changé, pourquoi, les commandes réellement
exécutées, leurs résultats et les limites restantes. Une revue par l’agent ne
remplace jamais la revue humaine demandée par le cours.

## Hooks de protection

Consulter [docs/hooks.md](docs/hooks.md) pour l’activation et les limites des
hooks Codex, du profil de permissions et du hook Git. Ne pas désactiver ces
protections, utiliser `--no-verify` ou demander une escalade pour les contourner.
Les nouveaux fichiers sont autorisés; les migrations et ADR présents dans la
référence Git de comparaison sont immuables. Vérifier les protections avec :

```bash
python3 -m unittest discover -s scripts/tests -p test_protections.py -v
python3 scripts/verifier_fichiers_proteges.py
```
