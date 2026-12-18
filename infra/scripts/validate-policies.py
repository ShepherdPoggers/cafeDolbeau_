#!/usr/bin/env python3
"""Valider les politiques IAM du plan sauvegardé; ne rien attacher."""
import argparse
import json
from pathlib import Path
import subprocess


def resources(module):
    yield from module.get('resources', [])
    for child in module.get('child_modules', []):
        yield from resources(child)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan_json', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan_json.read_text())
    for resource in resources(plan['planned_values']['root_module']):
        kind = resource['type']
        if kind not in ('aws_iam_role_policy', 'aws_iam_policy', 'aws_iam_role', 'aws_s3_bucket_policy'):
            continue
        policy = resource['values'].get('assume_role_policy' if kind == 'aws_iam_role' else 'policy')
        if not policy:
            raise SystemExit('Politique non résolue : validation manuelle nécessaire.')
        policy_type = 'RESOURCE_POLICY' if kind in ('aws_iam_role', 'aws_s3_bucket_policy') else 'IDENTITY_POLICY'
        command = ['aws', 'accessanalyzer', 'validate-policy', '--policy-type', policy_type,
                   '--policy-document', policy, '--output', 'json']
        if kind == 'aws_iam_role':
            command += ['--validate-policy-resource-type', 'AWS::IAM::AssumeRolePolicyDocument']
        if kind == 'aws_s3_bucket_policy':
            command += ['--validate-policy-resource-type', 'AWS::S3::Bucket']
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise SystemExit('Policy was NOT validated — manual review required before attachment')
        findings = json.loads(result.stdout)['findings']
        if any(f['findingType'] in ('ERROR', 'SECURITY_WARNING') for f in findings):
            raise SystemExit(f"Politique {resource['address']} : revue des constats Access Analyzer requise.")
        print(f"Access Analyzer : {resource['address']} validée sans erreur ni avertissement de sécurité.")


if __name__ == '__main__':
    main()
