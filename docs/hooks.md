# Hooks et fichiers protégés

L’équipe impose trois règles : l’agent consulte `.env.example` et ne lit jamais
`.env` ni ses variantes privées; une migration déjà versionnée ne se réécrit pas;
un ADR déjà versionné se complète par un nouveau document qui référence l’ancien.

## Installation sur chaque clone

Depuis la racine, avec Python 3 et Git disponibles :

```bash
git config --local core.hooksPath .githooks
```

Le fichier `.githooks/pre-commit` est versionné avec le droit d’exécution. Si
nécessaire sous Linux/macOS, rétablir ce droit avec
`chmod +x .githooks/pre-commit`. Sous Windows, utiliser Git avec son shell sh et
une commande `python3` disponible. La configuration locale Git n’est pas copiée
automatiquement lors d’un clone. Une configuration de hooks existante doit être
intégrée plutôt qu’écrasée.

Le hook compare **l’index** à `HEAD`. Il refuse toute modification, suppression,
renommage ou changement de type d’un fichier déjà présent dans
`src/CafeDolbeau/migrations/` ou `docs/adr/`, y compris `__init__.py`. Les nouveaux
fichiers restent autorisés. Au premier commit d’un dépôt neuf, la référence est
l’arbre vide. Un fichier devient protégé dès qu’il appartient à `HEAD`.

Le contrôle refuse aussi de versionner un fichier nommé `.env` ou `.env.*`, à
n’importe quelle profondeur, sauf `.env.example`. Il ne lit pas leur contenu.
Une modification non indexée d’un ancien ADR ne bloque pas un commit sans rapport;
elle reste interdite par les consignes et les protections de l’agent.

## Codex : avant les appels d’outils

La configuration `.codex/hooks.json` appelle `scripts/garde_agent.py` pour les
événements `PreToolUse`. Dans une nouvelle session locale Codex, ouvrir `/hooks`
et examiner puis approuver la définition. Les hooks non approuvés sont ignorés.
Cette approbation doit être renouvelée si Codex le demande après une modification.
Voir la [documentation officielle des hooks](https://learn.chatgpt.com/docs/hooks).

Le hook refuse les références explicites aux environnements privés dans les
commandes shell et les chemins structurés, ainsi que les liens symboliques
résolus des outils à chemin explicite. Il refuse les cibles de patch déjà
versionnées dans les migrations et ADR et certaines écritures shell courantes.
Une mention de `.env` dans le contenu d’un patch documentaire reste autorisée :
ce sont les chemins de destination du patch qui sont vérifiés.

Ce filtre n’interprète pas tout le shell ni le code des scripts exécutés. Une
lecture construite dynamiquement, un script externe ou une session interactive
peuvent échapper à son analyse. Il ne constitue pas une isolation du système de
fichiers. Les recherches et commandes doivent respecter `AGENTS.md` même si le
hook ne les bloque pas. Les messages du hook n’affichent ni arguments complets
ni contenu de fichiers privés.

## Codex : restriction du système de fichiers

Le profil `cafe-dolbeau` de `.codex/config.toml` hérite du profil `:workspace`.
Il interdit l’accès aux fichiers nommés exactement `.env` dans le dépôt et ses
sous-dossiers et rend `.env.example` accessible en lecture. Il rend aussi les
migrations et ADR existant lors de sa création accessibles en lecture seule.
Cet instantané ne s’étend pas automatiquement aux futurs fichiers; le hook
Codex, le hook Git et la CI comparent les fichiers à l’historique Git courant.
Les variantes privées comme `.env.local` sont couvertes par les consignes et le
filtre de hook, pas par les règles de permissions de cet instantané.

Charger le projet comme projet de confiance, sélectionner `cafe-dolbeau` dans
une nouvelle session et vérifier les permissions effectives avant de travailler.
Un ancien paramètre `sandbox_mode`, un argument `--sandbox` ou une politique
gérée peuvent empêcher la sélection de ce profil local. Ne pas supposer que
le fichier de configuration change les permissions d’une session déjà ouverte.
Voir la [documentation officielle des permissions](https://learn.chatgpt.com/docs/permissions).
Pour valider la restriction de lecture en conditions réelles, utiliser une copie
jetable du projet avec un faux `.env`, jamais le fichier privé du projet.

Pour les tests applicatifs lancés par l’agent, utiliser la commande de `AGENTS.md`
avec `--env-file .env.example -f docker/compose.yaml` : Compose ne doit pas charger
implicitement le fichier privé.

## Contrôle CI et vérification locale

Le workflow `.github/workflows/protection.yml` vérifie les pull requests et les
pushes avec un historique complet. Il compare le résultat de la PR à son ancêtre
commun avec la branche cible, ou le résultat d’un push à son SHA précédent. Une
nouvelle branche sans SHA précédent est comparée à l’arbre vide. Les nouvelles
migrations et nouveaux ADR d’un même ensemble de changements sont autorisés.

Configurer le contrôle **fichiers-proteges** comme obligatoire dans les règles de
la branche sur GitHub pour empêcher une fusion malgré son échec. La configuration
de branche n’est pas effectuée par ces fichiers. Les hooks locaux peuvent être
contournés par Git; la CI fournit un contrôle indépendant avant fusion, sans
empêcher un push direct si les règles de branche l’autorisent.

```bash
python3 -m unittest discover -s scripts/tests -p test_protections.py -v
python3 scripts/verifier_fichiers_proteges.py
git diff --check
git diff --cached --check
```

Les tests emploient des dépôts temporaires et des données fictives. Ils couvrent
les refus d’accès explicites, les patchs et écritures shell protégés, les
modifications/suppressions/renommages, les ajouts permis, la comparaison CI et
un vrai commit bloqué par le hook Git. Aucun véritable `.env` n’est ouvert.
