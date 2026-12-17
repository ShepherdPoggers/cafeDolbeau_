#!/usr/bin/env python3
"""Vérifier les chemins Git, sans ouvrir les fichiers d’environnement."""
import argparse
from pathlib import PurePosixPath
import subprocess
import sys


def environnement_prive(path):
    name = PurePosixPath(path).name
    return name == '.env' or (name.startswith('.env.') and name != '.env.example')


def historique_protege(path):
    return path.startswith(('src/CafeDolbeau/migrations/', 'docs/adr/'))


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd, input=b'')


def fichiers_versionnes(base, cwd=None):
    return set(git('ls-tree', '-r', '--name-only', '-z', base, cwd=cwd)
               .decode('utf-8', 'surrogateescape').rstrip('\0').split('\0')) - {''}


def violations(base, revision=None, cwd=None):
    """Comparer l’index (hook) ou une révision (CI) à une référence Git."""
    previous = fichiers_versionnes(base, cwd)
    target = [revision] if revision else ['--cached']
    changed = git('diff', '--no-ext-diff', '--no-renames', '--name-only', '-z',
                  base, *target, '--', cwd=cwd)
    paths = set(changed.decode('utf-8', 'surrogateescape').rstrip('\0').split('\0')) - {''}
    # Examiner aussi les secrets inchangés déjà présents dans la cible.
    current = (fichiers_versionnes(revision, cwd) if revision else
               set(git('ls-files', '-z', cwd=cwd).decode('utf-8', 'surrogateescape')
                   .rstrip('\0').split('\0')))
    return sorted({path for path in paths if path in previous and historique_protege(path)}
                  | {path for path in current if environnement_prive(path)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='HEAD')
    parser.add_argument('--revision', help='Sans cette option, vérifier l’index Git.')
    args = parser.parse_args()
    try:
        base = args.base
        if base == 'HEAD' and subprocess.run(
                ['git', 'rev-parse', '--verify', 'HEAD'], capture_output=True).returncode:
            base = git('hash-object', '-t', 'tree', '--stdin').decode().strip()
        blocked = violations(base, args.revision)
    except subprocess.CalledProcessError:
        print('Vérification impossible : référence Git indisponible.', file=sys.stderr)
        return 1
    if blocked:
        print('Refus : environnement privé ou historique immuable :', file=sys.stderr)
        for path in blocked:
            print(f'  {path}', file=sys.stderr)
        print('Ajouter une nouvelle migration ou un nouvel ADR; utiliser .env.example.',
              file=sys.stderr)
        return 1
    print('Fichiers protégés : vérification réussie.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
