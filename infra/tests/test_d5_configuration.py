import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('configure_d5', ROOT / 'infra/scripts/configure-d5.py')
config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(config)


class ExistingProductionConfigurationTests(unittest.TestCase):
    def values(self):
        return dict(AWS_REGION='us-east-2', AWS_ROLE_ARN='arn:fictif',
                    TF_STATE_BUCKET='bucket-fictif', PUBLIC_DOMAIN='cafe.example.com',
                    SSH_ALLOWED_CIDRS='["203.0.113.10/32"]',
                    SSH_PUBLIC_KEYS='[\n  "ssh-ed25519 AAAAFictif"\n]', RDS_ENGINE_VERSION='17.9')

    def test_existing_values_are_preserved_and_new_optional_values_have_defaults(self):
        values = self.values()
        result = config.configuration(values)
        self.assertEqual(result['TF_VAR_ssh_public_keys'], values['SSH_PUBLIC_KEYS'])
        self.assertEqual(result['TF_VAR_ssh_public_key'], '')
        self.assertEqual(result['TF_VAR_certificate_ready'], 'false')
        self.assertEqual(result['TF_VAR_rds_password_version'], '1')
        self.assertEqual(result['TF_STATE_BUCKET'], values['TF_STATE_BUCKET'])

    def test_missing_required_configuration_fails_before_export(self):
        values = self.values()
        del values['RDS_ENGINE_VERSION']
        with self.assertRaisesRegex(ValueError, 'RDS_ENGINE_VERSION'):
            config.configuration(values)

    def test_export_preserves_multiline_values_without_exporting_unrelated_values(self):
        values = self.values() | {'UNRELATED_SETTING': 'do-not-export-me'}
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / 'github-env.txt'
            with patch.dict(os.environ, {'D5_CONFIG_JSON': json.dumps(values), 'GITHUB_ENV': str(destination)}):
                config.main()
            lines = iter(destination.read_text().splitlines())
            exported = {}
            for header in lines:
                name, delimiter = header.split('<<', 1)
                content = []
                for line in lines:
                    if line == delimiter:
                        break
                    content.append(line)
                exported[name] = '\n'.join(content)
            self.assertEqual(exported['TF_VAR_ssh_public_keys'], values['SSH_PUBLIC_KEYS'])
            self.assertNotIn('do-not-export-me', destination.read_text())

    def test_both_aws_jobs_reuse_production_and_application_waits_for_review(self):
        workflow = (ROOT / '.github/workflows/deploy.yml').read_text()
        global_env = workflow.split('\nenv:\n', 1)[1].split('\njobs:', 1)[0]
        self.assertNotIn('vars.', global_env)
        jobs = {}
        for name in ('plan', 'approved', 'apply'):
            jobs[name] = re.search(r'^  ' + name + r':\n(.*?)(?=^  \w+:\n|\Z)',
                                   workflow, re.MULTILINE | re.DOTALL).group(1)
        for name in ('plan', 'apply'):
            self.assertRegex(jobs[name], r'environment: production\n')
            self.assertIn('D5_CONFIG_JSON: ${{ toJSON(vars) }}', jobs[name])
        self.assertIn('needs: approved', jobs['apply'])
        self.assertNotIn('environment: production-apply', workflow)
        self.assertIn('check-review-gate.py verify', jobs['approved'])
        self.assertIn('check-review-gate.py verify', jobs['apply'])
        self.assertNotIn('configure-aws-credentials', jobs['approved'])
