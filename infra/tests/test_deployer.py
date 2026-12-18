import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('deployer', ROOT / 'infra/scripts/deployer.py')
deploy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy)
SHA = 'a' * 40


class ConfirmationTests(unittest.TestCase):
    def test_enter_accepts_each_confirmation(self):
        for word in ('APPLIQUER', 'DEPLOYER', 'RECALCULER', 'BASCULER', 'OUVRIR',
                     'ISSUED', 'DNS-VERIFIE', 'INITIALISER'):
            with self.subTest(word=word), patch('builtins.input', return_value='') as prompt:
                deploy.confirm('Vérification effectuée ?', word)
                self.assertIn('Entrée pour continuer', prompt.call_args.args[0])
                prompt.assert_called_once()

    def test_explicit_agreement_accepts_case_and_whitespace(self):
        for answer in ('APPLIQUER', ' appliquer ', 'Oui', ' o ', '  '):
            with self.subTest(answer=answer), patch('builtins.input', return_value=answer):
                deploy.confirm('Plan relu ?', 'APPLIQUER')

    def test_explicit_refusal_stops(self):
        for answer in ('non', 'NON', ' n '):
            with self.subTest(answer=answer), patch('builtins.input', return_value=answer):
                with self.assertRaisesRegex(SystemExit, 'sans options'):
                    deploy.confirm('Plan relu ?', 'APPLIQUER')

    def test_invalid_answer_reprompts_without_accepting(self):
        with patch('builtins.input', side_effect=['applquer', 'non']) as prompt, \
                patch('builtins.print') as message:
            with self.assertRaises(SystemExit):
                deploy.confirm('Plan relu ?', 'APPLIQUER')
        self.assertEqual(prompt.call_count, 2)
        self.assertIn('Réponse non reconnue', message.call_args.args[0])

    def test_eof_and_interrupt_never_approve(self):
        for error in (EOFError, KeyboardInterrupt):
            with self.subTest(error=error), patch('builtins.input', side_effect=error):
                with self.assertRaises(error):
                    deploy.confirm('Plan relu ?', 'APPLIQUER')


class LauncherTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / 'parcours.json'
        self.enterContext(patch.object(deploy, 'STATE', self.path))
        self.enterContext(patch.object(deploy, 'approve_plan', return_value='b' * 64))

    def state(self, step='prepare', **extra):
        return dict(repository='owner/repo', sha=SHA, step=step, **extra)

    def test_initial_orders_phases_and_keeps_same_sha(self):
        state = self.state()
        with patch.object(deploy, 'confirm'), patch.object(deploy, 'set_variable') as setting, \
                patch.object(deploy.suivi, 'launch', return_value=123) as launch, \
                patch.object(deploy.suivi, 'main', return_value=0):
            deploy.initial(state)
        self.assertEqual([call.kwargs['mode'] for call in launch.call_args_list],
                         ['prepare', 'prepare', 'prepare', 'prepare', 'cutover', 'cutover', 'rolling', 'rolling'])
        self.assertTrue(all(call.args == (SHA,) for call in launch.call_args_list))
        self.assertEqual([call.kwargs['apply'] for call in launch.call_args_list], [False, True] * 4)
        self.assertEqual([call.kwargs['confirm_open'] for call in launch.call_args_list], [False] * 6 + [True] * 2)
        setting.assert_called_once_with('owner/repo', 'ACM_READY', 'true')
        self.assertEqual(deploy.load('owner/repo')['step'], 'done')

    def failed_preparation(self):
        return self.state(kind='initial', run=456, run_kind='apply', plan_run=123,
                          approved_digest='b' * 64)

    def failed_run(self, **changes):
        return dict(status='completed', conclusion='failure', event='workflow_dispatch',
                    head_branch='main', path='.github/workflows/deploy.yml', head_sha=SHA, **changes)

    def test_replan_archives_progress_and_requires_new_plan_and_approval(self):
        state = self.failed_preparation()
        deploy.save(state)
        with patch.object(deploy, 'command', return_value=json.dumps(self.failed_run())), \
                patch.object(deploy, 'check_remote_workflow'), patch.object(deploy, 'confirm'), \
                patch.object(deploy.suivi, 'launch') as launch:
            result = deploy.replan_preparation(state)
        self.assertEqual(json.loads((self.path.parent / result['previous_progress']).read_text()), state)
        self.assertEqual(result['sha'], SHA)
        self.assertFalse({'run', 'plan_run', 'approved_digest', 'run_kind'} & result.keys())
        launch.assert_not_called()
        with patch.object(deploy.suivi, 'launch', return_value=789) as launch, \
                patch.object(deploy.suivi, 'main', return_value=0):
            deploy.run_stage(result, 'prepare')
        self.assertEqual([call.kwargs['apply'] for call in launch.call_args_list], [False, True])
        self.assertEqual(launch.call_args.kwargs['plan_run_id'], 789)

    def test_replan_rejects_cutover_unknown_dispatch_and_other_modes(self):
        for changes in (dict(step='cutover'), dict(kind='rolling'), dict(dispatching=True),
                        dict(run_kind='plan')):
            state = self.failed_preparation() | changes
            with self.subTest(changes=changes), patch.object(deploy, 'command') as command:
                with self.assertRaises(ValueError):
                    deploy.replan_preparation(state)
                command.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_replan_rejects_active_successful_or_unrelated_run(self):
        for changes in (dict(status='in_progress'), dict(conclusion='success'),
                        dict(head_sha='c' * 40), dict(path='other.yml')):
            run = self.failed_run() | changes
            with self.subTest(changes=changes), \
                    patch.object(deploy, 'command', return_value=json.dumps(run)):
                with self.assertRaises(ValueError):
                    deploy.replan_preparation(self.failed_preparation())
        self.assertFalse(self.path.exists())

    def test_replan_refusal_keeps_failed_run_and_approval(self):
        state = self.failed_preparation()
        deploy.save(state)
        with patch.object(deploy, 'command', return_value=json.dumps(self.failed_run())), \
                patch.object(deploy, 'check_remote_workflow'), \
                patch.object(deploy, 'confirm', side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                deploy.replan_preparation(state)
        self.assertEqual(deploy.load('owner/repo'), state)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_replan_can_pin_reviewed_published_correction(self):
        with patch.object(deploy, 'command', side_effect=[json.dumps(self.failed_run()),
                     json.dumps({'sha': 'c' * 40})]), \
                patch.object(deploy, 'check_remote_workflow'), patch.object(deploy, 'confirm'):
            result = deploy.replan_preparation(self.failed_preparation(), 'main')
        self.assertEqual(result['sha'], 'c' * 40)

    def failed_plan(self):
        return self.state('cutover', kind='initial', run=456, run_kind='plan')

    def plan_jobs(self):
        return dict(total_count=3, jobs=[dict(name=name, conclusion=result) for name, result in
                    [('plan', 'failure'), ('approved', 'skipped'), ('apply', 'skipped')]])

    def test_retry_failed_plan_keeps_stage_archives_history_and_pins_new_sha(self):
        state = self.failed_plan()
        deploy.save(state)
        with patch.object(deploy, 'command', side_effect=[json.dumps(self.failed_run()),
                    json.dumps(self.plan_jobs()), json.dumps({'sha': 'c' * 40})]), \
                patch.object(deploy, 'check_remote_workflow'), patch.object(deploy, 'confirm'), \
                patch.object(deploy.suivi, 'launch') as launch:
            result = deploy.retry_failed_plan(state, 'main')
        self.assertEqual(result['step'], 'cutover')
        self.assertEqual(result['sha'], 'c' * 40)
        self.assertEqual(json.loads((self.path.parent / result['previous_progress']).read_text()), state)
        self.assertFalse({'run', 'plan_run', 'approved_digest'} & result.keys())
        launch.assert_not_called()

    def test_retry_plan_refuses_application_approval_and_uncertain_dispatch(self):
        for changes in (dict(run_kind='apply'), dict(plan_run=123), dict(approved_digest='b' * 64),
                        dict(dispatching=True)):
            with self.subTest(changes=changes), patch.object(deploy, 'command') as command:
                with self.assertRaises(ValueError):
                    deploy.retry_failed_plan(self.failed_plan() | changes)
                command.assert_not_called()

    def test_retry_plan_requires_completed_failed_run(self):
        for changes in (dict(status='in_progress'), dict(conclusion='success'), dict(path='other.yml')):
            with self.subTest(changes=changes), patch.object(deploy, 'command',
                    return_value=json.dumps(self.failed_run() | changes)):
                with self.assertRaises(ValueError):
                    deploy.retry_failed_plan(self.failed_plan())
        self.assertFalse(self.path.exists())

    def test_retry_plan_refuses_executed_apply_or_incomplete_job_list(self):
        for result in ('success', 'failure', None):
            jobs = self.plan_jobs()
            jobs['jobs'][-1]['conclusion'] = result
            with self.subTest(result=result), patch.object(deploy, 'command', side_effect=[
                    json.dumps(self.failed_run()), json.dumps(jobs)]):
                with self.assertRaises(ValueError):
                    deploy.retry_failed_plan(self.failed_plan())
        jobs = self.plan_jobs() | {'total_count': 4}
        with patch.object(deploy, 'command', side_effect=[json.dumps(self.failed_run()), json.dumps(jobs)]):
            with self.assertRaises(ValueError):
                deploy.retry_failed_plan(self.failed_plan())
        self.assertFalse(self.path.exists())

    def test_retry_plan_refusal_preserves_progress(self):
        state = self.failed_plan()
        deploy.save(state)
        with patch.object(deploy, 'command', side_effect=[json.dumps(self.failed_run()), json.dumps(self.plan_jobs())]), \
                patch.object(deploy, 'check_remote_workflow'), \
                patch.object(deploy, 'confirm', side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                deploy.retry_failed_plan(state)
        self.assertEqual(deploy.load('owner/repo'), state)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_main_retry_plan_resumes_same_step_with_corrected_sha(self):
        deploy.save(self.failed_plan())
        expected = self.state('cutover', kind='initial') | {'sha': 'c' * 40}
        with patch.object(deploy, 'command', return_value='{"nameWithOwner":"owner/repo"}'), \
                patch.object(deploy, 'retry_failed_plan', return_value=expected) as retry, \
                patch.object(deploy, 'initial') as initial:
            self.assertEqual(deploy.main(['--retry-plan', '--ref', 'main']), 0)
        self.assertEqual(retry.call_args.args[1], 'main')
        initial.assert_called_once_with(expected)

    def test_failure_stops_sequence_and_reuses_same_run(self):
        state = self.state('cutover')
        with patch.object(deploy, 'confirm'), patch.object(deploy.suivi, 'launch', return_value=456) as launch, \
                patch.object(deploy.suivi, 'main', return_value=1):
            with self.assertRaises(SystemExit):
                deploy.initial(state)
            with self.assertRaises(SystemExit):
                deploy.initial(deploy.load('owner/repo'))
        launch.assert_called_once()
        self.assertEqual(deploy.load('owner/repo')['run'], 456)
        self.assertEqual(deploy.load('owner/repo')['step'], 'cutover')

    def test_fresh_orders_creation_initialization_and_opening_without_transfer(self):
        state = self.state(kind='fresh')
        with patch.object(deploy, 'confirm') as confirm, patch.object(deploy, 'set_variable'), \
                patch.object(deploy.suivi, 'launch', return_value=123) as launch, \
                patch.object(deploy.suivi, 'main', return_value=0):
            deploy.initial(state)
        self.assertEqual([call.kwargs['mode'] for call in launch.call_args_list],
                         ['fresh_prepare'] * 4 + ['fresh'] * 2 + ['rolling'] * 2)
        words = [call.args[-1] for call in confirm.call_args_list]
        self.assertIn('INITIALISER', words)
        self.assertNotIn('BASCULER', words)
        self.assertEqual(deploy.load('owner/repo')['step'], 'done')

    def test_interrupted_watch_resumes_existing_run(self):
        state = self.state()
        with patch.object(deploy.suivi, 'launch', return_value=123) as launch, \
                patch.object(deploy.suivi, 'main', side_effect=[KeyboardInterrupt, 0, 0]) as watch:
            with self.assertRaises(KeyboardInterrupt):
                deploy.run_stage(state, 'prepare')
            deploy.run_stage(deploy.load('owner/repo'), 'prepare')
        self.assertEqual(launch.call_count, 2)  # Un plan unique puis son application.
        self.assertEqual([call.args for call in watch.call_args_list], [(['123'],)] * 3)

    def test_unknown_dispatch_outcome_never_redispatches(self):
        state = self.state()
        with patch.object(deploy.suivi, 'launch', side_effect=subprocess.CalledProcessError(1, 'gh')) as launch:
            with self.assertRaises(subprocess.CalledProcessError):
                deploy.run_stage(state, 'prepare')
            with self.assertRaisesRegex(ValueError, 'sans ID'):
                deploy.run_stage(deploy.load('owner/repo'), 'prepare')
        launch.assert_called_once()

    def test_rejected_inputs_do_not_leave_dispatch_outcome_uncertain(self):
        state = self.state()
        error = subprocess.CalledProcessError(1, 'gh', stderr='HTTP 422: Unexpected inputs provided: ["mode"]')
        with patch.object(deploy.suivi, 'launch', side_effect=error) as launch:
            with self.assertRaisesRegex(ValueError, 'workflow distant'):
                deploy.run_stage(state, 'prepare')
        launch.assert_called_once()
        saved = deploy.load('owner/repo')
        self.assertNotIn('dispatching', saved)
        self.assertNotIn('run', saved)
        self.assertEqual(saved['dispatch_rejected'], 'unexpected_inputs')

    def test_workflow_difference_is_refused_before_dispatch(self):
        with patch.object(deploy, 'command', return_value='old workflow'), \
                patch.object(deploy.suivi, 'launch') as launch:
            with self.assertRaisesRegex(ValueError, 'pousser'):
                deploy.check_remote_workflow('owner/repo')
        launch.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_published_workflow_matches_local(self):
        workflow = (ROOT / '.github/workflows/deploy.yml').read_text()
        with patch.object(deploy, 'command', return_value=workflow) as command:
            deploy.check_remote_workflow('owner/repo')
        self.assertIn('--ref', command.call_args.args)

    def test_other_repository_or_invalid_sha_cannot_resume(self):
        state = self.state()
        state['repository'] = 'other/repo'
        deploy.save(state)
        with self.assertRaises(ValueError):
            deploy.load('owner/repo')
        state = self.state()
        state['sha'] = 'main'
        deploy.save(state)
        with self.assertRaises(ValueError):
            deploy.load('owner/repo')

    def test_existing_configuration_and_secret_names_only(self):
        values = dict.fromkeys(['AWS_ROLE_ARN', 'TF_STATE_BUCKET', 'PUBLIC_DOMAIN',
                               'SSH_ALLOWED_CIDRS', 'SSH_PUBLIC_KEYS', 'RDS_ENGINE_VERSION'], 'existing')
        responses = [json.dumps([{'name': 'SECRET_KEY'}, {'name': 'POSTGRES_PASSWORD'}])]
        with patch.object(deploy, 'command', side_effect=responses) as command, \
                patch.object(deploy, 'set_variable') as setting:
            deploy.prerequisites('owner/repo', values)
        setting.assert_not_called()
        self.assertIn('name', command.call_args_list[0].args)
        command.assert_called_once()

    def test_refusing_review_never_launches_application(self):
        state = self.state()
        with patch.object(deploy, 'approve_plan', side_effect=SystemExit('refus')), \
                patch.object(deploy.suivi, 'launch', return_value=123) as launch, \
                patch.object(deploy.suivi, 'main', return_value=0):
            with self.assertRaises(SystemExit):
                deploy.run_stage(state, 'prepare')
        launch.assert_called_once_with(SHA, mode='prepare', apply=False, confirm_open=False)
        self.assertEqual(deploy.load('owner/repo')['plan_run'], 123)
        self.assertNotIn('run', deploy.load('owner/repo'))

    def test_interrupted_application_never_dispatches_again_or_reapproves(self):
        state = self.state('cutover', run=456, run_kind='apply', plan_run=123, approved_digest='b' * 64)
        with patch.object(deploy.suivi, 'launch') as launch, \
                patch.object(deploy.suivi, 'main', return_value=0), \
                patch.object(deploy, 'approve_plan') as approval:
            deploy.run_stage(state, 'cutover')
        launch.assert_not_called()
        approval.assert_not_called()

    def test_main_detects_existing_repo_and_resolves_ref_once(self):
        with patch.dict(deploy.os.environ, {}, clear=True), \
                patch.object(deploy, 'command', side_effect=[
                    '{"nameWithOwner":"owner/repo"}', json.dumps({'sha': SHA}),
                ]) as command, patch.object(deploy, 'variables', return_value={}), \
                patch.object(deploy, 'check_remote_workflow'), \
                patch.object(deploy, 'prerequisites'), patch.object(deploy, 'confirm'), \
                patch.object(deploy, 'initial') as initial:
            self.assertEqual(deploy.main(['--mode', 'initial', '--ref', 'release/v5']), 0)
            self.assertEqual(deploy.os.environ['GH_REPO'], 'owner/repo')
        self.assertEqual(command.call_args_list[0].args, ('gh', 'repo', 'view', '--json', 'nameWithOwner'))
        self.assertEqual(command.call_args_list[1].args[-1], 'repos/owner/repo/commits/release%2Fv5')
        self.assertEqual(initial.call_args.args[0]['sha'], SHA)

    def test_main_resumes_before_resolving_new_main(self):
        state = self.state('cutover', run=123)
        deploy.save(state)
        with patch.dict(deploy.os.environ, {}, clear=True), \
                patch.object(deploy, 'command', return_value='{"nameWithOwner":"owner/repo"}') as command, \
                patch.object(deploy, 'initial') as initial:
            self.assertEqual(deploy.main([]), 0)
        command.assert_called_once()
        self.assertEqual(initial.call_args.args[0], state)


if __name__ == '__main__':
    unittest.main()
