#!/usr/bin/env python3
"""Contrôles AWS en lecture seule avant le plan D5."""
import json
import os
import re
from pathlib import Path
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def check_public_health(domain):
    request = Request(f'https://{domain}/healthz', headers={
        'Cache-Control': 'no-cache', 'Accept': 'application/json',
        'User-Agent': 'CafeDolbeau-Deployment/1.0',
    })
    try:
        with urlopen(request, timeout=10) as response:
            if response.status != 200 or not response.headers.get('X-Cafe-Release'):
                raise RuntimeError('Le domaine public ne dessert pas le contrôle D5.')
    except HTTPError as error:
        # Ne jamais afficher le corps (page de défi ou données privées).
        headers = error.headers or {}
        ray = headers.get('CF-Ray', '')
        reference = f' CF-Ray={ray}.' if re.fullmatch(r'[A-Fa-f0-9]+-[A-Za-z]{3}', ray) else ''
        challenge = headers.get('CF-Mitigated', '').lower() == 'challenge'
        hint = ' Défi Cloudflare détecté.' if challenge else ''
        if error.code == 403:
            hint += ' Vérifier les événements de sécurité Cloudflare pour /healthz; origine du refus à confirmer.'
        raise RuntimeError(f'Contrôle public /healthz refusé : HTTP {error.code}.{reference}{hint} '
                           'Réouverture interrompue; une réponse 200 reste obligatoire.') from None
    except URLError:
        raise RuntimeError('Contrôle public /healthz inaccessible : vérifier DNS, TLS et réseau du runner. '
                           'Réouverture interrompue.') from None


def aws(*args):
    result = subprocess.run(['aws', *args, '--output', 'json'], capture_output=True, text=True)
    if result.returncode:
        # Conserver seulement le code AWS, jamais les identifiants ni le message
        # arbitraire complet renvoyé par une commande.
        match = re.search(r'An error occurred \(([A-Za-z0-9_.-]+)\)', result.stderr or '')
        code = match.group(1) if match else 'ErreurCLI'
        hint = ''
        if code in ('AccessDenied', 'AccessDeniedException', 'UnauthorizedOperation'):
            hint = (' Vérifier les permissions du rôle GitHub et la mise à jour du bootstrap D5 '
                    'après revue; ne pas modifier les protections du plan.')
        elif code in ('ExpiredToken', 'ExpiredTokenException', 'InvalidClientTokenId'):
            hint = ' La session AWS du job doit être renouvelée.'
        raise RuntimeError(f'Contrôle AWS impossible : {args[0]} {args[1]} ({code}).{hint}')
    return json.loads(result.stdout)


def managed_resources(module):
    return ([item for item in module.get('resources', []) if item.get('mode') == 'managed']
            + [item for child in module.get('child_modules', []) for item in managed_resources(child)])


def check_state(mode, previous, state):
    phase = previous.get('deployment_phase', {}).get('value', 'prepare')
    if mode == 'fresh_prepare':
        resources = managed_resources(state.get('values', {}).get('root_module', {}))
        if (previous or resources) and phase != 'fresh_prepare':
            raise RuntimeError('Installation neuve refusée : état existant hors du parcours fresh_prepare.')
    elif not previous.get('instance_id'):
        raise RuntimeError('État Terraform D4 existant requis; ne pas recréer le serveur source.')
    if mode == 'fresh' and phase != 'fresh_prepare':
        raise RuntimeError('Initialisation neuve réservée à une préparation fresh_prepare terminée.')
    if mode == 'prepare' and phase != 'prepare':
        raise RuntimeError('Retour en préparation refusé après bascule.')
    if mode == 'recover' and phase != 'rolling':
        raise RuntimeError('Récupération réservée à une V5 déjà ouverte sur RDS (phase rolling).')
    return phase


def main():
    mode = os.environ['DEPLOY_MODE']
    previous = json.loads(Path('.deploy/before.json').read_text())
    state = json.loads(Path('.deploy/state-before.json').read_text())
    phase = check_state(mode, previous, state)
    resume = os.environ.get('RESUME_RELEASE', '')
    if resume and (mode != 'cutover' or not re.fullmatch(r'[a-f0-9]{40}-[0-9]+-[0-9]+', resume)):
        raise RuntimeError('Reprise de bascule invalide.')
    if mode == 'cutover' and (phase not in ('prepare', 'cutover') or (phase != 'prepare' and not resume)):
        raise RuntimeError('Bascule déjà engagée : suivre la procédure de récupération.')
    if mode not in ('prepare', 'fresh_prepare'):
        if not previous.get('rds_host'):
            raise RuntimeError('Exécuter et vérifier la préparation avant la bascule.')
        if os.environ.get('TF_VAR_certificate_ready') != 'true':
            raise RuntimeError('Le certificat ACM doit être validé avant la bascule.')
        certificate = aws('acm', 'describe-certificate', '--certificate-arn', previous['certificate_arn']['value'])
        if certificate['Certificate']['Status'] != 'ISSUED':
            raise RuntimeError('Le certificat ACM n’est pas encore émis; D4 doit rester en service.')
    types = aws('ec2', 'describe-instance-types', '--instance-types', 't3.micro')['InstanceTypes']
    if not types or not types[0].get('FreeTierEligible'):
        raise RuntimeError('t3.micro non marqué admissible : décision humaine nécessaire.')
    version = os.environ['TF_VAR_rds_engine_version']
    versions = aws('rds', 'describe-db-engine-versions', '--engine', 'postgres', '--engine-version', version)
    if not versions.get('DBEngineVersions'):
        raise RuntimeError('Version PostgreSQL 17 choisie indisponible.')
    options = aws('rds', 'describe-orderable-db-instance-options', '--engine', 'postgres',
                  '--engine-version', version, '--db-instance-class', 'db.t3.micro')
    if not options.get('OrderableDBInstanceOptions'):
        raise RuntimeError('db.t3.micro indisponible pour cette version.')
    if mode == 'recover':
        databases = aws('rds', 'describe-db-instances', '--db-instance-identifier',
                        'cafedolbeau-production')['DBInstances']
        if (len(databases) != 1 or databases[0]['DBInstanceStatus'] != 'available'
                or databases[0]['Endpoint']['Address'] != previous['rds_host']['value']
                or databases[0].get('BackupRetentionPeriod', 0) < 1):
            raise RuntimeError('Récupération refusée : RDS existant disponible et sauvegardes automatiques requis.')
    if mode == 'rolling':
        if phase not in ('cutover', 'fresh', 'rolling'):
            raise RuntimeError('Une bascule initiale est requise avant rolling.')
        domain = os.environ['PUBLIC_DOMAIN']
        check_public_health(domain)
        group = previous['target_group_arn']['value']
        targets = aws('elbv2', 'describe-target-health', '--target-group-arn', group)
        if sum(t['TargetHealth']['State'] == 'healthy' for t in targets['TargetHealthDescriptions']) != 2:
            raise RuntimeError('Deux cibles saines sont requises.')
        if phase in ('cutover', 'fresh') and os.environ.get('CONFIRM_OPEN') != 'true':
            raise RuntimeError('Confirmer explicitement la réouverture des écritures.')
    print('Précontrôles AWS réussis; la gratuité dépend aussi du compte et des crédits.')


if __name__ == '__main__':
    main()
