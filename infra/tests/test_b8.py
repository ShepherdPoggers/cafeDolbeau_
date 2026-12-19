"""Parcours B8 avec AWS et Docker simulés, y compris le shell exécuté par SSM."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/tester-b8.py'
SPEC = importlib.util.spec_from_file_location('b8', SCRIPT)
b8 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(b8)
ARGS = ['--compte', '123456789012']
TARGET = 'cafedolbeau-restore-preuve'
SOURCE = dict(DBInstanceIdentifier=b8.rds.SOURCE, Engine='postgres', DBInstanceStatus='available',
              DBInstanceClass='db.t3.micro', DbiResourceId='db-source', PubliclyAccessible=False,
              DeletionProtection=True, StorageEncrypted=True, BackupRetentionPeriod=1,
              Endpoint={'Address': 'production.test.us-east-2.rds.amazonaws.com'},
              DBSubnetGroup=dict(DBSubnetGroupName='cafedolbeau', VpcId='vpc-test'),
              VpcSecurityGroups=[dict(Status='active', VpcSecurityGroupId='sg-test')])
INSTANT = '2026-12-19T12:00:00Z'


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(b8, 'REPORTS', self.folder))
        self.enterContext(patch.object(b8.rds, 'aws', side_effect=self.aws))
        self.sleep = self.enterContext(patch.object(b8.time, 'sleep'))
        self.prompt = self.enterContext(patch('builtins.input', return_value='RESTAURER'))
        self.enterContext(patch('builtins.print'))
        self.copy = None
        self.creations = []
        self.backups = 0
        self.result = ''
        self.balance = 'b'
        self.fail_once = False

    def aws(self, region, service, action, *args):
        if action == 'get-caller-identity':
            return {'Account': ARGS[1]}
        if action == 'describe-db-instances':
            if not args:
                return {'DBInstances': [SOURCE] + ([self.copy] if self.copy else [])}
            return {'DBInstances': [SOURCE if args[-1] == b8.rds.SOURCE else self.copy]}
        if action == 'describe-db-instance-automated-backups':
            self.backups += 1
            window = dict(EarliestTime='2026-12-19T03:00:00Z',
                          LatestTime=INSTANT if self.backups < 3 else '2026-12-19T12:05:00Z')
            return {'DBInstanceAutomatedBackups': [dict(Status='active', DbiResourceId='db-source',
                                                         RestoreWindow=window)]}
        if action == 'describe-instances':
            return {'Reservations': [{'Instances': [{'InstanceId': 'i-test'}]}]}
        if action == 'describe-instance-information':
            return {'InstanceInformationList': [{'InstanceId': 'i-test', 'PingStatus': 'Online'}]}
        if action == 'send-command':
            command = json.loads(args[args.index('--parameters') + 1])['commands'][0]
            balance = 'b' if 'production.test.' in command else self.balance
            self.result = ' '.join(('a' * 40, INSTANT, balance * 64, 'c' * 64))
            return {'Command': {'CommandId': 'cmd-1'}}
        if action == 'get-command-invocation':
            if self.copy and self.fail_once:
                self.fail_once = False
                raise RuntimeError('interruption')
            return dict(Status='Success', ResponseCode=0, StandardOutputContent=self.result)
        if action == 'restore-db-instance-to-point-in-time':
            self.creations.append(args)
            receipt = args[args.index('--tags') + 1].split('Value=')[1]
            self.copy = SOURCE | dict(DBInstanceIdentifier=TARGET, DbiResourceId='db-copy',
                                      TagList=[dict(Key='CafeB8', Value=receipt)],
                                      Endpoint=dict(Address='copie.test.us-east-2.rds.amazonaws.com'))
            return {}
        self.fail(action)

    def report(self):
        return json.loads(next(self.folder.glob('*.json')).read_text())

    def test_waits_for_window_and_records_comparison(self):
        b8.main(ARGS)
        self.sleep.assert_called_once_with(30)
        self.assertIn(INSTANT, self.creations[0])
        self.assertEqual(self.report()['etat'], 'conforme')
        self.assertEqual(self.report()['identique'], dict(version=True, soldes=True, comptages=True))
        self.assertEqual(b8.main(ARGS), 0)
        self.assertEqual(len(self.creations), 1)

    def test_preflight_refusal_and_unstable_read_never_create(self):
        b8.main(ARGS + ['--verifier'])
        self.prompt.assert_not_called()
        with patch.object(b8, 'measure', side_effect=RuntimeError('instable')), self.assertRaises(RuntimeError):
            b8.main(ARGS)
        self.prompt.return_value = 'non'
        with self.assertRaisesRegex(ValueError, 'annulée'):
            b8.main(ARGS)
        self.assertFalse(self.creations)

    def test_failure_between_creation_and_verification_resumes_same_copy(self):
        self.fail_once = True
        with self.assertRaisesRegex(RuntimeError, 'interruption'):
            b8.main(ARGS)
        self.assertEqual(self.report()['etat'], 'demande')
        b8.main(ARGS)
        self.assertEqual(self.report()['etat'], 'conforme')
        self.assertEqual(len(self.creations), 1)

    def test_refuses_existing_unrelated_copy_and_changed_tag(self):
        self.copy = dict(DBInstanceIdentifier=TARGET)
        with self.assertRaisesRegex(RuntimeError, 'sans suivi'):
            b8.main(ARGS)
        self.copy = None
        self.fail_once = True
        with self.assertRaisesRegex(RuntimeError, 'interruption'):
            b8.main(ARGS)
        self.copy['TagList'] = []
        with self.assertRaisesRegex(RuntimeError, 'rattacher'):
            b8.main(ARGS)
        self.assertEqual(len(self.creations), 1)

    def test_balance_mismatch_is_recorded_and_fails(self):
        self.balance = 'd'
        with self.assertRaisesRegex(RuntimeError, 'Écart'):
            b8.main(ARGS)
        self.assertFalse(self.report()['identique']['soldes'])
        self.assertEqual(self.report()['etat'], 'ecart')

    def test_remote_shell_hides_rows_detects_drift_and_propagates_failure(self):
        (self.folder / 'version.txt').write_text('a' * 40)
        docker = self.folder / 'docker'
        docker.write_text("""#!/bin/bash
case "$*" in
  *POSTGRES_HOST=demo*balances*)
    echo 'Client privé'
    if [[ $MODE == fail ]]; then exit 1; fi
    if [[ $MODE == drift ]]; then echo "$$"; fi ;;
  *PGHOST=demo*evidence-counts.psql*) echo 'clients|10' ;;
  *PGHOST=demo*clock_timestamp*) echo '2026-12-19T12:00:00Z' ;;
  *) exit 2 ;;
esac
""")
        docker.chmod(0o700)
        shell = (b8.HERE / 'releve-b8.sh').read_text().replace('/opt/cafedolbeau/d5/current', str(self.folder))
        for mode in ('ok', 'fail', 'drift'):
            result = subprocess.run(['bash', '-s', '--', 'demo', 'reference'], input=shell,
                                    env=dict(PATH=f"{self.folder}:{os.environ['PATH']}", MODE=mode),
                                    text=True, capture_output=True)
            self.assertNotIn('Client privé', result.stdout + result.stderr)
            if mode == 'fail':
                self.assertNotEqual(result.returncode, 0)
            elif mode == 'drift':
                with self.assertRaisesRegex(RuntimeError, 'modifiées'):
                    b8.parse_measurement(result.stdout.strip())
            else:
                self.assertEqual(b8.parse_measurement(result.stdout.strip())['instant'], INSTANT)


if __name__ == '__main__':
    unittest.main()
