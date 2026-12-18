#!/usr/bin/env python3
"""Assembler une configuration D5 commune, sans lire d'environnement privé."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def value(text):
    if any(c in text for c in '\r\n\0'):
        raise ValueError('Valeur multiligne interdite (contenu masqué).')
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"').replace('$', '$$') + '"'


def prepare(folder=Path('.deploy/d5')):
    values = {key: os.environ.get(key, '') for key in (
        'SECRET_KEY', 'POSTGRES_PASSWORD', 'PUBLIC_DOMAIN', 'IMAGE_TAG', 'POSTGRES_HOST')}
    values['D5_MAINTENANCE'] = '1' if os.environ.get('DEPLOY_MODE') in ('cutover', 'fresh') else '0'
    if len(values['SECRET_KEY']) < 32:
        raise ValueError('SECRET_KEY GitHub requis (32 caractères minimum).')
    if not re.fullmatch(r'[A-Za-z0-9_+=.!-]{32,128}', values['POSTGRES_PASSWORD']):
        raise ValueError('POSTGRES_PASSWORD : 32 à 128 caractères parmi lettres, chiffres, _+=.!- .')
    if not re.fullmatch(r'[a-f0-9]{40}', values['IMAGE_TAG']):
        raise ValueError('IMAGE_TAG doit être un SHA Git complet.')
    for name in ('PUBLIC_DOMAIN', 'POSTGRES_HOST'):
        if not re.fullmatch(r'[a-z0-9][a-z0-9.-]+\.[a-z0-9-]+', values[name]):
            raise ValueError(f'{name} doit être un nom DNS.')
    content = ''.join(f'{key}={value(text)}\n' for key, text in values.items())
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / 'runtime.conf'
    path.write_text(content)
    path.chmod(0o600)
    for source, target in (
        ('docker/compose.d5.yaml', 'compose.yaml'),
        ('infra/scripts/deploy-d5.sh', 'deploy-d5.sh'),
        ('infra/scripts/cutover-d5.sh', 'cutover-d5.sh'),
        ('infra/scripts/evidence-counts.psql', 'evidence-counts.psql'),
        ('docker/compose.d5-source.yaml', 'source.yaml'),
    ):
        shutil.copyfile(source, folder / target)
    # Ne jamais produire la configuration interpolée dans les journaux.
    environment = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'DOCKER_CONFIG')}
    result = subprocess.run(['docker', 'compose', '--env-file', str(path), '-f',
                             str(folder / 'compose.yaml'), 'config', '--format', 'json'],
                            env=environment, capture_output=True, text=True)
    if result.returncode:
        raise ValueError('Configuration D5 invalide (détails masqués).')
    config = json.loads(result.stdout)
    for name in ('SECRET_KEY', 'POSTGRES_PASSWORD'):
        if config['services']['app']['environment'][name] != values[name].replace('$', '$$'):
            raise ValueError('Interpolation des secrets altérée (contenu masqué).')
    if any('build' in service for service in config['services'].values()):
        raise ValueError('Build interdit sur EC2.')


def main():
    try:
        prepare()
    except (ValueError, KeyError):
        raise SystemExit('Préparation D5 refusée : vérifier les variables et secrets GitHub.') from None


if __name__ == '__main__':
    main()
