#!/usr/bin/env python3
"""Restaurer RDS à un instant donné dans une nouvelle instance privée."""
import argparse
from datetime import datetime, timezone
import json
import re
import subprocess
import time

SOURCE = 'cafedolbeau-production'


class AwsError(RuntimeError):
    def __init__(self, service, operation, code):
        self.code = code
        super().__init__(f'AWS {service} {operation} ({code}). Vérifier la cible avant toute nouvelle demande.')


def aws(region, *arguments):
    result = subprocess.run(['aws', '--region', region, '--no-cli-pager', *arguments, '--output', 'json'],
                            capture_output=True, text=True)
    if result.returncode:
        match = re.search(r'An error occurred \(([A-Za-z0-9_.-]+)\)', result.stderr or '')
        raise AwsError(*arguments[:2], match.group(1) if match else 'erreur CLI')
    return json.loads(result.stdout or '{}')


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
            raise ValueError()
        return parsed.astimezone(timezone.utc)
    except (ValueError, AttributeError):
        raise ValueError('Instant UTC requis, par exemple 2026-12-19T15:30:00Z.') from None


def instance(region, name):
    return aws(region, 'rds', 'describe-db-instances', '--db-instance-identifier', name)['DBInstances'][0]


def check_account(region, account):
    if not re.fullmatch(r'\d{12}', account):
        raise ValueError('Compte AWS attendu : 12 chiffres.')
    actual = aws(region, 'sts', 'get-caller-identity')['Account']
    if actual != account:
        raise ValueError('Le compte AWS actif ne correspond pas au compte demandé.')


def backup_for(region, source_id, status):
    backups = aws(region, 'rds', 'describe-db-instance-automated-backups',
                  '--dbi-resource-id', source_id)['DBInstanceAutomatedBackups']
    matching = [b for b in backups if b.get('DbiResourceId') == source_id and b.get('Status') == status]
    if len(matching) != 1:
        raise ValueError('Une sauvegarde unique correspondant à la source est requise.')
    return matching[0]


def source_configuration(db, backup, instant):
    if (db.get('DBInstanceIdentifier') != SOURCE or db.get('Engine') != 'postgres'
            or db.get('PubliclyAccessible') is not False or db.get('StorageEncrypted') is not True
            or db.get('BackupRetentionPeriod', 0) < 1):
        raise ValueError('Source RDS incompatible, publique, non chiffrée ou sans sauvegarde automatique.')
    if backup.get('DbiResourceId') != db.get('DbiResourceId') or backup.get('Status') != 'active':
        raise ValueError('Sauvegarde active de la source introuvable.')
    if instant is not None:
        check_window(backup, instant)
    subnet = db['DBSubnetGroup']['DBSubnetGroupName']
    groups = [group['VpcSecurityGroupId'] for group in db['VpcSecurityGroups'] if group['Status'] == 'active']
    if subnet != 'cafedolbeau' or not groups:
        raise ValueError('Sous-réseau ou groupes de sécurité RDS attendus introuvables.')
    return subnet, groups


def check_window(backup, instant):
    window = backup.get('RestoreWindow', {})
    earliest = timestamp(window.get('EarliestTime'))
    latest = timestamp(window.get('LatestTime'))
    if not earliest <= instant < latest:
        raise ValueError(f'Instant hors fenêtre de restauration : {earliest.isoformat()} à {latest.isoformat()}.')


def retained_configuration(region, source_id, security_group, backup, instant):
    if (backup.get('DbiResourceId') != source_id or backup.get('DBInstanceIdentifier') != SOURCE
            or backup.get('Status') != 'retained' or backup.get('Engine') != 'postgres'
            or backup.get('Encrypted') is not True or not backup.get('VpcId')):
        raise ValueError('Sauvegarde conservée chiffrée de la source attendue introuvable.')
    check_window(backup, instant)
    subnets = aws(region, 'rds', 'describe-db-subnet-groups', '--db-subnet-group-name',
                  'cafedolbeau')['DBSubnetGroups']
    groups = aws(region, 'ec2', 'describe-security-groups', '--group-ids', security_group)['SecurityGroups']
    if (len(subnets) != 1 or subnets[0].get('VpcId') != backup['VpcId']
            or len(groups) != 1 or groups[0].get('VpcId') != backup['VpcId']
            or groups[0].get('GroupId') != security_group
            or not groups[0].get('GroupName', '').startswith('cafedolbeau-rds-')):
        raise ValueError('Réseau de la sauvegarde et groupe de sécurité RDS incompatibles.')
    return 'cafedolbeau', [security_group]


def check_restored(db, subnet, groups):
    actual_groups = {group['VpcSecurityGroupId'] for group in db.get('VpcSecurityGroups', [])}
    if (db.get('Engine') != 'postgres' or db.get('PubliclyAccessible') is not False
            or db.get('StorageEncrypted') is not True or db.get('DeletionProtection') is not True
            or db.get('BackupRetentionPeriod', 0) < 1
            or db.get('DBSubnetGroup', {}).get('DBSubnetGroupName') != subnet
            or actual_groups != set(groups)):
        raise RuntimeError('La copie ne respecte pas les protections ou le réseau attendus; ne pas l’utiliser.')
    endpoint = db.get('Endpoint', {}).get('Address')
    if not endpoint:
        raise RuntimeError('La copie ne fournit pas encore de point de connexion.')
    return endpoint


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compte', required=True, help='Numéro du compte AWS attendu (12 chiffres).')
    parser.add_argument('--region', required=True, help='Région AWS de la base source.')
    parser.add_argument('--cible', required=True, help='Identifiant inédit de la nouvelle instance RDS.')
    parser.add_argument('--instant', required=True, help='Instant à restaurer en UTC, ex. 2026-12-19T15:30:00Z.')
    parser.add_argument('--source-supprimee', metavar='DBI_RESOURCE_ID',
                        help='Identifiant immuable de la base supprimée, dont la sauvegarde est conservée.')
    parser.add_argument('--groupe-rds', help='Identifiant du groupe de sécurité RDS, requis si source supprimée.')
    args = parser.parse_args(argv)
    if (not re.fullmatch(r'[a-z][a-z0-9-]{0,62}', args.cible)
            or args.cible.endswith('-') or '--' in args.cible
            or args.cible == SOURCE):
        parser.error('Identifiant cible invalide ou identique à la source.')
    if bool(args.source_supprimee) != bool(args.groupe_rds):
        parser.error('--source-supprimee et --groupe-rds sont requis ensemble.')
    if args.source_supprimee and (not re.fullmatch(r'db-[A-Za-z0-9]+', args.source_supprimee)
                                or not re.fullmatch(r'sg-[a-f0-9]{8,17}', args.groupe_rds)):
        parser.error('Identifiant de source ou groupe de sécurité invalide.')
    if not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-\d', args.region):
        parser.error('Région AWS invalide.')
    instant = timestamp(args.instant)
    check_account(args.region, args.compte)
    all_instances = aws(args.region, 'rds', 'describe-db-instances')['DBInstances']
    if any(db['DBInstanceIdentifier'].lower() == args.cible for db in all_instances):
        raise ValueError('La cible existe déjà; conserver cette instance et choisir un autre identifiant.')
    if args.source_supprimee and any(db['DBInstanceIdentifier'].lower() == SOURCE for db in all_instances):
        raise ValueError('La source existe encore; le mode source supprimée est refusé.')
    source = None if args.source_supprimee else instance(args.region, SOURCE)
    source_id = args.source_supprimee or source['DbiResourceId']
    wanted_status = 'retained' if args.source_supprimee else 'active'
    backup = backup_for(args.region, source_id, wanted_status)
    if args.source_supprimee:
        subnet, groups = retained_configuration(args.region, source_id, args.groupe_rds, backup, instant)
    else:
        subnet, groups = source_configuration(source, backup, instant)
    instance_class = 'db.t3.micro' if args.source_supprimee else source['DBInstanceClass']
    confirm(args, instant, subnet, groups)
    create_copy(args, instant, subnet, groups, instance_class, args.source_supprimee)
    db = wait_available(args.region, args.cible)
    endpoint = check_restored(db, subnet, groups)
    print(f'Copie disponible : {args.cible}\nAdresse privée : {endpoint}\n'
          'Comparer les soldes et comptages à la référence de cet instant selon docs/deploiement.md.\n'
          'Aucune bascule de l’application ni modification de l’état Terraform n’a été effectuée.', flush=True)
    return 0


def format_restore_time(instant):
    """Conserver les fractions de seconde du reçu PostgreSQL dans la commande AWS."""
    return instant.isoformat().replace('+00:00', 'Z')


def confirm(args, instant, subnet, groups):
    restore_time = format_restore_time(instant)
    print(f'Compte : {args.compte} | Région : {args.region}\nSource : {SOURCE} | Copie : {args.cible}\n'
          f'Instant UTC : {restore_time}\nSous-réseau : {subnet} | Groupes : {", ".join(groups)}\n'
          'Une nouvelle instance RDS sera facturée. Les écritures après cet instant ne seront pas dans la copie.',
          flush=True)
    if input('Taper RESTAURER pour créer cette copie : ').strip() != 'RESTAURER':
        raise ValueError('Restauration annulée; aucune création demandée.')


def create_copy(args, instant, subnet, groups, instance_class, deleted_id=None, *, receipt=None):
    source_option = ('--source-dbi-resource-id', deleted_id) if deleted_id else (
        '--source-db-instance-identifier', SOURCE)
    tags = ['--tags', f'Key=CafeB8,Value={receipt}'] if receipt else []
    aws(args.region, 'rds', 'restore-db-instance-to-point-in-time', *source_option,
        '--target-db-instance-identifier', args.cible,
        '--restore-time', format_restore_time(instant), '--db-instance-class', instance_class,
        '--db-subnet-group-name', subnet, '--vpc-security-group-ids', *groups,
        '--no-publicly-accessible', '--no-multi-az', '--deletion-protection', '--backup-retention-period', '1', *tags)
    print(f'Création demandée : {args.cible}. En cas d’interruption, vérifier cette cible dans AWS; '
          'ne pas relancer une création sous un autre nom sans vérification.', flush=True)


def wait_available(region, target):
    deadline = time.monotonic() + 3600
    previous = None
    while time.monotonic() < deadline:
        db = instance(region, target)
        status = db['DBInstanceStatus']
        if status != previous:
            print(f'{target} → {status}', flush=True)
            previous = status
        if status == 'available':
            return db
        if status in ('failed', 'incompatible-restore', 'incompatible-network', 'storage-full', 'inaccessible-encryption-credentials'):
            raise RuntimeError(f'La copie est en état {status}; conserver la ressource et examiner AWS.')
        time.sleep(15)
    raise RuntimeError(f'Délai dépassé; vérifier l’état de {target} dans AWS avant toute reprise.')


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, IndexError, json.JSONDecodeError) as error:
        raise SystemExit(f'Restauration interrompue : {error}') from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit('Interruption : vérifier la cible dans AWS avant toute nouvelle demande.') from None
