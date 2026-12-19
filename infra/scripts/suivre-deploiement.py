#!/usr/bin/env python3
"""Suivre un déploiement GitHub Actions puis afficher son résumé dans le terminal."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
PREFIXES = ('Version : ', 'EC2 : ', 'DNS public EC2 : ', 'Application : ',
            'Mode : ', 'ALB : ', 'RDS privé : ', 'Validation ACM ', 'Maintenance conservée ',
            'Santé HTTP : ', 'Transfert PostgreSQL depuis votre ordinateur ',
            'python3 infra/scripts/transferer-postgres.py ')


def summary_lines(log):
    """Extraire seulement les sorties du résumé, sans les commandes ni autres logs."""
    lines = []
    for line in log.splitlines():
        fields = line.split('\t', 2)
        if len(fields) != 3 or not (fields[1].startswith('DNS EC2 : ')
                                   or fields[1] == 'Résumé et preuves restantes'):
            continue
        content = re.sub(r'^\S+Z\s+', '', fields[2])
        if content.startswith(PREFIXES):
            lines.append(content)
    return lines


def configured_repo():
    """Utiliser le dépôt exporté ou le choix GitHub CLI, sans lire de fichier privé."""
    value = os.environ.get('GH_REPO', '').strip() or os.environ.get('CAFE_REPO', '').strip()
    if value and not re.fullmatch(r'(?:[\w.-]+/)?[\w.-]+/[\w.-]+', value):
        raise ValueError('GH_REPO doit contenir PROPRIETAIRE/DEPOT (hôte facultatif).')
    return value or None


def gh(*args, **kwargs):
    command = ['gh', *args]
    repository = configured_repo()
    if repository:
        command += ['--repo', repository]
    # Reprendre uniquement les lectures : un dispatch ne doit jamais être doublé.
    delays = (3, 6, 12) if args[:2] in (('run', 'list'), ('run', 'view')) else ()
    for attempt in range(len(delays) + 1):
        try:
            return subprocess.run(command, cwd=ROOT, **kwargs)
        except subprocess.CalledProcessError as error:
            diagnostic = f'{error.stderr or ""}\n{error.stdout or ""}'
            if attempt == len(delays) or not re.search(r'HTTP\s+5\d\d\b', diagnostic):
                raise
            delay = delays[attempt]
            print(f'Erreur temporaire GitHub ; nouvelle lecture dans {delay} secondes…', flush=True)
            time.sleep(delay)


def launch(ref, *, mode=None, apply=False, confirm_open=False, resume_release=None,
           plan_run_id=None, approved_digest=None):
    # Le titre unique évite de suivre le déploiement déclenché par un autre utilisateur.
    token = uuid.uuid4().hex
    title = f'Déployer sur EC2 · {ref} · {token}'
    options = []
    if mode is not None:
        options += ['-f', f'mode={mode}']
    if apply:
        if not plan_run_id or not approved_digest:
            raise ValueError('Application réservée à un plan relu : ID et empreinte approuvée requis.')
        options += ['-f', 'apply=true']
        options += ['-f', f'plan_run_id={plan_run_id}', '-f', f'approved_digest={approved_digest}']
    if confirm_open:
        options += ['-f', 'confirm_open=true']
    if resume_release:
        options += ['-f', f'resume_release={resume_release}']
    gh('workflow', 'run', 'deploy.yml', '--ref', 'main', '-f', f'ref={ref}',
       '-f', f'suivi_id={token}', *options, check=True, capture_output=True, text=True)
    print(f'Déploiement demandé pour {ref}. Recherche de son exécution…', flush=True)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        result = gh('run', 'list', '--workflow', 'deploy.yml', '--branch', 'main',
                    '--event', 'workflow_dispatch', '--limit', '50',
                    '--json', 'databaseId,displayTitle', capture_output=True,
                    text=True, check=True)
        for run in json.loads(result.stdout):
            if run['displayTitle'] == title:
                return run['databaseId']
        time.sleep(2)
    raise SystemExit('Pipeline déclenché, mais son ID reste introuvable après 120 secondes. '
                     f'Consultez gh run list avant de relancer. Identifiant de suivi : {token}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_id', nargs='?', type=int,
                        help='ID GitHub Actions ; par défaut, le dernier déploiement de main.')
    parser.add_argument('--lancer', action='store_true',
                        help='Déclencher un nouveau déploiement puis suivre cette exécution.')
    parser.add_argument('--ref', help='Branche, tag ou SHA à déployer avec --lancer (défaut : main).')
    parser.add_argument('--mode', choices=('prepare', 'cutover', 'rolling', 'fresh_prepare', 'fresh', 'recover'))
    parser.add_argument('--apply', action='store_true', help='Application après revue humaine du plan.')
    parser.add_argument('--plan-run-id', type=int, help='Exécution réussie du plan relu.')
    parser.add_argument('--approved-digest', help='Empreinte review.json du paquet relu.')
    parser.add_argument('--confirm-open', action='store_true')
    parser.add_argument('--resume-release', help='Identifiant de reprise de bascule déjà transférée.')
    args = parser.parse_args(argv)
    if args.lancer and args.run_id is not None:
        parser.error('--lancer ne peut pas être combiné avec un ID existant.')
    if args.ref is not None and not args.lancer:
        parser.error('--ref nécessite --lancer.')
    if (args.mode or args.apply or args.confirm_open or args.resume_release or args.plan_run_id or args.approved_digest) and not args.lancer:
        parser.error('Les options de déploiement nécessitent --lancer.')
    if args.confirm_open and args.mode != 'rolling':
        parser.error('--confirm-open nécessite --mode rolling.')
    if args.resume_release and args.mode != 'cutover':
        parser.error('--resume-release nécessite --mode cutover.')
    if args.apply and (not args.plan_run_id or not args.approved_digest):
        parser.error('--apply exige --plan-run-id et --approved-digest après revue.')
    repository = configured_repo()
    if repository:
        print(f'Dépôt GitHub : {repository}', flush=True)
    run_id = args.run_id
    if args.lancer:
        options = {}
        if args.mode or args.apply or args.confirm_open or args.resume_release:
            options = dict(mode=args.mode, apply=args.apply, confirm_open=args.confirm_open,
                           resume_release=args.resume_release, plan_run_id=args.plan_run_id,
                           approved_digest=args.approved_digest)
        run_id = launch(args.ref or 'main', **options)
    if run_id is None:
        result = gh('run', 'list', '--workflow', 'deploy.yml', '--branch', 'main',
                    '--limit', '1', '--json', 'databaseId', capture_output=True,
                    text=True, check=True)
        runs = json.loads(result.stdout)
        if not runs:
            raise SystemExit('Aucun déploiement de main trouvé.')
        run_id = runs[0]['databaseId']
    resume = f'python3 infra/scripts/suivre-deploiement.py {run_id}'
    print(f'Exécution GitHub : {run_id}. Pour reprendre le suivi : {resume}', flush=True)
    watched = gh('run', 'watch', str(run_id), '--exit-status')
    try:
        result = gh('run', 'view', str(run_id), '--log', capture_output=True,
                    text=True, errors='replace', check=True)
    except subprocess.CalledProcessError as error:
        raise SystemExit('Impossible de récupérer les journaux GitHub. '
                         'Cela ne permet pas de conclure que le déploiement a échoué. '
                         f'Reprendre le suivi sans nouveau déploiement : {resume}') from error
    lines = summary_lines(result.stdout)
    if lines:
        print('\nRésumé du déploiement\n', flush=True)
        print('\n\n'.join(lines), flush=True)
    else:
        print('\nAucun résumé disponible pour cette exécution.', flush=True)
    if watched.returncode:
        diagnostic = ['gh', 'run', 'view', str(run_id), '--log-failed']
        if repository:
            diagnostic += ['--repo', repository]
        print(f'Consulter les erreurs : {shlex.join(diagnostic)}', flush=True)
    return watched.returncode


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise SystemExit(f'Erreur de déploiement ou de suivi : {error}') from None
