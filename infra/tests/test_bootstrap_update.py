import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('bootstrap_update', ROOT / 'infra/scripts/bootstrap.py')
bootstrap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bootstrap)


class ExistingBootstrapTests(unittest.TestCase):
    def test_alb_dependent_ec2_validation_stays_in_region_scoped_statement(self):
        source = (ROOT / 'infra/bootstrap/main.tf').read_text()
        statement = source.split('Statement = [', 2)[-1].split('Condition =', 1)
        self.assertIn('"ec2:ValidateSecurityGroupQuotasForInterface"', statement[0])
        self.assertIn('"aws:RequestedRegion" = var.region', statement[1].split('},', 1)[0])

    def change(self, address='aws_iam_role_policy.deploy', action='update', **changes):
        before = dict(name='terraform-and-deployment', role='cafedolbeau-github-production')
        return {'resource_changes': [dict(address=address, change=dict(actions=[action],
                before=before, after=before | changes))]}

    def test_only_expected_role_and_policy_updates_are_allowed(self):
        bootstrap.check_existing_plan(self.change(policy='new-policy'))
        for action in ('create', 'delete'):
            with self.subTest(action=action), self.assertRaises(ValueError):
                bootstrap.check_existing_plan(self.change(action=action))
        with self.assertRaises(ValueError):
            bootstrap.check_existing_plan(self.change(address='aws_iam_openid_connect_provider.github[0]'))
        with self.assertRaises(ValueError):
            bootstrap.check_existing_plan(self.change(role='other-role'))

    def test_trust_policy_cannot_change_during_permission_update(self):
        plan = self.change(address='aws_iam_role.github', assume_role_policy='{"Principal":"different"}')
        plan['resource_changes'][0]['change']['before']['assume_role_policy'] = '{"Principal":"existing"}'
        with self.assertRaisesRegex(ValueError, 'confiance'):
            bootstrap.check_existing_plan(plan)

    def test_plan_mode_never_changes_bucket_or_applies_terraform(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        args = SimpleNamespace(state_bucket='existing', region='us-east-2', repository='owner/repo',
                               owner_id='123', repository_id='456')
        state = dict(resources=[dict(type='aws_iam_role', name='github', instances=[dict(attributes=dict(
            name='cafedolbeau-github-production', arn='arn:aws:iam::123456789012:role/cafedolbeau-github-production'))])],
            outputs={'existing_oidc_provider_arn': {'value': 'preserved-oidc'}})
        commands = []
        def run(command, **kwargs):
            commands.append((command, kwargs))
            if 'plan' in command:
                path = next(item[5:] for item in command if item.startswith('-out='))
                Path(path).write_bytes(b'fake-plan')
            return SimpleNamespace(stdout=json.dumps(self.change()))
        with patch.object(bootstrap, 'ROOT', folder), \
                patch.object(bootstrap, 'aws', side_effect=[Mock(), Mock(stdout=json.dumps(state))]) as aws, \
                patch.object(bootstrap.subprocess, 'run', side_effect=run):
            path = bootstrap.plan_existing(args, '123456789012')
        self.assertTrue(path.is_file())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((path.parent / 'state-before.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual([call.args[:2] for call in aws.call_args_list], [('s3api', 'head-bucket'), ('s3', 'cp')])
        self.assertFalse(any('apply' in command for command, _ in commands))
        validator = next(command for command, _ in commands if any('validate-policies.py' in item for item in command))
        self.assertEqual(Path(validator[-1]), path.parent / 'plan.json')
        self.assertTrue(all(settings['env']['TF_VAR_existing_oidc_provider_arn'] == 'preserved-oidc'
                            for _, settings in commands))

    def test_missing_state_or_wrong_account_stops_before_terraform(self):
        args = SimpleNamespace(state_bucket='existing')
        for state in ({}, {'resources': [dict(type='aws_iam_role', name='github', instances=[dict(attributes=dict(
            name='cafedolbeau-github-production', arn='arn:aws:iam::999999999999:role/cafedolbeau-github-production'))])]}):
            with self.subTest(state=state), patch.object(bootstrap, 'aws', side_effect=[
                Mock(), Mock(stdout=json.dumps(state)),
            ]), patch.object(bootstrap.subprocess, 'run') as run:
                with self.assertRaises(ValueError):
                    bootstrap.plan_existing(args, '123456789012')
                run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
