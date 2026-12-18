#!/usr/bin/env python3
"""Charger les variables de production une fois l'environnement GitHub actif."""
import json
import os
from pathlib import Path
import uuid


def configuration(values):
    for name in ('AWS_ROLE_ARN', 'TF_STATE_BUCKET', 'PUBLIC_DOMAIN', 'SSH_ALLOWED_CIDRS', 'RDS_ENGINE_VERSION'):
        if not values.get(name, '').strip():
            raise ValueError(f'Variable production manquante : {name}.')
    if not (values.get('SSH_PUBLIC_KEY', '').strip() or values.get('SSH_PUBLIC_KEYS', '').strip()):
        raise ValueError('Conserver SSH_PUBLIC_KEY ou SSH_PUBLIC_KEYS de production.')
    region = values.get('AWS_REGION') or 'us-east-2'
    return {
        'AWS_REGION': region,
        'AWS_DEFAULT_REGION': region,
        'TF_VAR_region': region,
        'TF_STATE_BUCKET': values['TF_STATE_BUCKET'],
        'TF_VAR_ssh_allowed_cidrs': values['SSH_ALLOWED_CIDRS'],
        'TF_VAR_ssh_public_key': values.get('SSH_PUBLIC_KEY', ''),
        'TF_VAR_ssh_public_keys': values.get('SSH_PUBLIC_KEYS') or '[]',
        'PUBLIC_DOMAIN': values['PUBLIC_DOMAIN'],
        'TF_VAR_public_domain': values['PUBLIC_DOMAIN'],
        'TF_VAR_certificate_ready': values.get('ACM_READY') or 'false',
        'TF_VAR_rds_engine_version': values['RDS_ENGINE_VERSION'],
        'TF_VAR_rds_password_version': values.get('RDS_PASSWORD_VERSION') or '1',
    }


def main():
    try:
        values = json.loads(os.environ['D5_CONFIG_JSON'])
        if not isinstance(values, dict) or any(not isinstance(v, str) for v in values.values()):
            raise ValueError('Configuration GitHub invalide.')
        output = configuration(values)
    except (KeyError, ValueError):
        raise SystemExit('Vérifier les variables de production, dont RDS_ENGINE_VERSION.') from None
    # Le format multiligne conserve notamment les listes JSON de clés publiques.
    with Path(os.environ['GITHUB_ENV']).open('a') as stream:
        for name, value in output.items():
            delimiter = uuid.uuid4().hex
            while delimiter in value.splitlines():
                delimiter = uuid.uuid4().hex
            stream.write(f'{name}<<{delimiter}\n{value}\n{delimiter}\n')


if __name__ == '__main__':
    main()
