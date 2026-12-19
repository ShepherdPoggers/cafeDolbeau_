"""Recréation EC2 sans suppression, migration ni interruption du pair sain."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'infra/scripts' / f'{name}.py')
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class RecoveryPlanTests(unittest.TestCase):
    def resource(self, address, actions, before=None):
        return dict(address=address, type=address.split('.')[0], mode='managed',
                    change=dict(actions=actions, before=before, after={}))

    def test_one_or_both_missing_ec2_can_be_created_with_original_guard(self):
        for addresses in (['aws_instance.main'], ['aws_instance.second'],
                          ['aws_instance.main', 'aws_instance.second']):
            plan = dict(resource_changes=[self.resource(a, ['create']) for a in addresses])
            module('check-plan').check(plan, 'recover')
            module('check-recovery-plan').check(plan)

    def test_refuses_any_change_outside_creation_of_missing_ec2(self):
        for address, actions, before in (
            ('aws_instance.main', ['delete'], {}),
            ('aws_instance.main', ['delete', 'create'], {}),
            ('aws_instance.main', ['update'], {}),
            ('aws_instance.main', ['create'], {'id': 'existing'}),
            ('aws_db_instance.main', ['create'], None),
            ('aws_db_instance.main', ['update'], {}),
            ('aws_lb.main', ['update'], {}),
            ('aws_ebs_volume.main', ['delete'], {}),
            ('aws_instance.unexpected', ['create'], None),
        ):
            with self.subTest(address=address, actions=actions), self.assertRaises(ValueError):
                module('check-recovery-plan').check(dict(resource_changes=[
                    self.resource(address, actions, before)]))

    def test_recovery_requires_already_opened_v5(self):
        preflight = module('preflight-d5')
        for phase in ('prepare', 'fresh_prepare', 'cutover', 'fresh', 'rolling'):
            previous = dict(instance_id={'value': 'i-one'}, deployment_phase={'value': phase})
            if phase == 'rolling':
                preflight.check_state('recover', previous, {})
            else:
                with self.subTest(phase=phase), self.assertRaises(RuntimeError):
                    preflight.check_state('recover', previous, {})

    def test_preflight_needs_existing_available_rds_without_public_health(self):
        preflight = module('preflight-d5')
        previous = {key: {'value': value} for key, value in dict(instance_id='i-old',
                    deployment_phase='rolling', rds_host='db.example.com', certificate_arn='certificate').items()}
        database = dict(DBInstanceStatus='available', Endpoint={'Address': 'db.example.com'}, BackupRetentionPeriod=1)
        for changes, accepted in (({}, True), ({'DBInstanceStatus': 'failed'}, False),
                                  ({'Endpoint': {'Address': 'different.example.com'}}, False),
                                  ({'BackupRetentionPeriod': 0}, False)):
            responses = [{'Certificate': {'Status': 'ISSUED'}}, {'InstanceTypes': [{'FreeTierEligible': True}]},
                         {'DBEngineVersions': [{}]}, {'OrderableDBInstanceOptions': [{}]},
                         {'DBInstances': [database | changes]}]
            with self.subTest(changes=changes), patch.dict(os.environ, dict(DEPLOY_MODE='recover',
                    TF_VAR_certificate_ready='true', TF_VAR_rds_engine_version='17.9', RESUME_RELEASE='')), \
                    patch.object(Path, 'read_text', side_effect=[json.dumps(previous), '{}']), \
                    patch.object(preflight, 'aws', side_effect=responses), \
                    patch.object(preflight, 'check_public_health') as public:
                if accepted:
                    preflight.main()
                else:
                    with self.assertRaises(RuntimeError):
                        preflight.main()
                public.assert_not_called()

    def test_launcher_resumes_recovery_without_using_rolling(self):
        launcher = module('deployer')
        state = dict(repository='owner/repo', sha='a' * 40, step='done', kind='recover', run=123, run_kind='apply')
        with patch.object(launcher, 'load', return_value=state), \
                patch.object(launcher, 'command', return_value=json.dumps({'nameWithOwner': 'owner/repo'})), \
                patch.object(launcher, 'run_stage') as run, patch.object(launcher, 'save'), \
                patch.dict(os.environ, {'GH_REPO': 'owner/repo'}):
            launcher.main([])
        run.assert_called_once_with(state, 'recover')

    def test_workflow_keeps_terraform_rolling_and_both_plan_guards(self):
        import yaml
        workflow = yaml.safe_load((ROOT / '.github/workflows/deploy.yml').read_text())
        self.assertIn("inputs.mode == 'recover' && 'rolling'", workflow['env']['TF_VAR_deployment_phase'])
        for job in ('plan', 'apply'):
            steps = workflow['jobs'][job]['steps']
            scripts = '\n'.join(step.get('run', '') for step in steps)
            self.assertIn('infra/scripts/check-plan.py', scripts)
            self.assertIn('$D5_SCRIPTS/check-recovery-plan.py', scripts)
            self.assertTrue(any(step.get('with', {}).get('path') == '.recovery-tooling' for step in steps))


class RecoveryCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.coordinator = module('deploy-d5')
        self.outputs = dict(instance_ids=['i-one', 'i-two'], target_group_arn='group', artifact_bucket='private')
        self.events = []
        self.remote = lambda instance, commands: self.events.append(('remote', instance, commands))
        self.call = lambda *args: self.events.append(('aws', *args))
        self.wait = lambda *args: self.events.append(('wait', *args))

    def recover(self, initial, final=None):
        health = Mock(side_effect=[set(initial), set(final if final is not None else ['i-one', 'i-two'])])
        self.coordinator.deploy(self.outputs, 'a' * 40 + '-1-1', 'recover', self.remote,
                                self.call, self.wait, health)

    def test_each_single_loss_preserves_healthy_peer(self):
        for survivor in ('i-one', 'i-two'):
            self.events.clear()
            self.recover([survivor])
            missing = next(i for i in self.outputs['instance_ids'] if i != survivor)
            survivor_commands = [e[2] for e in self.events if e[:2] == ('remote', survivor)]
            self.assertEqual(len(survivor_commands), 1)
            self.assertIn('current/version.txt', survivor_commands[0])
            changes = [e for e in self.events if e[0] == 'aws']
            self.assertEqual(len(changes), 2)
            self.assertTrue(all(f'Id={missing},Port=8080' in e for e in changes))
            self.assert_no_database_write()

    def assert_no_database_write(self):
        commands = '\n'.join(e[2] for e in self.events if e[0] == 'remote')
        self.assertNotIn('bash deploy-d5.sh migrate', commands)
        self.assertNotIn('require-empty', commands)
        self.assertNotIn('bash cutover-d5.sh', commands)
        self.assertIn("WHERE app =", commands)
        self.assertIn('d5_deployment', commands)

    def test_both_lost_restores_first_before_second_and_never_migrates(self):
        self.recover([])
        ready = self.events.index(('wait', 'group', 'i-one', 'target-in-service'))
        second_activation = next(i for i, e in enumerate(self.events)
                                 if e[:2] == ('remote', 'i-two') and e[2].endswith('activate'))
        self.assertLess(ready, second_activation)
        self.assert_no_database_write()
        for event in self.events:
            if event[0] == 'remote':
                subprocess.run(['sh', '-n'], input=event[2], text=True, check=True, capture_output=True)

    def test_failed_first_recovery_never_activates_second(self):
        def fail(group, instance, state):
            if state == 'target-in-service':
                raise RuntimeError('unhealthy')
        self.wait = fail
        with self.assertRaises(RuntimeError):
            self.recover([])
        self.assertFalse(any(e[:2] == ('remote', 'i-two') and e[2].endswith('activate') for e in self.events))

    def test_failed_version_check_stops_before_drain(self):
        def fail(instance, command):
            if 'current/version.txt' in command or 'd5_deployment' in command:
                raise RuntimeError('wrong release')
        self.remote = fail
        for initial in ([], ['i-one']):
            with self.subTest(initial=initial), self.assertRaises(RuntimeError):
                self.recover(initial)
        self.assertFalse(any(e[0] == 'aws' for e in self.events))

    def test_final_health_requires_both_current_instances(self):
        with self.assertRaises(RuntimeError):
            self.recover([], final=['i-one'])

    def test_noop_when_both_healthy_only_checks_versions(self):
        self.recover(['i-one', 'i-two'])
        self.assertEqual(len(self.events), 2)
        self.assertTrue(all(e[0] == 'remote' and 'current/version.txt' in e[2] for e in self.events))


if __name__ == '__main__':
    unittest.main()
