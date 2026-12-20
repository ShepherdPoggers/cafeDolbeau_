import importlib.util
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'scripts/restaurer-rds.py'
SPEC = importlib.util.spec_from_file_location('restaurer_rds', PATH)
restore = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(restore)

SOURCE = {
    'DBInstanceIdentifier': restore.SOURCE, 'Engine': 'postgres', 'PubliclyAccessible': False,
    'StorageEncrypted': True, 'BackupRetentionPeriod': 1, 'DBInstanceClass': 'db.t3.micro',
    'DbiResourceId': 'db-source',
    'DBSubnetGroup': {'DBSubnetGroupName': 'cafedolbeau'},
    'VpcSecurityGroups': [{'VpcSecurityGroupId': 'sg-abc123', 'Status': 'active'}],
}
BACKUP = {'DbiResourceId': 'db-source', 'Status': 'active', 'RestoreWindow': {
    'EarliestTime': '2026-12-18T00:00:00Z', 'LatestTime': '2026-12-19T16:00:00Z'}}
COPY = SOURCE | {'DBInstanceIdentifier': 'cafe-restore', 'DeletionProtection': True,
                 'DBInstanceStatus': 'available', 'Endpoint': {'Address': 'restored.example.com'}}
ARGS = ['--compte', '123456789012', '--region', 'us-east-2', '--cible', 'cafe-restore',
        '--instant', '2026-12-19T15:30:00Z']


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.events = []

    def aws(self, region, *arguments):
        self.events.append((region, *arguments))
        if arguments[:2] == ('sts', 'get-caller-identity'):
            return {'Account': '123456789012'}
        if arguments[:2] == ('rds', 'describe-db-instance-automated-backups'):
            return {'DBInstanceAutomatedBackups': [BACKUP]}
        if arguments[:2] == ('rds', 'describe-db-instances'):
            if len(arguments) == 2:
                return {'DBInstances': [SOURCE]}
            return {'DBInstances': [SOURCE if arguments[-1] == restore.SOURCE else COPY]}
        return {}

    def test_restore_uses_requested_instant_private_network_and_protection(self):
        with patch.object(restore, 'aws', side_effect=self.aws), patch('builtins.input', return_value='RESTAURER'):
            self.assertEqual(restore.main(ARGS), 0)
        calls = [event for event in self.events if 'restore-db-instance-to-point-in-time' in event]
        self.assertEqual(len(calls), 1)
        command = calls[0]
        for item in ('2026-12-19T15:30:00Z', 'sg-abc123', '--no-publicly-accessible',
                     '--no-multi-az', '--deletion-protection', 'cafe-restore'):
            self.assertIn(item, command)
        self.assertFalse(any('delete-db-instance' in e or 'modify-db-instance' in e for e in self.events))

    def test_postgres_receipt_preserves_microseconds_at_confirmation_and_creation(self):
        args = ARGS[:-1] + ['2026-12-19 15:30:00.123456+00']
        expected = '2026-12-19T15:30:00.123456Z'
        with patch.object(restore, 'aws', side_effect=self.aws), patch('sys.stdout', new_callable=StringIO) as output, \
                patch('builtins.input', return_value='RESTAURER'):
            self.assertEqual(restore.main(args), 0)
        self.assertIn(f'Instant UTC : {expected}', output.getvalue())
        command, = [event for event in self.events if 'restore-db-instance-to-point-in-time' in event]
        self.assertEqual(command[command.index('--restore-time') + 1], expected)

    def test_fractional_window_excludes_latest_instant_before_confirmation(self):
        window = {'EarliestTime': '2026-12-19T15:30:00.123455Z', 'LatestTime': '2026-12-19T15:30:00.123457Z'}
        with patch.dict(BACKUP, RestoreWindow=window), patch.object(restore, 'aws', side_effect=self.aws), \
                patch('builtins.input') as prompt:
            for instant in ('2026-12-19T15:30:00.123454Z', window['LatestTime']):
                with self.subTest(instant=instant), self.assertRaisesRegex(ValueError, 'hors fenêtre'):
                    restore.main(ARGS[:-1] + [instant])
        prompt.assert_not_called()
        self.assertFalse(any('restore-db-instance-to-point-in-time' in e for e in self.events))

    def test_account_mismatch_or_refusal_never_restores(self):
        for account, answer in [('999999999999', 'RESTAURER'), ('123456789012', 'non')]:
            args = ARGS.copy()
            args[1] = account
            self.events.clear()
            with self.subTest(account=account), patch.object(restore, 'aws', side_effect=self.aws), \
                    patch('builtins.input', return_value=answer), self.assertRaises(ValueError):
                restore.main(args)
            self.assertFalse(any('restore-db-instance-to-point-in-time' in e for e in self.events))

    def test_existing_target_never_restores(self):
        def existing(region, *arguments):
            if arguments == ('rds', 'describe-db-instances'):
                return {'DBInstances': [SOURCE, COPY]}
            return self.aws(region, *arguments)
        with patch.object(restore, 'aws', side_effect=existing), self.assertRaisesRegex(ValueError, 'existe déjà'):
            restore.main(ARGS)
        self.assertFalse(any('restore-db-instance-to-point-in-time' in e for e in self.events))

    def test_invalid_time_and_source_protections_rejected(self):
        for value in ('2026-12-19T15:30:00', '2026-12-19T15:30:00-05:00', 'invalid'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                restore.timestamp(value)
        instant = restore.timestamp('2026-12-19T15:30:00Z')
        for change in ({'PubliclyAccessible': True}, {'StorageEncrypted': False},
                       {'BackupRetentionPeriod': 0}, {'Engine': 'mysql'}, {'VpcSecurityGroups': []}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                restore.source_configuration(SOURCE | change, BACKUP, instant)
        for backup in (BACKUP | {'DbiResourceId': 'wrong'}, BACKUP | {'Status': 'creating'},
                       BACKUP | {'RestoreWindow': {'EarliestTime': '2026-12-19T15:31:00Z',
                                                  'LatestTime': '2026-12-19T16:00:00Z'}},
                       BACKUP | {'RestoreWindow': {'EarliestTime': '2026-12-18T00:00:00Z',
                                                  'LatestTime': '2026-12-19T15:30:00Z'}}):
            with self.subTest(backup=backup), self.assertRaises(ValueError):
                restore.source_configuration(SOURCE, backup, instant)

    def test_restored_network_and_security_are_checked(self):
        for change in ({'PubliclyAccessible': True}, {'StorageEncrypted': False},
                       {'DeletionProtection': False}, {'VpcSecurityGroups': []},
                       {'DBSubnetGroup': {'DBSubnetGroupName': 'default'}}, {'Endpoint': {}}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                restore.check_restored(COPY | change, 'cafedolbeau', ['sg-abc123'])

    def test_failed_creation_does_not_retry_or_delete(self):
        def fail(region, *arguments):
            if arguments[:2] == ('rds', 'restore-db-instance-to-point-in-time'):
                self.events.append((region, *arguments))
                raise RuntimeError('unknown')
            return self.aws(region, *arguments)
        with patch.object(restore, 'aws', side_effect=fail), patch('builtins.input', return_value='RESTAURER'), \
                self.assertRaises(RuntimeError):
            restore.main(ARGS)
        self.assertEqual(sum('restore-db-instance-to-point-in-time' in e for e in self.events), 1)
        self.assertFalse(any('delete-db-instance' in e for e in self.events))

    def test_deleted_source_restores_retained_backup_to_distinct_identifier(self):
        backup = BACKUP | {'Status': 'retained', 'DBInstanceIdentifier': restore.SOURCE,
                           'Engine': 'postgres', 'Encrypted': True, 'VpcId': 'vpc-1'}
        restored = COPY | {'DBInstanceIdentifier': 'cafe-restore',
                           'VpcSecurityGroups': [{'VpcSecurityGroupId': 'sg-12345678', 'Status': 'active'}]}
        def deleted(region, *arguments):
            self.events.append((region, *arguments))
            if arguments[:2] == ('sts', 'get-caller-identity'):
                return {'Account': '123456789012'}
            if arguments == ('rds', 'describe-db-instances'):
                return {'DBInstances': []}
            if arguments[:2] == ('rds', 'describe-db-instances'):
                return {'DBInstances': [restored]}
            if arguments[:2] == ('rds', 'describe-db-instance-automated-backups'):
                return {'DBInstanceAutomatedBackups': [backup]}
            if arguments[:2] == ('rds', 'describe-db-subnet-groups'):
                return {'DBSubnetGroups': [{'VpcId': 'vpc-1'}]}
            if arguments[:2] == ('ec2', 'describe-security-groups'):
                return {'SecurityGroups': [{'VpcId': 'vpc-1', 'GroupId': 'sg-12345678',
                                           'GroupName': 'cafedolbeau-rds-xyz'}]}
            return {}
        args = ARGS.copy()
        args += ['--source-supprimee', 'db-source', '--groupe-rds', 'sg-12345678']
        with patch.object(restore, 'aws', side_effect=deleted), patch('builtins.input', return_value='RESTAURER'):
            self.assertEqual(restore.main(args), 0)
        command = next(e for e in self.events if 'restore-db-instance-to-point-in-time' in e)
        self.assertIn('--source-dbi-resource-id', command)
        self.assertIn('db-source', command)
        self.assertIn('--backup-retention-period', command)
        self.assertNotIn('--source-db-instance-identifier', command)
        self.assertFalse(any('delete-db-instance' in e for e in self.events))

    def test_retained_backup_identity_and_network_are_required(self):
        instant = restore.timestamp('2026-12-19T15:30:00Z')
        backup = BACKUP | {'Status': 'retained', 'DBInstanceIdentifier': restore.SOURCE,
                           'Engine': 'postgres', 'Encrypted': True, 'VpcId': 'vpc-1'}
        for change in ({'Status': 'active'}, {'DbiResourceId': 'db-other'},
                       {'DBInstanceIdentifier': 'other'}, {'Encrypted': False}, {'VpcId': ''}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                restore.retained_configuration('us-east-2', 'db-source', 'sg-12345678', backup | change, instant)
        responses = [{'DBSubnetGroups': [{'VpcId': 'vpc-1'}]},
                     {'SecurityGroups': [{'VpcId': 'vpc-wrong', 'GroupId': 'sg-12345678',
                                          'GroupName': 'cafedolbeau-rds-xyz'}]}]
        with patch.object(restore, 'aws', side_effect=responses), self.assertRaises(ValueError):
            restore.retained_configuration('us-east-2', 'db-source', 'sg-12345678', backup, instant)

    def test_deleted_mode_refuses_if_source_still_exists(self):
        args = ARGS + ['--source-supprimee', 'db-source', '--groupe-rds', 'sg-12345678']
        with patch.object(restore, 'aws', side_effect=self.aws), self.assertRaisesRegex(ValueError, 'existe encore'):
            restore.main(args)
        self.assertFalse(any('restore-db-instance-to-point-in-time' in e for e in self.events))


if __name__ == '__main__':
    unittest.main()
