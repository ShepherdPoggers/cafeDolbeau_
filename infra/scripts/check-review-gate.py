#!/usr/bin/env python3
"""Lier l'application au paquet Terraform effectivement relu et approuvé."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

SPEC = importlib.util.spec_from_file_location('configuration', Path(__file__).with_name('configure-d5.py'))
configuration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(configuration)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def config_digest(values):
    selected = configuration.configuration(values) | {'AWS_ROLE_ARN': values['AWS_ROLE_ARN']}
    return hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()


def expected():
    return dict(repository=os.environ['GITHUB_REPOSITORY'], sha=os.environ['REVIEW_REF'],
                mode=os.environ['DEPLOY_MODE'], confirm_open=os.environ.get('CONFIRM_OPEN', 'false'),
                resume_release=os.environ.get('RESUME_RELEASE', ''))


def create(folder, values):
    metadata = expected() | dict(run_id=os.environ['GITHUB_RUN_ID'], attempt=int(os.environ['GITHUB_RUN_ATTEMPT']),
                               config_digest=config_digest(values), plan_digest=digest(folder / 'd5.tfplan'),
                               text_digest=digest(folder / 'plan.txt'))
    path = folder / 'review.json'
    path.write_text(json.dumps(metadata, sort_keys=True) + '\n')
    return digest(path)


def validate_bundle(folder, wanted, run_id, approved_digest, values=None):
    if not re.fullmatch(r'[0-9]+', str(run_id)) or not re.fullmatch(r'[a-f0-9]{64}', approved_digest):
        raise ValueError('ID du plan et empreinte approuvée requis avant application.')
    if digest(folder / 'review.json') != approved_digest:
        raise ValueError('Le paquet de plan ne correspond pas à la revue approuvée.')
    metadata = json.loads((folder / 'review.json').read_text())
    if (not re.fullmatch(r'[a-f0-9]{40}', wanted['sha']) or metadata.get('run_id') != str(run_id)
            or any(metadata.get(key) != value for key, value in wanted.items())):
        raise ValueError('Plan incompatible : dépôt, SHA, mode ou options différents de la revue.')
    if (digest(folder / 'd5.tfplan') != metadata.get('plan_digest')
            or digest(folder / 'plan.txt') != metadata.get('text_digest')):
        raise ValueError('Plan sauvegardé ou texte de revue altéré.')
    if values is not None and config_digest(values) != metadata.get('config_digest'):
        raise ValueError('Configuration production modifiée depuis le plan; refaire le plan et sa revue.')
    return metadata


def verify_run(run, metadata):
    if (str(run.get('id')) != metadata['run_id'] or run.get('run_attempt') != metadata['attempt']
            or run.get('status') != 'completed' or run.get('conclusion') != 'success'
            or run.get('event') != 'workflow_dispatch' or run.get('head_branch') != 'main'
            or run.get('path') != '.github/workflows/deploy.yml'
            or run.get('repository', {}).get('full_name') != metadata['repository']):
        raise ValueError('Le plan doit provenir d’une exécution réussie et inchangée du workflow de ce dépôt.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('create', 'verify'))
    parser.add_argument('--folder', type=Path, default=Path('.deploy'))
    args = parser.parse_args()
    values = json.loads(os.environ['D5_CONFIG_JSON']) if 'D5_CONFIG_JSON' in os.environ else None
    if args.action == 'create':
        print('Empreinte de revue : ' + create(args.folder, values))
        return
    metadata = validate_bundle(args.folder, expected(), os.environ.get('PLAN_RUN_ID', ''),
                               os.environ.get('APPROVED_DIGEST', ''), values)
    request = Request(f'https://api.github.com/repos/{metadata["repository"]}/actions/runs/{metadata["run_id"]}',
                      headers={'Authorization': f'Bearer {os.environ["GH_TOKEN"]}',
                               'Accept': 'application/vnd.github+json'})
    with urlopen(request, timeout=20) as response:
        verify_run(json.load(response), metadata)
    if 'GITHUB_OUTPUT' in os.environ:
        with Path(os.environ['GITHUB_OUTPUT']).open('a') as stream:
            stream.write('sha=' + metadata['sha'] + '\n')
    print('Plan approuvé vérifié : ' + metadata['run_id'] + ' / ' + metadata['plan_digest'])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        raise SystemExit('Revue du plan refusée : ' + str(error)) from None
