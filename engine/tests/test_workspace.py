"""Workspace discovery, setup, version guard and packaging, through the installed command."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import workspace
from rules import configuration, load
from workspace import FRAMEWORK, PACKAGE, VERSION

FACTORY = PACKAGE / 'bin/factory'


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.root = self.tmp / 'project'
        self.root.mkdir()
        self.git('init', '-q', '-b', 'trunk')
        (self.root / 'src').mkdir()
        (self.root / 'src/main.py').write_text('')
        self.commit()

    def git(self, *args, cwd=None):
        return subprocess.check_output(['git', *args], cwd=cwd or self.root, text=True).strip()

    def commit(self):
        self.git('add', '.')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', 'test: fixture')

    def run_factory(self, *args, cwd=None, env=None):
        return subprocess.run([FACTORY, *args], cwd=cwd or self.root, env=env, capture_output=True, text=True)

    def ok(self, *args, cwd=None):
        result = self.run_factory(*args, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def fails(self, pattern, *args, cwd=None):
        result = self.run_factory(*args, cwd=cwd)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertRegex(json.loads(result.stderr)['error'], pattern)

    def edit(self, **changes):
        path = self.root / '.factory/config.yaml'
        path.write_text(json.dumps({**load(path), **changes}))

    def test_nothing_is_created_without_init(self):
        self.fails('run: factory init', 'status')
        self.assertEqual(self.ok('discover', cwd=self.root / 'src')['repositories'][0]['path'], '.')
        self.assertIn('# Operating contract', self.run_factory('guide').stdout)
        self.assertFalse((self.root / '.factory').exists())

    def test_presets(self):
        for preset, mode, local, base in [('supervised', 'supervised', False, 'auto'),
                                          ('github', 'autonomous', False, 'auto'), ('local', 'autonomous', True, 'trunk')]:
            with self.subTest(preset=preset):
                self.assertEqual(self.ok('init', preset, cwd=self.root / 'src')['workspace'], str(self.root))
                config = configuration(load(self.root / '.factory/config.yaml'))
                self.assertEqual((config['mode'], config['delivery']['local_only'], config['delivery']['base_branch']),
                                 (mode, local, base))
                self.assertFalse(config['delivery']['merge'])
                self.assertEqual(self.git('check-ignore', '.factory/work/ledger.json'), '.factory/work/ledger.json')
                self.fails('already initialized', 'init', 'github')
                self.assertEqual(self.ok('init')['tasks'], 0)
                shutil.rmtree(self.root / '.factory')
        self.fails('presets:', 'init', 'yolo')
        self.assertFalse((self.root / '.factory').exists())

    def test_init_preserves_existing_files(self):
        lessons = self.root / '.factory/memory/lessons.md'
        lessons.parent.mkdir(parents=True)
        lessons.write_text('ours')
        (self.root / '.factory/.gitignore').write_text('secret')
        self.ok('init')
        self.assertEqual(lessons.read_text(), 'ours')
        self.assertEqual((self.root / '.factory/.gitignore').read_text().split(), ['secret', '/runtime/', '/work/'])

    def test_every_checkout_shares_one_workspace(self):
        inside, outside = self.root / '.factory/work/inside', self.tmp / 'outside'
        self.ok('init')
        self.git('worktree', 'add', '-q', '-b', 'outside', str(outside))  # base predates .factory
        self.commit()
        self.git('worktree', 'add', '-q', '-b', 'inside', str(inside))  # carries its own .factory
        for cwd in (self.root / 'src', inside, inside / 'src', outside, outside / 'src'):
            with self.subTest(cwd=cwd):
                self.assertEqual(self.ok('doctor', cwd=cwd)['workspace'], str(self.root))
        self.assertEqual(self.ok('--workspace', str(self.root), 'doctor', cwd=self.tmp)['workspace'], str(self.root))
        self.fails('no factory workspace', 'doctor', cwd=self.tmp)

    def test_init_in_worktree_sets_up_primary(self):
        tree = self.tmp / 'tree'
        self.git('worktree', 'add', '-q', '-b', 'tree', str(tree))
        self.assertEqual(self.ok('init', cwd=tree)['workspace'], str(self.root))
        self.assertFalse((tree / '.factory').exists())

    def test_unapproved_version_stops_before_writing(self):
        self.ok('init')
        ledger = self.root / '.factory/work/ledger.json'
        before = ledger.read_bytes()
        self.edit(requires='>=99.0.0,<100.0.0', field_from_the_future=True)
        for command in (['status'], ['doctor'], ['init'], ['failure', 'evidence']):
            self.fails(f'requires factory >=99.0.0,<100.0.0, but {re.escape(VERSION)}', *command)
        self.assertEqual(ledger.read_bytes(), before)
        self.assertEqual(self.run_factory('version').stdout.strip(), VERSION)
        self.assertEqual(self.run_factory('guide').returncode, 0)

    def test_workspace_without_requires_still_works(self):
        # Workspaces created before the standalone release have no such field.
        self.ok('init')
        config = load(self.root / '.factory/config.yaml')
        del config['requires']
        (self.root / '.factory/config.yaml').write_text(json.dumps(config))
        self.assertIsNone(self.ok('doctor')['requires'])

    def test_version_ranges(self):
        self.assertEqual(workspace.supported_range('0.3.1'), '>=0.3.1,<0.4.0')
        self.assertEqual(workspace.supported_range('2.3.1'), '>=2.3.1,<3.0.0')
        for spec, version, expected in [('>=0.1.0,<0.2.0', '0.1.9', True), ('>=0.1.0,<0.2.0', '0.2.0', False),
                                        ('>=0.9.0', '0.10.0', True), ('==1.0.0', '1.0.1', False)]:
            self.assertEqual(workspace.satisfies(spec, version), expected, spec)
        for spec in ('', 'latest', '^1.0.0'):
            with self.assertRaises(ValueError):
                workspace.satisfies(spec, '1.0.0')

    def test_project_guides_extend_without_shadowing(self):
        self.ok('init')
        skill = self.root / '.factory/skills/plan/SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text('project plan')
        self.assertEqual(self.run_factory('guide', 'project/skills/plan').stdout.strip(), 'project plan')
        self.assertIn('name: plan', self.run_factory('guide', 'skills/plan').stdout)
        self.fails('unknown guide', 'guide', '../config')

    @unittest.skipUnless(shutil.which('uv'), 'uv not installed')
    def test_uv_fallback_keeps_project_environment(self):
        # A python3 without jsonschema: checks must still run with this one, not uv's.
        fake = self.tmp / 'bin'
        fake.mkdir()
        (fake / 'python3').write_text('#!/bin/sh\necho "project-python VENV=${VIRTUAL_ENV-none}"\nexit 3\n')
        (fake / 'python3').chmod(0o755)
        env = {**os.environ, 'PATH': f'{fake}:{os.environ["PATH"]}'}
        env.pop('VIRTUAL_ENV', None)
        self.ok('init', 'local')
        self.commit()
        task = json.loads((FRAMEWORK / 'templates/task.md').read_text().split('```json')[1].split('```')[0])
        task['checks'] = {'env': ['python3']}
        (self.tmp / 'task.json').write_text(json.dumps(task))
        key = task['id']
        for args in (['add', str(self.tmp / 'task.json')], ['transition', key, 'qualified', 'x'], ['transition', key, 'ready', 'x'],
                     ['worktree', key], ['claim', key, 'run'], ['transition', key, 'verifying', 'x']):
            result = self.run_factory(*args, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_factory('check', key, 'env', 'python3', env=env)
        self.assertEqual(json.loads(result.stdout)['exit'], 3, result.stderr)
        self.assertIn('project-python VENV=none', result.stderr)


class PackageTest(unittest.TestCase):
    def test_versions_agree(self):
        self.assertEqual(load(PACKAGE / '.claude-plugin/plugin.json')['version'], VERSION)
        self.assertIn(f'## [{VERSION}]', (PACKAGE / 'CHANGELOG.md').read_text())

    def test_guides_resolve(self):
        guides = workspace.guides()
        for name, path in guides.items():
            text = path.read_text()
            if name.startswith('skills/'):
                self.assertIn('name: ' + name.partition('/')[2] + '\n', text)
            for line in text.splitlines():
                if '**Skills:**' in line:
                    for skill in re.findall('`([a-z-]+)`', line):
                        self.assertIn('skills/' + skill, guides, name)
            for wanted in re.findall(r'factory guide ((?:[a-z]+/)+[a-z-]+|REFERENCE)', text):
                self.assertIn(wanted, guides, name)
            for link in [] if path.suffix != '.md' else re.findall(r'\]\(([^)#]+)[^)]*\)', text):
                if '://' not in link:
                    self.assertTrue((path.parent / link).exists(), f'{name}: {link}')

    def test_harness_entry_points(self):
        manifest = load(PACKAGE / 'package.json')['pi']
        for path in manifest['extensions'] + manifest['skills']:
            self.assertTrue((PACKAGE / path).exists(), path)
        entries = [*PACKAGE.glob('skills/*/SKILL.md'), *PACKAGE.glob('adapters/pi/skills/*/SKILL.md')]
        self.assertEqual(len(entries), 10)
        for path in entries:
            text = path.read_text()
            self.assertIn(f'name: {path.parent.name}\n', text)
            self.assertIn('`factory dashboard`' if path.parent.name == 'dashboard' else '`factory guide`', text)
            # `check` runs arbitrary commands, so no skill may pre-approve the whole CLI.
            self.assertNotRegex(text, r'Bash\(factory \*\)|Bash\(factory:|Bash\(factory check')
