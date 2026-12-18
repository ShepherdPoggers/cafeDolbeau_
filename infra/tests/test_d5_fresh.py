"""Installation sans D4 : refus des états existants et absence d'import implicite."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

ROOT = Path(__file__).resolve().parents[2]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'infra/scripts' / f'{name}.py')
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class FreshStateTests(unittest.TestCase):
    def test_aws_failure_identifies_permission_or_session_without_leaking_details(self):
        preflight = module('preflight-d5')
        for code, expected in [('AccessDenied', 'bootstrap D5'), ('ExpiredToken', 'renouvelée'),
                               ('ThrottlingException', 'ThrottlingException')]:
            response = Mock(returncode=1, stderr=f'An error occurred ({code}) when calling operation: private-marker')
            with self.subTest(code=code), patch.object(preflight.subprocess, 'run', return_value=response):
                with self.assertRaises(RuntimeError) as raised:
                    preflight.aws('rds', 'describe-db-engine-versions')
                self.assertIn(expected, str(raised.exception))
                self.assertNotIn('private-marker', str(raised.exception))

    def test_empty_state_allowed_only_for_fresh_preparation(self):
        preflight = module('preflight-d5')
        preflight.check_state('fresh_prepare', {}, {})
        for mode in ('prepare', 'cutover', 'fresh', 'rolling'):
            with self.subTest(mode=mode), self.assertRaises(RuntimeError):
                preflight.check_state(mode, {}, {})

    def test_existing_resources_without_outputs_are_refused_including_child_modules(self):
        resource = {'mode': 'managed', 'address': 'aws_instance.main'}
        for root in ({'resources': [resource]}, {'child_modules': [{'resources': [resource]}]}):
            with self.subTest(root=root), self.assertRaisesRegex(RuntimeError, 'état existant'):
                module('preflight-d5').check_state('fresh_prepare', {}, {'values': {'root_module': root}})

    def test_existing_d4_and_live_d5_never_become_fresh(self):
        preflight = module('preflight-d5')
        for phase in ('prepare', 'cutover', 'fresh', 'rolling'):
            previous = {'instance_id': {'value': 'i-source'}, 'deployment_phase': {'value': phase}}
            for mode in ('fresh_prepare', 'fresh'):
                with self.subTest(phase=phase, mode=mode), self.assertRaises(RuntimeError):
                    preflight.check_state(mode, previous, {})

    def test_fresh_prepare_can_continue_to_listener_or_initialization(self):
        previous = {'instance_id': {'value': 'i-one'}, 'deployment_phase': {'value': 'fresh_prepare'}}
        for mode in ('fresh_prepare', 'fresh'):
            module('preflight-d5').check_state(mode, previous, {})
        with self.assertRaises(RuntimeError):
            module('preflight-d5').check_state('prepare', previous, {})

    def test_original_disk_and_database_protections_apply_in_every_new_phase(self):
        check = module('check-plan').check
        for mode in ('fresh_prepare', 'fresh'):
            for kind in ('aws_instance', 'aws_ebs_volume', 'aws_volume_attachment', 'aws_db_instance'):
                for action in (['delete'], ['delete', 'create']):
                    plan = {'resource_changes': [{'type': kind, 'address': kind + '.main',
                                                 'change': {'actions': action}}]}
                    with self.subTest(mode=mode, kind=kind, action=action), self.assertRaises(ValueError):
                        check(plan, mode)

    def test_fresh_preparation_allows_creation_but_not_modification_of_existing_ec2(self):
        check = module('check-plan').check
        for action in ('create', 'no-op', 'update'):
            plan = {'resource_changes': [{'type': 'aws_instance', 'address': 'aws_instance.main',
                                         'change': {'actions': [action]}}]}
            if action == 'update':
                with self.assertRaises(ValueError):
                    check(plan, 'fresh_prepare')
            else:
                check(plan, 'fresh_prepare')

    def test_first_opening_after_fresh_requires_explicit_confirmation(self):
        preflight = module('preflight-d5')
        previous = {key: {'value': value} for key, value in dict(instance_id='i-one',
                    deployment_phase='fresh', rds_host='database.example.com',
                    certificate_arn='certificate', target_group_arn='group').items()}
        responses = [{'Certificate': {'Status': 'ISSUED'}}, {'InstanceTypes': [{'FreeTierEligible': True}]},
                     {'DBEngineVersions': [{}]}, {'OrderableDBInstanceOptions': [{}]},
                     {'TargetHealthDescriptions': [{'TargetHealth': {'State': 'healthy'}}] * 2}]
        public = MagicMock()
        public.__enter__.return_value.status = 200
        public.__enter__.return_value.headers = {'X-Cafe-Release': 'a' * 40}
        for confirmed in ('false', 'true'):
            with self.subTest(confirmed=confirmed), patch.dict(os.environ, {
                'DEPLOY_MODE': 'rolling', 'TF_VAR_certificate_ready': 'true', 'RESUME_RELEASE': '',
                'TF_VAR_rds_engine_version': '17.9', 'PUBLIC_DOMAIN': 'cafe.example.com',
                'CONFIRM_OPEN': confirmed,
            }), patch.object(Path, 'read_text', side_effect=[json.dumps(previous), '{}']), \
                    patch.object(preflight, 'aws', side_effect=responses), \
                    patch.object(preflight, 'urlopen', return_value=public):
                if confirmed == 'false':
                    with self.assertRaisesRegex(RuntimeError, 'explicitement'):
                        preflight.main()
                else:
                    preflight.main()

    def test_workflow_passes_complete_state_and_skips_builds_during_fresh_preparation(self):
        workflow = (ROOT / '.github/workflows/deploy.yml').read_text()
        for job in ('plan', 'apply'):
            scripts = re.search(r'^  ' + job + r':\n(.*?)(?=^  \w+:\n|\Z)',
                                workflow, re.MULTILINE | re.DOTALL).group(1)
            self.assertIn('show -json > .deploy/state-before.json', scripts)
            self.assertLess(scripts.index('show -json > .deploy/state-before.json'), scripts.index('preflight-d5.py'))
        for name in ('Préparer les images et la configuration communes', 'Déployer successivement les deux instances',
                     'Vérifier HTTPS, la version et le cache'):
            step = workflow.split('      - name: ' + name + '\n', 1)[1].split('\n      - ', 1)[0]
            self.assertIn("inputs.mode != 'fresh_prepare'", step.split('        if: ', 1)[1].splitlines()[0])
        transfer = workflow.split('      - name: Transférer D4 vers RDS avant le changement EC2\n', 1)[1]
        self.assertEqual(transfer.split('        if: ', 1)[1].splitlines()[0], "inputs.mode == 'cutover'")


class FreshCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.coordinator = module('deploy-d5')
        self.outputs = dict(instance_ids=['i-one', 'i-two'], target_group_arn='group', artifact_bucket='private')
        self.events = []

    def deploy(self, remote=None):
        self.coordinator.deploy(self.outputs, 'a' * 40 + '-1-1', 'fresh',
                                remote or (lambda instance, command: self.events.append((instance, command))),
                                Mock(), Mock(), lambda group: {'i-one', 'i-two'})

    def test_empty_database_checked_before_one_migration_and_both_activations(self):
        self.deploy()
        commands = [command for _, command in self.events]
        self.assertEqual(sum(command.endswith(' migrate') for command in commands), 1)
        self.assertEqual(sum(command.endswith(' activate') for command in commands), 2)
        empty = next(i for i, command in enumerate(commands) if command.endswith(' require-empty'))
        migration = next(i for i, command in enumerate(commands) if command.endswith(' migrate'))
        activation = next(i for i, command in enumerate(commands) if command.endswith(' activate'))
        self.assertLess(empty, migration)
        self.assertLess(migration, activation)
        self.assertNotIn('cutover-d5.sh', '\n'.join(commands))
        self.assertNotIn('cutover-verified', '\n'.join(commands))

    def test_nonempty_database_aborts_before_migrations_or_target_changes(self):
        def remote(instance, command):
            self.events.append((instance, command))
            if command.endswith(' require-empty'):
                raise RuntimeError('Base non vide')
        call = Mock()
        with self.assertRaisesRegex(RuntimeError, 'non vide'):
            self.coordinator.deploy(self.outputs, 'a' * 40 + '-1-1', 'fresh', remote, call, Mock(), Mock())
        call.assert_not_called()
        self.assertFalse(any(command.endswith(' migrate') for _, command in self.events))

    def test_fresh_cannot_invoke_transfer_or_resume(self):
        for options in (dict(transfer_only=True), dict(resume=True)):
            remote = Mock()
            with self.assertRaises(ValueError):
                self.coordinator.deploy(self.outputs, 'a' * 40 + '-1-1', 'fresh', remote, **options)
            remote.assert_not_called()


class EmptyDatabaseShellTests(unittest.TestCase):
    def test_empty_nonempty_and_unreachable_database(self):
        for output, status, accepted in [('0', 0, True), ('1', 0, False), ('', 42, False)]:
            with self.subTest(output=output, status=status), tempfile.TemporaryDirectory() as temporary:
                folder = Path(temporary)
                binaries = folder / 'bin'
                binaries.mkdir()
                docker = binaries / 'docker'
                docker.write_text('#!/bin/sh\nprintf "%s\\n" "$TEST_COUNT"\nexit "$TEST_STATUS"\n')
                docker.chmod(0o755)
                script = (ROOT / 'infra/scripts/deploy-d5.sh').read_text().replace('/opt/cafedolbeau', str(folder))
                (folder / 'deploy-d5.sh').write_text(script)
                result = subprocess.run(['bash', str(folder / 'deploy-d5.sh'), 'require-empty'],
                                        capture_output=True, text=True,
                                        env=os.environ | {'PATH': f'{binaries}:{os.environ["PATH"]}',
                                                          'TEST_COUNT': output, 'TEST_STATUS': str(status)})
                self.assertEqual(result.returncode == 0, accepted, result.stderr)

    def test_fresh_configuration_keeps_maintenance_until_opening(self):
        prepare = module('prepare-d5')
        # Arrêter après construction du contenu, sans lancer Docker ni lire de fichier privé.
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            environment = dict(SECRET_KEY='s' * 64, POSTGRES_PASSWORD='p' * 64,
                               PUBLIC_DOMAIN='cafe.example.com', IMAGE_TAG='a' * 40,
                               POSTGRES_HOST='database.example.com', DEPLOY_MODE='fresh')
            with patch.dict(os.environ, environment), patch.object(prepare.shutil, 'copyfile', side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    prepare.prepare(folder)
            self.assertIn('D5_MAINTENANCE="1"', (folder / 'runtime.conf').read_text())


if __name__ == '__main__':
    unittest.main()
