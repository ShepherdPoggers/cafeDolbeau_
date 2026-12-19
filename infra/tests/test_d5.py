import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'infra/scripts' / f'{name}.py')
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class RDSProtectionTests(unittest.TestCase):
    def test_prepare_refuses_drift_that_would_change_source_instance(self):
        plan = {'resource_changes': [{'type': 'aws_instance', 'address': 'aws_instance.main',
                                     'change': {'actions': ['update'], 'before': {}, 'after': {}}}]}
        with self.assertRaisesRegex(ValueError, 'source D4'):
            module('check-plan').check(plan, phase='prepare')

    def plan(self, **changes):
        values = dict(publicly_accessible=False, deletion_protection=True, storage_encrypted=True,
                      backup_retention_period=1, skip_final_snapshot=False)
        values.update(changes)
        return {'resource_changes': [{'type': 'aws_db_instance', 'address': 'aws_db_instance.main',
                                     'change': {'actions': ['update'], 'after': values}}]}

    def test_protected_database_is_allowed(self):
        module('check-plan').check(self.plan())

    def test_longer_retention_remains_allowed(self):
        module('check-plan').check(self.plan(backup_retention_period=7))

    def test_each_weakened_protection_is_refused(self):
        for change in (dict(publicly_accessible=True), dict(deletion_protection=False),
                       dict(storage_encrypted=False), dict(backup_retention_period=0),
                       dict(backup_retention_period=None), dict(backup_retention_period=-1),
                       dict(skip_final_snapshot=True), dict(deletion_protection=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                module('check-plan').check(self.plan(**change))

    def test_unknown_retention_is_refused(self):
        plan = self.plan()
        del plan['resource_changes'][0]['change']['after']['backup_retention_period']
        with self.assertRaises(ValueError):
            module('check-plan').check(plan)

    def test_rds_delete_and_replacement_are_refused(self):
        for actions in (['delete'], ['delete', 'create'], ['create', 'delete']):
            plan = self.plan()
            plan['resource_changes'][0]['change']['actions'] = actions
            with self.assertRaises(ValueError):
                module('check-plan').check(plan)


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.deployment = module('deploy-d5')
        self.outputs = dict(instance_ids=['i-one', 'i-two'], target_group_arn='group', artifact_bucket='private')
        self.events = []
        self.remote = lambda instance, commands: self.events.append(('remote', instance, commands))
        self.call = lambda *args: self.events.append(('aws', *args))
        self.wait = lambda *args: self.events.append(('wait', *args))
        self.healthy = lambda group: {'i-one', 'i-two'}

    def deploy(self, **kwargs):
        self.deployment.deploy(self.outputs, 'a' * 40 + '-1-1', 'rolling', self.remote, self.call,
                               self.wait, self.healthy, **kwargs)

    def test_one_migration_before_drain_then_wait_before_second_target(self):
        self.deploy()
        migrations = [e for e in self.events if e[0] == 'remote' and e[2].endswith('migrate')]
        self.assertEqual(len(migrations), 1)
        first_drain = next(i for i, e in enumerate(self.events) if e[:3] == ('aws', 'elbv2', 'deregister-targets'))
        self.assertLess(self.events.index(migrations[0]), first_drain)
        first_ready = self.events.index(('wait', 'group', 'i-one', 'target-in-service'))
        second_drain = next(i for i, e in enumerate(self.events) if e[:3] == ('aws', 'elbv2', 'deregister-targets') and 'Id=i-two,Port=8080' in e)
        self.assertLess(first_ready, second_drain)

    def test_failed_migration_never_drains_any_target(self):
        original = self.remote
        def fail(instance, command):
            original(instance, command)
            if command.endswith('migrate'):
                raise RuntimeError('migration refusée')
        self.remote = fail
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.assertFalse(any(e[0] == 'aws' for e in self.events))

    def test_first_target_failing_health_never_touches_second(self):
        def fail(group, instance, state):
            if state == 'target-in-service':
                raise RuntimeError('cible malsaine')
        self.wait = fail
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.assertFalse(any(e[:3] == ('aws', 'elbv2', 'deregister-targets') and 'Id=i-two,Port=8080' in e for e in self.events))

    def test_unhealthy_peer_refuses_rollout(self):
        self.healthy = lambda group: {'i-one'}
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.assertEqual(self.events, [])

    def test_cutover_resume_never_downloads_over_existing_configuration(self):
        self.deployment.deploy(self.outputs, 'a' * 40 + '-1-1', 'cutover', self.remote, self.call,
                               self.wait, self.healthy, transfer_only=True, resume=True)
        commands = '\n'.join(e[2] for e in self.events if e[0] == 'remote')
        self.assertNotIn('aws s3 cp', commands)
        self.assertNotIn('bash cutover-d5.sh', commands)
        self.assertIn('test -s cutover-verified.txt', commands)


class D5ConfigurationTests(unittest.TestCase):
    def prepare(self, secrets=None):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for source in ('docker/compose.d5.yaml', 'docker/compose.d5-source.yaml', 'infra/scripts/deploy-d5.sh',
                       'infra/scripts/cutover-d5.sh', 'infra/scripts/evidence-counts.psql'):
            target = folder / source
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / source).read_bytes())
        values = dict(SECRET_KEY='test-unique-' * 5, POSTGRES_PASSWORD='p' * 40, IMAGE_TAG='a' * 40,
                      PUBLIC_DOMAIN='cafe.example.com', POSTGRES_HOST='test.rds.amazonaws.com', DEPLOY_MODE='cutover')
        result = subprocess.run(['python3', str(ROOT / 'infra/scripts/prepare-d5.py')], cwd=folder,
                                env=os.environ | values | (secrets or {}), capture_output=True, text=True)
        return folder, result

    def test_config_shares_secrets_uses_rds_and_only_publishes_proxy(self):
        folder, result = self.prepare({'SECRET_KEY': 'x' * 32 + '''$HOME ${VAR} "quote" 'apos' \\path #comment'''})
        self.assertEqual(result.returncode, 0, result.stderr)
        path = folder / '.deploy/d5/runtime.conf'
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        config = json.loads(subprocess.check_output(['docker', 'compose', '--env-file', str(path),
                            '-f', str(folder / '.deploy/d5/compose.yaml'), '--profile', 'tools', 'config', '--format', 'json']))
        services = config['services']
        self.assertEqual(set(services), {'app', 'proxy', 'tools', 'dbtools'})
        self.assertEqual(services['app']['environment'], services['tools']['environment'])
        self.assertEqual(services['app']['environment']['POSTGRES_HOST'], 'test.rds.amazonaws.com')
        self.assertEqual(services['app']['environment']['DJANGO_LOAD_DOTENV'], 'false')
        self.assertEqual(services['dbtools']['environment']['PGSSLMODE'], 'verify-full')
        self.assertEqual(services['proxy']['environment']['D5_MAINTENANCE'], '1')
        self.assertEqual([p['target'] for p in services['proxy']['ports']], [8080])
        self.assertTrue(all('ports' not in services[s] for s in ('app', 'tools', 'dbtools')))
        self.assertNotIn('migrate', json.dumps(services['app']))

    def test_invalid_private_config_stops_without_disclosing_secret(self):
        marker = 'secret-with-newline-not-to-be-disclosed\n'
        folder, result = self.prepare({'SECRET_KEY': marker * 2})
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('secret-with-newline', result.stdout + result.stderr)
        self.assertFalse((folder / '.deploy/d5/runtime.conf').exists())


class PolicyValidationTests(unittest.TestCase):
    def test_access_analyzer_failure_blocks_attachment(self):
        validator = module('validate-policies')
        plan = {'planned_values': {'root_module': {'resources': [
            {'type': 'aws_iam_role_policy', 'address': 'policy', 'values': {'policy': '{"Version":"2012-10-17"}'}}]}}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'plan.json'
            path.write_text(json.dumps(plan))
            with patch('sys.argv', ['validate-policies', str(path)]), \
                    patch.object(validator.subprocess, 'run', return_value=Mock(returncode=1)):
                with self.assertRaisesRegex(SystemExit, 'NOT validated'):
                    validator.main()


class HTTPSVerificationTests(unittest.TestCase):
    def test_wrong_version_maintenance_or_cache_is_refused(self):
        verifier = module('verify-d5')
        for overrides, accepted in (({}, True), ({'X-Cafe-Release': 'b' * 40}, False),
                                    ({'X-Cafe-Maintenance': '1'}, False), ({'Cache-Control': 'public'}, False),
                                    ({'CF-Cache-Status': 'HIT'}, False)):
            headers = {'X-Cafe-Release': 'a' * 40, 'X-Cafe-Maintenance': '0', 'Cache-Control': 'no-store'} | overrides
            response = Mock(status=200)
            response.getheader.side_effect = lambda key, default=None: headers.get(key, default)
            response.read.return_value = b'{"status": "ok"}'
            connection = Mock()
            connection.getresponse.return_value = response
            with self.subTest(overrides=overrides), patch.object(verifier.http.client, 'HTTPSConnection', return_value=connection):
                if accepted:
                    verifier.check('cafe.example.com', 'a' * 40, '0', 'alb.example.com')
                else:
                    with self.assertRaises(RuntimeError):
                        verifier.check('cafe.example.com', 'a' * 40, '0')
                connection.close.assert_called_once()
                self.assertEqual(connection.request.call_args.kwargs['headers']['User-Agent'],
                                 'CafeDolbeau-Deployment/1.0')


if __name__ == '__main__':
    unittest.main()
