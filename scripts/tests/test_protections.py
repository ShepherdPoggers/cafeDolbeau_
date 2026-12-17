import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from garde_agent import reason
from verifier_fichiers_proteges import violations


class ProtectionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.com')
        self.migration = 'src/CafeDolbeau/migrations/0001_initial.py'
        self.adr = 'docs/adr/0001-CHOIX.md'
        for path in (self.migration, self.adr, '.env.example', 'README.md'):
            self.write(path, 'initial\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.git('rev-parse', 'HEAD').strip()

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True)

    def write(self, path, content='nouveau\n'):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)

    def event(self, tool, data, cwd=None):
        return {'cwd': str(cwd or self.root), 'tool_name': tool, 'tool_input': data}

    def test_unchanged_index_allowed(self):
        self.assertEqual(violations(self.base, cwd=self.root), [])

    def test_initial_commit_without_head_allowed(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['git', 'init', '-q', folder], check=True)
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / 'verifier_fichiers_proteges.py')],
                cwd=folder, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_modified_histories_rejected(self):
        for path in (self.migration, self.adr):
            self.write(path)
        self.git('add', '.')
        self.assertEqual(violations(self.base, cwd=self.root), sorted([self.migration, self.adr]))

    def test_deleted_migration_rejected(self):
        self.git('rm', self.migration)
        self.assertEqual(violations(self.base, cwd=self.root), [self.migration])

    def test_renamed_adr_rejected(self):
        self.git('mv', self.adr, 'docs/adr/0001-renomme.md')
        self.assertEqual(violations(self.base, cwd=self.root), [self.adr])

    def test_new_histories_and_example_allowed(self):
        for path in ('src/CafeDolbeau/migrations/0002_new.py', 'docs/adr/0002-NEW.md', '.env.example'):
            self.write(path)
        self.git('add', '.')
        self.assertEqual(violations(self.base, cwd=self.root), [])

    def test_private_environment_rejected_without_content_in_output(self):
        for path in ('.env', 'nested/.env', '.env.local'):
            self.write(path, 'FAUX_SECRET_POUR_TEST_UNIQUEMENT\n')
            self.git('add', path)
        result = subprocess.run([sys.executable, str(SCRIPTS / 'verifier_fichiers_proteges.py')],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('FAUX_SECRET_POUR_TEST_UNIQUEMENT', result.stdout + result.stderr)
        self.assertIn('nested/.env', result.stderr)

    def test_unstaged_modification_does_not_block_unrelated_commit(self):
        self.write(self.adr)
        self.write('README.md')
        self.git('add', 'README.md')
        self.assertEqual(violations(self.base, cwd=self.root), [])

    def test_ci_compares_committed_tree(self):
        self.write(self.adr)
        self.git('add', '.')
        self.git('commit', '-qm', 'modification interdite simulée sans hook')
        self.assertEqual(violations(self.base, 'HEAD', self.root), [self.adr])

    def test_file_type_change_rejected(self):
        (self.root / self.adr).unlink()
        (self.root / self.adr).symlink_to('../../README.md')
        self.git('add', self.adr)
        self.assertEqual(violations(self.base, cwd=self.root), [self.adr])

    def test_hook_denies_explicit_environment_access(self):
        for command in ('cat .env', 'source .env', 'cat "./.env"', 'rg SECRET .env.local',
                        'python3 -c "open(\'.env\').read()"'):
            with self.subTest(command=command):
                self.assertIsNotNone(reason(self.event('Bash', {'command': command})))

    def test_hook_allows_example(self):
        self.assertIsNone(reason(self.event('Bash', {'command': 'cat .env.example'})))
        self.assertIsNone(reason(self.event('Read', {'file_path': '.env.example'})))

    def test_hook_denies_direct_and_symlink_reads(self):
        # Le lien pointe vers un chemin inexistant : aucun véritable secret n’est ouvert.
        (self.root / 'alias.txt').symlink_to(self.root / '.env')
        for path in ('.env', 'alias.txt'):
            self.assertIsNotNone(reason(self.event('Read', {'file_path': path})))

    def test_hook_denies_existing_patch_and_move(self):
        for path in (self.migration, self.adr):
            for action in ('Update File', 'Delete File'):
                patch = f'*** Begin Patch\n*** {action}: {path}\n*** End Patch'
                self.assertIsNotNone(reason(self.event('apply_patch', {'command': patch})))
        patch = f'*** Begin Patch\n*** Add File: nouveau.md\n*** Move to: {self.adr}\n*** End Patch'
        self.assertIsNotNone(reason(self.event('apply_patch', {'command': patch})))

    def test_hook_allows_new_patch_and_documentation_mention(self):
        for path in ('docs/adr/0002-NEW.md', 'src/CafeDolbeau/migrations/0002_new.py', 'AGENTS.md'):
            patch = f'*** Begin Patch\n*** Add File: {path}\n+Ne pas lire .env\n*** End Patch'
            self.assertIsNone(reason(self.event('apply_patch', {'command': patch})))

    def test_hook_reading_history_allowed(self):
        self.assertIsNone(reason(self.event('Read', {'file_path': self.adr})))
        self.assertIsNone(reason(self.event('Bash', {'command': f'cat {self.migration}'})))

    def test_hook_shell_mutations_rejected(self):
        for command in (f'rm {self.adr}', f'sed -i s/a/b/ {self.migration}',
                        f'echo nouveau > {self.adr}'):
            self.assertIsNotNone(reason(self.event('Bash', {'command': command})))

    def test_hook_subdirectory_and_absolute_paths(self):
        cwd = self.root / 'docs'
        self.assertIsNotNone(reason(self.event('Write', {'file_path': 'adr/0001-CHOIX.md'}, cwd)))
        self.assertIsNotNone(reason(self.event('Write', {'file_path': str(self.root / self.migration)})))

    def test_invalid_hook_input_returns_explicit_denial(self):
        result = subprocess.run([sys.executable, str(SCRIPTS / 'garde_agent.py')],
                                input='invalid', text=True, capture_output=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_real_git_hook_blocks_commit(self):
        hooks = SCRIPTS.parent / '.githooks'
        self.git('config', 'core.hooksPath', str(hooks))
        # Copier seulement le vérificateur dans le dépôt jetable.
        self.write('scripts/verifier_fichiers_proteges.py',
                   (SCRIPTS / 'verifier_fichiers_proteges.py').read_text())
        self.write(self.adr)
        self.git('add', '.')
        result = subprocess.run(['git', 'commit', '-qm', 'doit être refusé'],
                                cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('historique immuable', result.stderr)
        self.assertEqual(self.git('rev-parse', 'HEAD').strip(), self.base)


if __name__ == '__main__':
    unittest.main()
