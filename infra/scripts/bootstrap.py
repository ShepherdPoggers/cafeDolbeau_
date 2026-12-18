#!/usr/bin/env python3
"""Amorçage local : python3 infra/scripts/bootstrap.py --state-bucket NOM-UNIQUE."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]


def check_existing_plan(plan):
    """Une mise à jour D5 ne doit pas recréer IAM/OIDC ni changer la confiance."""
    for resource in plan.get('resource_changes', []):
        if resource.get('mode') == 'data':
            continue
        change = resource['change']
        if change['actions'] == ['no-op']:
            continue
        if change['actions'] != ['update'] or resource['address'] not in (
                'aws_iam_role.github', 'aws_iam_role_policy.deploy'):
            raise ValueError('Mise à jour bootstrap refusée : création, retrait ou ressource inattendue : '
                             + resource['address'])
        before, after = change['before'], change['after']
        if before.get('name') != after.get('name'):
            raise ValueError('Renommage IAM refusé.')
        if resource['address'] == 'aws_iam_role.github':
            if json.loads(before['assume_role_policy']) != json.loads(after['assume_role_policy']):
                raise ValueError('Modification de la confiance OIDC refusée; conserver les identifiants D4.')
        elif before.get('role') != after.get('role'):
            raise ValueError('Changement du rôle cible refusé.')


def plan_existing(args, account):
    """Produire un plan contrôlé, sans créer de bucket ni appliquer de permissions."""
    aws('s3api', 'head-bucket', '--bucket', args.state_bucket, '--expected-bucket-owner', account)
    previous_text = aws('s3', 'cp', f's3://{args.state_bucket}/bootstrap/terraform.tfstate', '-').stdout
    previous = json.loads(previous_text)
    roles = [instance['attributes'] for resource in previous.get('resources', [])
             if resource.get('type') == 'aws_iam_role' and resource.get('name') == 'github'
             for instance in resource.get('instances', [])]
    if len(roles) != 1 or roles[0].get('name') != 'cafedolbeau-github-production':
        raise ValueError('État bootstrap existant requis avec le rôle GitHub D4; aucune création automatique.')
    if not roles[0].get('arn', '').startswith(f'arn:aws:iam::{account}:role/'):
        raise ValueError('Le compte connecté ne correspond pas au rôle dans l’état bootstrap.')
    existing_arn = previous.get('outputs', {}).get('existing_oidc_provider_arn', {}).get('value', '')
    environment = os.environ | {
        'TF_VAR_region': args.region, 'TF_VAR_state_bucket': args.state_bucket,
        'TF_VAR_github_repository': args.repository, 'TF_VAR_github_owner_id': args.owner_id,
        'TF_VAR_github_repository_id': args.repository_id, 'TF_VAR_existing_oidc_provider_arn': existing_arn,
    }
    folder = ROOT / '.deploy' / ('bootstrap-' + uuid.uuid4().hex)
    folder.mkdir(parents=True, mode=0o700)
    folder.chmod(0o700)
    backup = folder / 'state-before.json'
    backup.write_text(previous_text)
    backup.chmod(0o600)
    root = ROOT / 'infra/bootstrap'
    prefix = ['terraform', f'-chdir={root}']
    subprocess.run(prefix + ['init', '-input=false', '-lockfile=readonly',
                             f'-backend-config=bucket={args.state_bucket}',
                             f'-backend-config=region={args.region}'], check=True, env=environment)
    plan_path = folder / 'bootstrap.tfplan'
    subprocess.run(prefix + ['plan', '-input=false', '-lock-timeout=5m', f'-out={plan_path}'],
                   check=True, env=environment)
    plan_path.chmod(0o600)
    result = subprocess.run(prefix + ['show', '-json', str(plan_path)], check=True, env=environment,
                            capture_output=True, text=True)
    plan = json.loads(result.stdout)
    check_existing_plan(plan)
    plan_json = folder / 'plan.json'
    plan_json.write_text(result.stdout)
    plan_json.chmod(0o600)
    subprocess.run([sys.executable, str(ROOT / 'infra/scripts/validate-policies.py'), str(plan_json)],
                   check=True, env=environment)
    subprocess.run(prefix + ['show', '-no-color', str(plan_path)], check=True, env=environment)
    print(f'Plan bootstrap contrôlé à revoir : {plan_path}')
    print('Aucune permission appliquée. Conserver ce chemin pour appliquer exactement le plan après revue.')
    return plan_path


def aws(*args, check=True):
    return subprocess.run(["aws", *args, "--output", "json"], check=check,
                          text=True, capture_output=True)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-bucket", required=True)
    parser.add_argument("--region", default="us-east-2", choices=["us-east-2"])
    parser.add_argument("--repository", default="ShepherdPoggers/cafeDolbeau_")
    parser.add_argument("--owner-id", default="146887969")
    parser.add_argument("--repository-id", default="1383926134")
    parser.add_argument('--plan-existing', action='store_true',
                        help='Mise à jour D5 : bucket et état obligatoirement existants, plan et validation seulement.')
    args = parser.parse_args(argv)
    missing = [tool for tool in ("aws", "terraform") if shutil.which(tool) is None]
    if missing:
        parser.error("Outils introuvables dans le PATH : " + ", ".join(missing)
                     + ". Installer AWS CLI v2 et Terraform >= 1.11 avant de relancer.")
    account = json.loads(aws("sts", "get-caller-identity").stdout)["Account"]
    if args.plan_existing:
        return plan_existing(args, account)
    bucket = args.state_bucket
    exists = aws("s3api", "head-bucket", "--bucket", bucket,
                 "--expected-bucket-owner", account, check=False)
    if exists.returncode:
        # Une erreur d'accès n'est pas une autorisation de modifier un autre bucket.
        if "404" not in exists.stderr and "Not Found" not in exists.stderr:
            raise RuntimeError(exists.stderr)
        aws("s3api", "create-bucket", "--bucket", bucket, "--region", args.region,
            "--create-bucket-configuration", f"LocationConstraint={args.region}")
    aws("s3api", "put-public-access-block", "--bucket", bucket,
        "--public-access-block-configuration", json.dumps({
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": True, "RestrictPublicBuckets": True}))
    aws("s3api", "put-bucket-versioning", "--bucket", bucket,
        "--versioning-configuration", "Status=Enabled")
    aws("s3api", "put-bucket-encryption", "--bucket", bucket,
        "--server-side-encryption-configuration", json.dumps({"Rules": [{
            "ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]}))
    aws("s3api", "put-bucket-policy", "--bucket", bucket, "--policy", json.dumps({
        "Version": "2012-10-17", "Statement": [{
            "Effect": "Deny", "Principal": "*", "Action": "s3:*",
            "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"],
            "Condition": {"Bool": {"aws:SecureTransport": "false"}}}]}))
    # Préserver le choix initial lorsqu'un fournisseur OIDC a été créé par cet état.
    key = "bootstrap/terraform.tfstate"
    state = aws("s3api", "head-object", "--bucket", bucket, "--key", key, check=False)
    existing_arn = ""
    if state.returncode:
        if "404" not in state.stderr and "Not Found" not in state.stderr:
            raise RuntimeError(state.stderr)
        providers = json.loads(aws("iam", "list-open-id-connect-providers").stdout)
        for item in providers["OpenIDConnectProviderList"]:
            if item["Arn"].endswith(":oidc-provider/token.actions.githubusercontent.com"):
                existing_arn = item["Arn"]
    else:
        previous = json.loads(aws("s3", "cp", f"s3://{bucket}/{key}", "-").stdout)
        existing_arn = previous.get("outputs", {}).get("existing_oidc_provider_arn", {}).get("value", "")
    env = os.environ | {
        "TF_VAR_region": args.region, "TF_VAR_state_bucket": bucket,
        "TF_VAR_github_repository": args.repository,
        "TF_VAR_github_owner_id": args.owner_id,
        "TF_VAR_github_repository_id": args.repository_id,
        "TF_VAR_existing_oidc_provider_arn": existing_arn,
    }
    root = Path(__file__).resolve().parents[1] / "bootstrap"
    subprocess.run(["terraform", f"-chdir={root}", "init", "-input=false", "-lockfile=readonly",
                    f"-backend-config=bucket={bucket}", f"-backend-config=region={args.region}"], check=True, env=env)
    subprocess.run(["terraform", f"-chdir={root}", "apply"], check=True, env=env)


if __name__ == "__main__":
    main()
