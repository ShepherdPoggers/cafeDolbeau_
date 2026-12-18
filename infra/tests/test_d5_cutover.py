"""La bascule est exercée avec un faux Docker, sans base ni fichier privé réel."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
FAKE_DOCKER = '''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['D5_TEST_LOG'], 'a') as log: log.write(json.dumps(args) + '\\n')
command = ' '.join(args)
if args[0] == 'ps':
    service = args[-1].split('=')[-1]
    print({'db':'a'*64, 'app':'b'*64, 'proxy':'c'*64, 'cloudflared':'d'*64}[service])
elif args[0] == 'inspect': print('sha256:' + 'e'*64)
elif args[0] == 'exec' and 'pg_dump' in command: print('archive-fictive')
elif args[0] == 'exec' and 'psql' in command: print('clients|3')
elif args[0] == 'compose':
    if 'information_schema' in command: print(os.environ.get('D5_TEST_TABLES', '0'))
    elif 'pg_restore' in command: sys.exit(int(os.environ.get('D5_TEST_RESTORE_EXIT', '0')))
    elif 'evidence-counts.psql' in command: print('clients|3')
    elif 'balances' in command:
        wrong = os.environ.get('D5_TEST_MISMATCH') and 'source.yaml' not in command
        print('id,client\\n1,' + ('incorrect' if wrong else 'fictif'))
'''


class CutoverTests(unittest.TestCase):
    def run_script(self, **environment):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        binaries = root / 'bin'
        binaries.mkdir()
        (binaries / 'docker').write_text(FAKE_DOCKER)
        (binaries / 'systemctl').write_text('#!/bin/sh\nexit 1\n')
        for executable in binaries.iterdir():
            executable.chmod(0o755)
        release = root / 'release'
        release.mkdir()
        (release / 'evidence-counts.psql').write_text('SELECT 1;\n')
        script = (ROOT / 'infra/scripts/cutover-d5.sh').read_text().replace('/opt/cafedolbeau', str(root))
        (release / 'cutover-d5.sh').write_text(script)
        log = root / 'commands.jsonl'
        result = subprocess.run(['bash', str(release / 'cutover-d5.sh')], capture_output=True, text=True,
                                env=os.environ | {'PATH': f'{binaries}:{os.environ["PATH"]}',
                                                  'D5_TEST_LOG': str(log)} | environment)
        commands = [json.loads(line) for line in log.read_text().splitlines()]
        return root, release, result, commands

    def test_nonempty_target_is_refused_before_stopping_source(self):
        _, release, result, commands = self.run_script(D5_TEST_TABLES='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(args[0] == 'stop' for args in commands))
        self.assertFalse((release / 'cutover-verified.txt').exists())

    def test_restore_failure_keeps_source_database_and_snapshot(self):
        root, release, result, commands = self.run_script(D5_TEST_RESTORE_EXIT='42')
        self.assertEqual(result.returncode, 42, result.stderr)
        self.assertFalse((release / 'cutover-verified.txt').exists())
        self.assertTrue(list(root.glob('d5/backups/*/source.dump')))
        self.assertNotIn(['stop', '--time', '60', 'a' * 64], commands)

    def test_balance_mismatch_prevents_success_receipt(self):
        _, release, result, commands = self.run_script(D5_TEST_MISMATCH='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((release / 'cutover-verified.txt').exists())
        self.assertNotIn(['stop', '--time', '60', 'a' * 64], commands)

    def test_success_preserves_archive_and_stops_source_database(self):
        _, release, result, commands = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        backup = Path((release / 'cutover-verified.txt').read_text().strip())
        self.assertEqual((backup / 'source.dump').stat().st_mode & 0o777, 0o600)
        self.assertEqual((backup / 'balances-before.csv').read_bytes(), (backup / 'balances-after.csv').read_bytes())
        self.assertIn(['stop', '--time', '60', 'a' * 64], commands)
        self.assertFalse(any(args[0] in ('rm', 'volume') for args in commands))
