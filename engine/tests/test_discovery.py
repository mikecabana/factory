import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from discovery import discover


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, name, text=''):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf8')

    def test_empty_then_loose_project(self):
        data = discover(self.root)
        self.assertEqual(data['repositories'], [])
        self.assertEqual(data['workspace']['projects'], [])
        self.write('go.mod')
        self.write('go.sum')
        self.write('node_modules/example/package.json', '{}')
        self.write('.factory/runtime/cache/pyproject.toml')
        loose = discover(self.root)['workspace']
        self.assertEqual([p['package_managers'] for p in loose['projects']], [['go']])
        self.assertIsNone(loose['git'])

    def test_no_ci_and_reproducible_framework_detection(self):
        self.write('package.json', json.dumps({'scripts': {'build': 'next build'},
                   'dependencies': {'next': '16', 'convex': '1'}, 'devDependencies': {'vitest': '4'}}))
        self.write('package-lock.json')
        self.write('vercel.json')
        first = discover(self.root)
        self.assertEqual(json.dumps(first), json.dumps(discover(self.root)))
        report = first['workspace']
        project = report['projects'][0]
        self.assertEqual(project['tooling'], ['convex', 'next', 'vitest'])
        self.assertEqual(project['scripts'], ['build'])
        self.assertEqual(project['package_managers'], ['npm'])
        self.assertEqual(report['deployment'], ['vercel.json'])
        self.assertEqual(report['ci']['providers'], [])
        self.assertEqual(report['ci']['execution'], 'unknown')

    def test_incomplete_pipeline_reports_missing_signals_not_success(self):
        self.write('.github/workflows/checks.yml', 'steps:\n  - run: npm ci\n  - run: npm run build\n  # npm test\n')
        self.write('package.json', '{"scripts":{"test":"vitest run"}}')
        ci = discover(self.root)['workspace']['ci']
        self.assertEqual(ci['providers'], ['GitHub Actions'])
        self.assertEqual(set(ci['literal_signals']), {'restore', 'build'})
        self.assertIn('test', ci['missing_signals'])
        self.assertEqual(ci['execution'], 'unknown')

    def test_invalid_manifest_and_directory_links(self):
        self.write('broken/package.json', '[]')
        (self.root / 'cycle').symlink_to(self.root, target_is_directory=True)
        report = discover(self.root)['workspace']
        self.assertEqual(len(report['projects']), 1)
        self.assertIn('broken', report['warnings'][0])

    @unittest.skipUnless(shutil.which('git'), 'Git not installed')
    def test_multi_repo_monorepo_and_nested_repository(self):
        for name in ['z', 'a', 'a/nested']:
            subprocess.run(['git', 'init', '-q', '-b', 'trunk', name], cwd=self.root, check=True)
        subprocess.run(['git', 'remote', 'add', 'upstream', 'https://secret@example.invalid/repo'],
                       cwd=self.root / 'a', check=True)
        self.write('a/packages/z/Cargo.toml')
        self.write('a/packages/b/pyproject.toml')
        self.write('a/nested/.gitlab-ci.yml', 'script: pytest')
        data = discover(self.root)
        self.assertNotIn('secret', json.dumps(data))
        self.assertEqual([r['path'] for r in data['repositories']], ['a', 'a/nested', 'z'])
        a, nested, z = data['repositories']
        self.assertEqual([p['path'] for p in a['projects']], ['packages/b', 'packages/z'])
        self.assertEqual(a['ci']['providers'], [])
        self.assertEqual(nested['ci']['providers'], ['GitLab CI'])
        self.assertTrue(a['git']['dirty'])
        self.assertFalse(z['git']['dirty'])
        self.assertEqual(a['git']['branch'], 'trunk')
        self.assertIsNone(a['git']['head'])
        self.assertEqual(a['git']['remotes'], ['upstream'])
        self.assertIsNone(discover(self.root / 'a')['workspace'])
