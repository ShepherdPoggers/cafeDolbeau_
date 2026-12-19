#!/usr/bin/env python3
"""Coordonner une release commune et le drainage successif des deux cibles."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time


def aws(*args):
    result = subprocess.run(['aws', *args, '--output', 'json'], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f'Appel AWS refusé : {args[0]} {args[1]} (détails masqués).')
    return json.loads(result.stdout or '{}')


def remote(instance, commands):
    deadline = time.monotonic() + 1200
    while time.monotonic() < deadline:
        data = aws('ssm', 'describe-instance-information', '--filters',
                   json.dumps([{'Key': 'InstanceIds', 'Values': [instance]}]))
        if any(item['PingStatus'] == 'Online' for item in data['InstanceInformationList']):
            break
        time.sleep(10)
    else:
        raise RuntimeError(f'SSM indisponible sur {instance}.')
    response = aws('ssm', 'send-command', '--instance-ids', instance,
                   '--document-name', 'AWS-RunShellScript', '--timeout-seconds', '600',
                   '--parameters', json.dumps({'commands': ['set -eu\numask 077\n' + commands],
                                               'executionTimeout': ['2400']}))
    command = response['Command']['CommandId']
    print(f'SSM {instance} : {command}', flush=True)
    deadline = time.monotonic() + 2700
    while time.monotonic() < deadline:
        # InvocationDoesNotExist est transitoire juste après SendCommand.
        result = subprocess.run(['aws', 'ssm', 'get-command-invocation', '--command-id', command,
                                 '--instance-id', instance, '--output', 'json'], capture_output=True, text=True)
        if result.returncode:
            if 'InvocationDoesNotExist' not in result.stderr:
                raise RuntimeError(f'Consultation SSM impossible : {command}.')
        else:
            status = json.loads(result.stdout)['Status']
            if status == 'Success':
                return
            if status in ('Failed', 'Cancelled', 'TimedOut', 'Cancelling'):
                raise RuntimeError(f'Commande SSM {command} : {status}; arrêt du déploiement.')
        time.sleep(5)
    raise RuntimeError(f'Délai SSM dépassé : {command}; vérifier avant toute relance.')


def target(instance):
    return f'Id={instance},Port=8080'


def wait_target(group, instance, state):
    aws('elbv2', 'wait', state, '--target-group-arn', group, '--targets', target(instance))


def healthy(group):
    states = aws('elbv2', 'describe-target-health', '--target-group-arn', group)
    return {entry['Target']['Id'] for entry in states['TargetHealthDescriptions']
            if entry['TargetHealth']['State'] == 'healthy'}


def deploy(outputs, release, mode, run_remote=remote, call=aws, wait=wait_target, get_healthy=healthy,
           transfer_only=False, resume=False):
    if mode not in ('cutover', 'rolling', 'fresh', 'recover') or (mode != 'cutover' and (transfer_only or resume)):
        raise ValueError('Mode de déploiement ou reprise invalide.')
    instances = outputs['instance_ids']
    group = outputs['target_group_arn']
    if len(instances) != 2 or len(set(instances)) != 2:
        raise ValueError('Deux instances distinctes sont requises.')
    if mode == 'rolling' and not set(instances) <= get_healthy(group):
        raise RuntimeError('Le déploiement courant exige deux cibles saines au départ.')
    if mode == 'recover':
        # Les serveurs encore sains continuent de servir sans drainage.
        survivors = set(instances) & get_healthy(group)
        sha = release.split('-')[0]
        for instance in instances:
            if instance in survivors:
                run_remote(instance, 'test "$(cat /opt/cafedolbeau/d5/current/version.txt)" = '
                           + shlex.quote(sha))
        instances = [instance for instance in instances if instance not in survivors]
    source = f"s3://{outputs['artifact_bucket']}/releases/d5/{release}/"
    folder = f'/opt/cafedolbeau/d5/releases/{release}'
    for instance in instances:
        if resume:
            run_remote(instance, f'cd {shlex.quote(folder)}\nbash deploy-d5.sh stage')
            continue
        run_remote(instance, '\n'.join([
            'cloud-init status --wait >/dev/null',
            'systemctl is-active --quiet docker',
            f'install -d -m 0700 {shlex.quote(folder)}',
            f'aws s3 cp {shlex.quote(source)} {shlex.quote(folder + "/")} --recursive --only-show-errors',
            f'cd {shlex.quote(folder)}', 'chmod 0600 runtime.conf', 'bash deploy-d5.sh stage',
        ]))
    if transfer_only:
        action = 'test -s cutover-verified.txt' if resume else 'bash cutover-d5.sh'
        run_remote(instances[0], f'cd {shlex.quote(folder)}\n{action}')
        return
    if mode == 'cutover':
        run_remote(instances[0], f'cd {shlex.quote(folder)}\ntest -s cutover-verified.txt')
    if mode == 'fresh':
        run_remote(instances[0], f'cd {shlex.quote(folder)}\nbash deploy-d5.sh require-empty')
    if mode == 'recover' and instances:
        query = ("SELECT name FROM django_migrations WHERE app = 'd5_deployment' "
                 "ORDER BY applied DESC, id DESC LIMIT 1")
        run_remote(instances[0], f'cd {shlex.quote(folder)}\n'
                   'test "$(docker compose --project-name cafedolbeau_d5 '
                   '--env-file "$PWD/runtime.conf" -f "$PWD/compose.yaml" '
                   'run --rm --no-deps -T dbtools psql -XAt -v ON_ERROR_STOP=1 '
                   f'-c {shlex.quote(query)})" = {shlex.quote(sha)}')
    if mode != 'recover':
        run_remote(instances[0], f'cd {shlex.quote(folder)}\nbash deploy-d5.sh migrate')
    if mode == 'cutover':
        run_remote(instances[0], f'cd {shlex.quote(folder)}\nbash deploy-d5.sh verify-cutover')
    for instance in instances:
        if mode == 'rolling':
            other = next(item for item in instances if item != instance)
            if other not in get_healthy(group):
                raise RuntimeError('L’autre cible n’est pas saine; drainage refusé.')
        call('elbv2', 'deregister-targets', '--target-group-arn', group, '--targets', target(instance))
        wait(group, instance, 'target-deregistered')
        run_remote(instance, f'cd {shlex.quote(folder)}\nbash deploy-d5.sh activate')
        call('elbv2', 'register-targets', '--target-group-arn', group, '--targets', target(instance))
        wait(group, instance, 'target-in-service')
    if not set(outputs['instance_ids']) <= get_healthy(group):
        raise RuntimeError('Les deux cibles ne sont pas saines en fin de déploiement.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=('cutover', 'rolling', 'fresh', 'recover'), required=True)
    parser.add_argument('--transfer-only', action='store_true')
    parser.add_argument('--resume-release', default=os.environ.get('RESUME_RELEASE', ''))
    args = parser.parse_args()
    if args.transfer_only and args.mode != 'cutover':
        parser.error('--transfer-only exige --mode cutover.')
    release = args.resume_release or f"{os.environ['IMAGE_TAG']}-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
    if not re.fullmatch(r'[a-f0-9]{40}-[0-9]+-[0-9]+', release):
        raise SystemExit('Identifiant de release invalide.')
    if args.resume_release and (args.mode != 'cutover' or not release.startswith(os.environ['IMAGE_TAG'] + '-')):
        raise SystemExit('La reprise exige cutover et le même SHA Git.')
    outputs = {key: item['value'] for key, item in json.loads(Path('.deploy/outputs.json').read_text()).items()}
    source = f"s3://{outputs['artifact_bucket']}/releases/d5/{release}/"
    if not args.resume_release:
        aws('s3', 'cp', '.deploy/d5/', source, '--recursive', '--only-show-errors', '--sse', 'AES256')
    # Garder les fichiers un jour (expiration S3) même si SSM est encore en cours.
    print(f'Release D5 : {release}', flush=True)
    deploy(outputs, release, args.mode, transfer_only=args.transfer_only, resume=bool(args.resume_release))
    status_file = 'transferred-release.txt' if args.transfer_only else 'deployed-release.txt'
    Path('.deploy', status_file).write_text(release + '\n')


if __name__ == '__main__':
    main()
