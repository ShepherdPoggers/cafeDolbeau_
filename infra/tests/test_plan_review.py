import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('plan_review', ROOT / 'infra/scripts/check-review-gate.py')
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class PlanReviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.folder / 'd5.tfplan').write_bytes(b'plan-binaire-fictif')
        (self.folder / 'plan.txt').write_text('Plan: 1 to add, 0 to change, 0 to destroy.\n')
        self.values = dict(AWS_ROLE_ARN='arn:aws:iam::123456789012:role/fictif', TF_STATE_BUCKET='bucket-fictif',
                           PUBLIC_DOMAIN='cafe.example.com', SSH_ALLOWED_CIDRS='["203.0.113.1/32"]',
                           SSH_PUBLIC_KEYS='["ssh-ed25519 AAAAFictif"]', RDS_ENGINE_VERSION='17.9')
        self.wanted = dict(repository='owner/repo', sha='a' * 40, mode='prepare', confirm_open='false', resume_release='')
        self.enterContext(patch.dict(os.environ, dict(GITHUB_REPOSITORY='owner/repo', REVIEW_REF='a' * 40,
                          DEPLOY_MODE='prepare', CONFIRM_OPEN='false', RESUME_RELEASE='',
                          GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='1')))
        self.digest = review.create(self.folder, self.values)

    def validate(self, **options):
        return review.validate_bundle(self.folder, options.get('wanted', self.wanted),
                                      options.get('run_id', '123'), options.get('digest', self.digest),
                                      options.get('values', self.values))

    def test_approved_bundle_matches_exact_plan_text_and_configuration(self):
        self.assertEqual(self.validate()['sha'], 'a' * 40)
        self.assertNotIn('SECRET_KEY', (self.folder / 'review.json').read_text())

    def test_missing_approval_or_wrong_run_is_refused(self):
        for options in (dict(digest=''), dict(run_id=''), dict(run_id='456'), dict(digest='b' * 64)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.validate(**options)

    def test_changed_binary_text_or_metadata_is_refused(self):
        for name in ('d5.tfplan', 'plan.txt', 'review.json'):
            path = self.folder / name
            original = path.read_bytes()
            path.write_bytes(original + b'changed')
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.validate()
            path.write_bytes(original)

    def test_different_sha_mode_repository_or_opening_is_refused(self):
        for key, value in dict(sha='b' * 40, mode='cutover', repository='other/repo',
                               confirm_open='true', resume_release='existing-release').items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(wanted=self.wanted | {key: value})

    def test_backend_role_or_database_version_change_requires_new_review(self):
        for key in ('TF_STATE_BUCKET', 'AWS_ROLE_ARN', 'RDS_ENGINE_VERSION', 'PUBLIC_DOMAIN'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'Configuration'):
                self.validate(values=self.values | {key: 'different'})

    def test_failed_foreign_or_rerun_workflow_is_refused(self):
        metadata = self.validate()
        run = dict(id=123, run_attempt=1, status='completed', conclusion='success', event='workflow_dispatch',
                   head_branch='main', path='.github/workflows/deploy.yml', repository={'full_name': 'owner/repo'})
        review.verify_run(run, metadata)
        for key, value in dict(run_attempt=2, conclusion='failure', status='in_progress', event='push',
                               head_branch='other', path='other.yml', repository={'full_name': 'other/repo'}).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.verify_run(run | {key: value}, metadata)

    def test_no_apply_is_hidden_inside_plan_job(self):
        workflow = (ROOT / '.github/workflows/deploy.yml').read_text()
        plan_job = workflow.split('  plan:\n', 1)[1].split('  approved:\n', 1)[0]
        self.assertIn('if: ${{ !inputs.apply }}', plan_job)
        self.assertNotIn('terraform -chdir=infra/app apply', plan_job)
        apply_job = workflow.split('\n  apply:\n', 1)[1]
        self.assertNotIn('terraform -chdir=infra/app plan ', apply_job)
        self.assertIn('run-id: ${{ inputs.plan_run_id }}', apply_job)
        self.assertLess(apply_job.index('check-review-gate.py verify'), apply_job.index('configure-aws-credentials'))
        self.assertLess(apply_job.index('check-plan.py'), apply_job.index('Transférer D4'))

    def test_launcher_prints_verified_plan_before_requesting_approval(self):
        spec = importlib.util.spec_from_file_location('launcher_review_test', ROOT / 'infra/scripts/deployer.py')
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        state = dict(repository='owner/repo', sha='a' * 40, plan_run=123)
        events = []
        with patch.object(launcher, 'command') as command, \
                patch.object(launcher.tempfile, 'TemporaryDirectory') as directory, \
                patch('builtins.print', side_effect=lambda *args, **kwargs: events.append(('print', args))), \
                patch.object(launcher, 'confirm', side_effect=lambda *args: events.append(('confirm', args))):
            directory.return_value.__enter__.return_value = str(self.folder)
            self.assertEqual(launcher.approve_plan(state, 'prepare', False), self.digest)
        self.assertIn('Plan: 1 to add', events[0][1][0])
        self.assertEqual(events[-1][0], 'confirm')
        self.assertEqual(events[-1][1][-1], 'APPLIQUER')
        self.assertEqual(command.call_args.args[:4], ('gh', 'run', 'download', '123'))


if __name__ == '__main__':
    unittest.main()
