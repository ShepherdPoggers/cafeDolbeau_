#!/usr/bin/env python3
"""Tester la restauration RDS depuis le terminal, avec relevés privés via SSM."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import time
import uuid

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parents[1] / '.deploy'
SPEC = importlib.util.spec_from_file_location('restauration', HERE / 'restaurer-rds.py')
rds = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rds)


def choose_node(region, vpc):
    result = rds.aws(region, 'ec2', 'describe-instances', '--filters',
                     'Name=instance-state-name,Values=running', f'Name=vpc-id,Values={vpc}',
                     'Name=tag:Project,Values=cafedolbeau',
                     'Name=tag:Name,Values=cafedolbeau-production,cafedolbeau-production-2')
    nodes = sorted(i['InstanceId'] for row in result['Reservations'] for i in row['Instances'])
    if nodes:
        info = rds.aws(region, 'ssm', 'describe-instance-information', '--filters',
                       json.dumps([{'Key': 'InstanceIds', 'Values': nodes}]))
        for item in info['InstanceInformationList']:
            if item['InstanceId'] in nodes and item['PingStatus'] == 'Online':
                return item['InstanceId']
    raise RuntimeError('Aucune EC2 Café Dolbeau en ligne dans SSM sur le réseau RDS.')


def measure(region, node, endpoint, mode):
    if not re.fullmatch(r'[a-z0-9.-]+\.rds\.amazonaws\.com', endpoint) or mode not in ('reference', 'copie'):
        raise ValueError('Adresse RDS ou type de relevé invalide.')
    script = (HERE / 'releve-b8.sh').read_text()
    command = f"bash -s -- {endpoint} {mode} <<'FIN_B8'\n{script}\nFIN_B8"
    response = rds.aws(region, 'ssm', 'send-command', '--instance-ids', node,
                       '--document-name', 'AWS-RunShellScript', '--timeout-seconds', '300',
                       '--parameters', json.dumps({'commands': [command], 'executionTimeout': ['300']}))
    command_id = response['Command']['CommandId']
    deadline = time.monotonic() + 620
    while time.monotonic() < deadline:
        try:
            invocation = rds.aws(region, 'ssm', 'get-command-invocation', '--command-id', command_id,
                                 '--instance-id', node)
        except rds.AwsError as error:
            if error.code != 'InvocationDoesNotExist':
                raise
        else:
            status = invocation['Status']
            if status == 'Success' and invocation['ResponseCode'] == 0:
                return parse_measurement(invocation['StandardOutputContent'].strip())
            if status not in ('Pending', 'InProgress', 'Delayed'):
                raise RuntimeError(f'Relevé {mode} en échec sur {node}. Vérifier Docker et RDS (SSM {command_id}).')
        time.sleep(3)
    raise RuntimeError(f'Délai du relevé {mode} dépassé (SSM {command_id}).')


def parse_measurement(output):
    if output == 'INSTABLE':
        raise RuntimeError('Données modifiées pendant le relevé. Relancer hors activité.')
    match = re.fullmatch(r'([a-f0-9]{40}) (\S+) ([a-f0-9]{64}) ([a-f0-9]{64})', output)
    if not match or hashlib.sha256(b'').hexdigest() in match.groups()[2:]:
        raise RuntimeError('Relevé vide ou incomplet. Vérifier la version D5 sur EC2.')
    sha, instant, balances, counts = match.groups()
    rds.timestamp(instant)
    return dict(version=sha, instant=instant, soldes=balances, comptages=counts)


def wait_window(region, source, instant):
    deadline = time.monotonic() + 1800
    previous = None
    while time.monotonic() < deadline:
        backup = rds.backup_for(region, source['DbiResourceId'], 'active')
        window = backup['RestoreWindow']
        if instant < rds.timestamp(window['EarliestTime']):
            raise RuntimeError('Le relevé est déjà hors de la fenêtre de restauration.')
        if instant < rds.timestamp(window['LatestTime']):
            rds.check_window(backup, instant)
            return window
        if previous != window['LatestTime']:
            previous = window['LatestTime']
            print(f'Dernier instant disponible dans RDS → {previous}', flush=True)
        time.sleep(30)
    raise RuntimeError('RDS ne couvre pas encore cet instant après 30 minutes. Aucune copie demandée.')


def save(path, report):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def start(args, source, node, subnet, groups, path):
    print('[2/5] Évite les écritures pendant les deux relevés de production…', flush=True)
    reference = measure(args.region, node, source['Endpoint']['Address'], 'reference')
    instant = rds.timestamp(reference['instant'])
    print(f"[3/5] Référence stable à {reference['instant']}. Tu peux reprendre les opérations. "
          'Attente des sauvegardes RDS…', flush=True)
    window = wait_window(args.region, source, instant)
    rds.confirm(args, instant, subnet, groups)
    current = rds.instance(args.region, rds.SOURCE)
    backup = rds.backup_for(args.region, source['DbiResourceId'], 'active')
    if (current['DbiResourceId'] != source['DbiResourceId']
            or rds.source_configuration(current, backup, instant) != (subnet, groups)):
        raise RuntimeError('La source ou son réseau a changé. Relancer le contrôle.')
    report = dict(source=rds.SOURCE, cible=args.cible, region=args.region, reference=reference,
                  retention_jours=source['BackupRetentionPeriod'], fenetre=window,
                  id_source=source['DbiResourceId'], suivi=uuid.uuid4().hex,
                  debut=datetime.now(timezone.utc).isoformat(), etat='demande')
    # Conserver l'identité de la demande même si la réponse AWS est perdue.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('x') as stream:
        json.dump(report, stream, indent=2)
    rds.create_copy(args, instant, subnet, groups, source['DBInstanceClass'], receipt=report['suivi'])
    return report


def compare(args, source, node, subnet, groups, path, report):
    print('[4/5] Attente de la copie privée…', flush=True)
    db = rds.wait_available(args.region, args.cible)
    endpoint = rds.check_restored(db, subnet, groups)
    if (db['DBInstanceIdentifier'] != args.cible or db['DbiResourceId'] == source['DbiResourceId']
            or endpoint == source['Endpoint']['Address']
            or db['DBSubnetGroup']['VpcId'] != source['DBSubnetGroup']['VpcId']
            or {'Key': 'CafeB8', 'Value': report['suivi']} not in db.get('TagList', [])):
        raise RuntimeError('Impossible de rattacher cette copie au relevé local. Comparaison refusée.')
    print('[5/5] Comparaison avec la référence enregistrée…', flush=True)
    copy = measure(args.region, node, endpoint, 'copie')
    results = {key: copy[key] == report['reference'][key] for key in ('version', 'soldes', 'comptages')}
    end = datetime.now(timezone.utc)
    report.update(copie=copy, identique=results, fin=end.isoformat(),
                  duree_secondes=round((end - rds.timestamp(report['debut'])).total_seconds()),
                  etat='conforme' if all(results.values()) else 'ecart')
    save(path, report)
    for key, ok in results.items():
        print(f"{key.capitalize()} → {'OK' if ok else 'ÉCART'}")
    print(f'Rapport local → {path}\nCopie conservée → {args.cible} (frais possibles).')
    if not all(results.values()):
        raise RuntimeError('Écart détecté. Conserver la copie et vérifier la référence et la version déployée.')
    print('B8 réussi pour les soldes et les comptages.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compte', required=True, help='Compte AWS attendu (12 chiffres).')
    parser.add_argument('--region', default='us-east-2')
    parser.add_argument('--cible', default='cafedolbeau-restore-preuve', help='Nom réservé à la copie B8.')
    parser.add_argument('--verifier', action='store_true', help='Tester les accès et le relevé sans créer de copie.')
    args = parser.parse_args(argv)
    if not re.fullmatch(r'[a-z]{2}-[a-z]+-\d', args.region):
        parser.error('Région invalide.')
    if len(args.cible) > 63 or not re.fullmatch('cafedolbeau-restore-[a-z0-9]+(-[a-z0-9]+)*', args.cible):
        parser.error('Utiliser un nom de copie de la forme cafedolbeau-restore-preuve.')
    print(f'[1/5] Compte {args.compte} · {args.region} · recherche de RDS et SSM…', flush=True)
    rds.check_account(args.region, args.compte)
    source = rds.instance(args.region, rds.SOURCE)
    if source['DBInstanceStatus'] != 'available' or source.get('DeletionProtection') is not True:
        raise RuntimeError('Production indisponible ou sans protection contre la suppression.')
    backup = rds.backup_for(args.region, source['DbiResourceId'], 'active')
    subnet, groups = rds.source_configuration(source, backup, None)
    node = choose_node(args.region, source['DBSubnetGroup']['VpcId'])
    print(f"EC2 → {node} · sauvegardes actives · rétention de {source['BackupRetentionPeriod']} jour(s)")
    if args.verifier:
        result = measure(args.region, node, source['Endpoint']['Address'], 'reference')
        print(f"Relevé stable à {result['instant']}. Aucune création demandée.")
        return
    path = REPORTS / f'b8-{args.compte}-{args.region}-{args.cible}.json'
    instances = rds.aws(args.region, 'rds', 'describe-db-instances')['DBInstances']
    exists = any(db['DBInstanceIdentifier'] == args.cible for db in instances)
    if path.exists():
        report = json.loads(path.read_text())
        if (not exists or report['id_source'] != source['DbiResourceId'] or report['cible'] != args.cible
                or report['region'] != args.region):
            raise RuntimeError(f'Suivi incompatible ou cible absente. Vérifier {path} avant une nouvelle demande.')
        if report['etat'] in ('conforme', 'ecart'):
            print(f"Test déjà terminé ({report['etat']}). Rapport → {path}")
            return 0 if report['etat'] == 'conforme' else 1
        print('Reprise de la vérification sans nouvelle création.')
    else:
        if exists:
            raise RuntimeError('Cible déjà présente sans suivi local. Aucune création demandée.')
        report = start(args, source, node, subnet, groups, path)
    compare(args, source, node, subnet, groups, path, report)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, IndexError) as error:
        raise SystemExit(f'B8 interrompu. {error}') from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit('Suivi interrompu. Si la création a été confirmée, relancer la même commande.') from None
