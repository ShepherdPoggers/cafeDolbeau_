import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('watch_deployment', ROOT / 'infra/scripts/suivre-deploiement.py')
watch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(watch)


class RepositorySelectionTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(folder)
        self.enterContext(patch.object(watch, 'ROOT', self.root))
        self.enterContext(patch.dict(os.environ, {}, clear=True))

    def test_exported_repo_is_used_in_all_deployment_calls(self):
        self.enterContext(patch.dict(os.environ, {'GH_REPO': 'Nyx-Akuma/cafeDolbeau_'}))
        with patch.object(watch.uuid, 'uuid4', return_value=SimpleNamespace(hex='token')), \
                patch.object(watch.subprocess, 'run', side_effect=[
                    None,
                    SimpleNamespace(stdout=json.dumps([{'databaseId': 123, 'displayTitle': 'Déployer sur EC2 · main · token'}])),
                    SimpleNamespace(returncode=0), SimpleNamespace(stdout=''),
                ]) as run:
            self.assertEqual(watch.main(['--lancer']), 0)
        self.assertEqual(run.call_count, 4)
        for call in run.call_args_list:
            self.assertEqual(call.args[0][-2:], ['--repo', 'Nyx-Akuma/cafeDolbeau_'])
            self.assertEqual(call.kwargs['cwd'], self.root)
            self.assertNotIn('unrelated secret', str(call))

    def test_github_repo_takes_priority_over_legacy_guide_variable(self):
        with patch.dict(os.environ, {'GH_REPO': 'explicit/fork', 'CAFE_REPO': 'guide/fork'}):
            self.assertEqual(watch.configured_repo(), 'explicit/fork')
        with patch.dict(os.environ, {'CAFE_REPO': 'guide/fork'}):
            self.assertEqual(watch.configured_repo(), 'guide/fork')

    def test_no_explicit_repo_preserves_cli_default(self):
        with patch.object(watch.subprocess, 'run') as run:
            watch.gh('run', 'watch', '123')
        self.assertEqual(run.call_args.args[0], ['gh', 'run', 'watch', '123'])

    def test_no_private_configuration_file_is_read(self):
        with patch.object(Path, 'read_text', side_effect=AssertionError('Lecture interdite')):
            self.assertIsNone(watch.configured_repo())
        self.assertNotIn('SECRET_KEY', os.environ)

    def test_invalid_repository_setting_stops_before_github_call(self):
        with patch.dict(os.environ, {'GH_REPO': 'owner/fork extra'}), \
                patch.object(watch.subprocess, 'run') as run:
            with self.assertRaises(ValueError):
                watch.main(['--lancer'])
        run.assert_not_called()


class DeploymentSummaryTests(unittest.TestCase):
    def setUp(self):
        # Les tests de suivi ne doivent jamais consulter la configuration privée
        # du clone réel, même lorsqu'ils simulent les appels GitHub.
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(watch, 'ROOT', Path(folder)))
        self.enterContext(patch.dict(os.environ, {'GH_REPO': '', 'CAFE_REPO': ''}))

    def test_d5_options_are_sent_to_workflow(self):
        title = 'Déployer sur EC2 · immutable-sha · unique-token'
        with patch.object(watch.uuid, 'uuid4', return_value=SimpleNamespace(hex='unique-token')), \
                patch.object(watch, 'gh', side_effect=[
                    None, SimpleNamespace(stdout=json.dumps([{'databaseId': 42, 'displayTitle': title}])),
                ]) as gh:
            self.assertEqual(watch.launch('immutable-sha', mode='rolling', apply=True, confirm_open=True,
                                         plan_run_id=12, approved_digest='b' * 64), 42)
        self.assertEqual(gh.call_args_list[0].args, (
            'workflow', 'run', 'deploy.yml', '--ref', 'main', '-f', 'ref=immutable-sha',
            '-f', 'suivi_id=unique-token', '-f', 'mode=rolling', '-f', 'apply=true',
            '-f', 'plan_run_id=12', '-f', 'approved_digest=' + 'b' * 64, '-f', 'confirm_open=true'))

    def test_transient_log_error_is_retried(self):
        error = subprocess.CalledProcessError(1, 'gh', stderr='HTTP 502: Server Error')
        with patch.object(watch, 'configured_repo', return_value=None), \
                patch.object(watch.time, 'sleep') as sleep, \
                patch.object(watch.subprocess, 'run', side_effect=[
                    error, SimpleNamespace(stdout='logs'),
                ]) as run:
            result = watch.gh('run', 'view', '123', '--log', capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout, 'logs')
        self.assertEqual(run.call_count, 2)
        sleep.assert_called_once_with(3)

    def test_permanent_error_and_dispatch_are_never_retried(self):
        cases = [(('run', 'view', '123'), 'HTTP 404: Not Found'),
                 (('workflow', 'run', 'deploy.yml'), 'HTTP 502: Server Error')]
        for args, message in cases:
            with self.subTest(args=args), \
                    patch.object(watch, 'configured_repo', return_value=None), \
                    patch.object(watch.time, 'sleep') as sleep, \
                    patch.object(watch.subprocess, 'run', side_effect=
                                 subprocess.CalledProcessError(1, 'gh', stderr=message)) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    watch.gh(*args, capture_output=True, text=True, check=True)
                run.assert_called_once()
                sleep.assert_not_called()

    def test_persistent_log_error_shows_resume_command(self):
        with patch.object(watch, 'gh', side_effect=[
            SimpleNamespace(returncode=0), subprocess.CalledProcessError(1, 'gh'),
        ]):
            with self.assertRaisesRegex(SystemExit, 'suivre-deploiement.py 123'):
                watch.main(['123'])

    def test_launch_waits_for_its_own_run(self):
        title = 'Déployer sur EC2 · feature/test · unique-token'
        with patch.object(watch.uuid, 'uuid4', return_value=SimpleNamespace(hex='unique-token')), \
                patch.object(watch.time, 'sleep') as sleep, \
                patch.object(watch, 'gh', side_effect=[
                    None,
                    SimpleNamespace(stdout=json.dumps([{'databaseId': 1, 'displayTitle': 'another run'}])),
                    SimpleNamespace(stdout=json.dumps([{'databaseId': 1, 'displayTitle': 'another run'},
                                                      {'databaseId': 2, 'displayTitle': title}])),
                    SimpleNamespace(returncode=0), SimpleNamespace(stdout=''),
                ]) as gh:
            self.assertEqual(watch.main(['--lancer', '--ref', 'feature/test']), 0)
        self.assertEqual(gh.call_args_list[0].args, (
            'workflow', 'run', 'deploy.yml', '--ref', 'main', '-f', 'ref=feature/test',
            '-f', 'suivi_id=unique-token'))
        self.assertEqual(gh.call_args_list[3].args, ('run', 'watch', '2', '--exit-status'))
        sleep.assert_called_once_with(2)

    def test_invalid_launch_arguments_do_not_call_github(self):
        for arguments in [['--lancer', '123'], ['--ref', 'feature/test'], ['--apply'],
                          ['--lancer', '--confirm-open'], ['--lancer', '--mode', 'rolling', '--resume-release', 'x']]:
            with self.subTest(arguments=arguments), patch.object(watch, 'gh') as gh:
                with self.assertRaises(SystemExit):
                    watch.main(arguments)
                gh.assert_not_called()

    def test_failed_dispatch_does_not_watch_previous_run(self):
        with patch.object(watch, 'gh', side_effect=subprocess.CalledProcessError(1, 'gh')) as gh:
            with self.assertRaises(subprocess.CalledProcessError):
                watch.main(['--lancer'])
        gh.assert_called_once()

    def test_dispatch_timeout_does_not_trigger_again(self):
        with patch.object(watch.time, 'monotonic', side_effect=[0, 121]), \
                patch.object(watch, 'gh') as gh:
            with self.assertRaisesRegex(SystemExit, 'Pipeline déclenché'):
                watch.launch('main')
        gh.assert_called_once()

    def test_extracts_output_without_commands_or_other_steps(self):
        log = '\n'.join([
            'deploy\tDNS EC2 : ec2-example\t2026-11-20T20:00:00Z print(command)',
            'deploy\tDNS EC2 : ec2-example\t2026-11-20T20:00:01.123Z DNS public EC2 : ec2-example',
            'deploy\tDNS EC2 : ec2-example\t2026-11-20T20:00:02Z python3 infra/scripts/transferer-postgres.py --host ubuntu@ec2-example',
            'deploy\tAutre étape\t2026-11-20T20:00:03Z EC2 : unrelated',
        ])
        self.assertEqual(watch.summary_lines(log), [
            'DNS public EC2 : ec2-example',
            'python3 infra/scripts/transferer-postgres.py --host ubuntu@ec2-example',
        ])

    def test_latest_run_is_used_for_watch_and_logs(self):
        with patch.object(watch, 'gh', side_effect=[
            SimpleNamespace(stdout='[{"databaseId": 123}]'),
            SimpleNamespace(returncode=0), SimpleNamespace(stdout=''),
        ]) as gh:
            self.assertEqual(watch.main([]), 0)
        self.assertIn('--branch', gh.call_args_list[0].args)
        self.assertEqual(gh.call_args_list[1].args, ('run', 'watch', '123', '--exit-status'))
        self.assertEqual(gh.call_args_list[2].args, ('run', 'view', '123', '--log'))

    def test_explicit_run_retains_failure_status(self):
        with patch.object(watch, 'gh', side_effect=[
            SimpleNamespace(returncode=1), SimpleNamespace(stdout=''),
        ]) as gh:
            self.assertEqual(watch.main(['456']), 1)
        self.assertEqual(gh.call_count, 2)


if __name__ == '__main__':
    unittest.main()
