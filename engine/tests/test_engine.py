"""Use real local Git, private ledgers and subprocesses, never a live remote."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import engine
from rules import load
from workspace import FRAMEWORK, PACKAGE


class FactoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / '.factory'
        self.home.mkdir()
        self.cfg = load(FRAMEWORK / 'workspace/config.yaml')
        self.cfg['mode'] = 'autonomous'
        self.cfg['delivery'].update(local_only=True, base_branch='main')
        self.configure()
        self.git('init', '-q', '-b', 'main')
        (self.root / '.gitignore').write_text('.factory/\n')
        (self.root / 'README.md').write_text('old')
        self.commit()
        examples = (FRAMEWORK / 'templates/task.md').read_text().split('```json')[1:]
        self.task, self.report = [json.loads(x.split('```')[0]) for x in examples]
        self.task['checks']['usage'] = [sys.executable, '-c', 'import os; raise SystemExit(int(os.environ.get("FIXTURE_EXIT", 0)))']
        self.key = self.task['id']
        self.cmd('init')
        self.primary = self.root
        self.root = self.home / 'work' / self.key
        self.git_from_primary('worktree', 'add', '-q', '-b', 'factory/docs/' + self.key, str(self.root), 'main')

    def git_from_primary(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.primary, text=True).strip()

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def commit(self, subject='test(factory): prepare fixture'):
        self.git('add', '.')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', subject)

    def configure(self):
        engine.write(self.home / 'config.yaml', self.cfg)

    def cmd(self, *args):
        return engine.execute(self.home, *args)

    def file(self, data):
        path = self.home / 'input.json'
        engine.write(path, data)
        return str(path)

    def ready(self, **attrs):
        value = dict(self.task, **attrs)
        self.cmd('add', self.file(value))
        for state in ('qualified', 'ready'):
            self.cmd('transition', value['id'], state, 'source confirmed')

    def start(self):
        self.ready()
        self.cmd('claim', self.key, 'run-1')
        (self.root / 'README.md').write_text('new')
        self.move('verifying')

    def move(self, state):
        self.cmd('transition', self.key, state, 'fixture evidence')

    def verify(self, code=0):
        with patch.dict('os.environ', FIXTURE_EXIT=str(code)):
            return self.cmd('check', self.key, 'usage', *self.task['checks']['usage'])

    def finish_review(self):
        self.verify()
        self.move('reviewing')
        self.cmd('report', self.key, self.file(self.report))

    def test_clean_install_cli_without_history(self):
        shutil.rmtree(self.home / 'work')
        for command in ['init', 'init', 'doctor', 'discover', 'next', 'metrics', 'status', 'recover', 'retrospective']:
            result = subprocess.check_output([PACKAGE / 'bin/factory', command], cwd=self.primary)
            self.assertIsInstance(json.loads(result), dict)
        self.assertTrue(self.cmd('next')['idle'])
        self.assertEqual(self.cmd('status')['work'], {})

    def test_invalid_configuration_and_task(self):
        for changes in [{'status': 'completed'}, {'support': []}, {'created': '2026-02-31T00:00:00Z'}, {'priority': -1}]:
            with self.assertRaises(ValueError):
                self.cmd('add', self.file(dict(self.task, **changes)))
        self.cfg['execution']['max_active_tasks'] = 0
        self.configure()
        with self.assertRaises(ValueError):
            self.cmd('doctor')

    def test_unchanged_input_and_exclusions(self):
        self.cfg['execution']['max_active_tasks'] = 1
        self.configure()
        self.ready(id='z', objective='second', repository='.factory/work/z')
        self.ready()
        self.ready(id='a', objective='waiting', dependencies=['missing'])
        result = self.cmd('next')
        self.assertEqual(result['next'], self.key)
        self.assertEqual(result, self.cmd('next'))
        with self.assertRaises(ValueError):
            self.cmd('claim', 'z', 'run')
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.ready(id='other')
        self.cmd('claim', self.key, 'run')
        with self.assertRaises(ValueError):
            self.cmd('claim', self.key, 'run')
        self.assertIn('active limit', self.cmd('next')['excluded']['z'])
        self.move('blocked')
        with self.assertRaisesRegex(ValueError, 'run limit'):
            self.cmd('claim', 'z', 'run')
        self.cmd('worktree', 'z')
        self.cmd('claim', 'z', 'new-run')
        with self.assertRaisesRegex(ValueError, 'active limit'):
            self.move('active')

    def test_primary_and_wrong_base_rejected(self):
        self.ready(repository='.')
        with self.assertRaisesRegex(ValueError, 'linked Git worktree'):
            self.cmd('claim', self.key, 'run')
        self.move('cancelled')
        self.ready(id='wrong', repository='.factory/work/wrong')
        tree = self.cmd('worktree', 'wrong')['worktree']
        self.git_from_primary('-C', tree, '-c', 'user.email=fixture@example.invalid', '-c', 'user.name=Fixture',
                              '-c', 'commit.gpgsign=false', 'commit', '-qm', 'test: diverge', '--allow-empty')
        with self.assertRaisesRegex(ValueError, 'base revision'):
            self.cmd('claim', 'wrong', 'run')

    def test_parallel_worktrees(self):
        self.start()
        self.ready(id='second', objective='second objective', repository='.factory/work/second')
        self.assertEqual(self.cmd('next')['next'], 'second')
        second = Path(self.cmd('worktree', 'second')['worktree'])
        with self.assertRaisesRegex(ValueError, 'existing path'):
            self.cmd('worktree', 'second')
        self.cmd('claim', 'second', 'run-2')
        self.cmd('transition', 'second', 'verifying', 'fixture')
        self.assertEqual((second / 'README.md').read_text(), 'old')
        self.assertEqual(self.git_from_primary('branch', '--show-current'), 'main')
        self.assertEqual(engine.execute(second / '.factory', 'status'), self.cmd('status'))
        original = subprocess.run
        def overlap(argv, **kw):
            if argv[0] == sys.executable and kw['cwd'] == self.root:
                self.cmd('check', 'second', 'usage', *self.task['checks']['usage'])
            return original(argv, **kw)
        with patch('subprocess.run', overlap):
            self.verify()
        self.assertEqual(self.cmd('status')['pending'], {})
        for key in (self.key, 'second'):
            self.assertEqual(self.cmd('validate', key)['task']['results'][0]['exit'], 0)

    def test_dirty_and_invalid_transition(self):
        self.ready()
        with self.assertRaises(ValueError):
            self.move('active')
        (self.root / 'unrelated').touch()
        with self.assertRaisesRegex(ValueError, 'clean'):
            self.cmd('claim', self.key, 'run')
        self.assertTrue((self.root / 'unrelated').exists())

    def test_local_outcome_and_once_only_retrospective(self):
        self.cfg['retrospective_interval'] = 1
        self.configure()
        self.start()
        with self.assertRaises(ValueError):
            self.move('reviewing')
        self.finish_review()
        self.move('completed')
        self.assertEqual(self.cmd('metrics')['completed'], 1)
        self.assertTrue(self.cmd('retrospective')['due'])
        self.cmd('retrospective', 'no justified change')
        self.assertFalse(self.cmd('retrospective')['due'])
        self.assertTrue(self.cmd('failure', 'confirmed fixture failure')['due'])
        self.assertTrue(self.cmd('next')['idle'])

    def test_check_substitution_rejected(self):
        self.start()
        with self.assertRaisesRegex(ValueError, 'verification plan'):
            self.cmd('check', self.key, 'usage', 'true')

    def test_conventional_commits_check_entire_task_not_just_head(self):
        self.start()
        self.commit('Update the docs')
        bad = self.git('rev-parse', 'HEAD')
        (self.root / 'README.md').write_text('revised')
        self.commit('docs(cli)!: change the usage example')
        self.finish_review()
        git = self.cmd('recover')['work'][self.key]['git']
        self.assertEqual(git['invalid_commits'], [bad])
        with self.assertRaisesRegex(ValueError, 'conventional_commits'):
            self.move('completed')

    def test_drift_prevents_completion(self):
        self.start()
        self.finish_review()
        (self.root / 'other').write_text('unexpected')
        with self.assertRaisesRegex(ValueError, 'revision_verified'):
            self.move('completed')

    def test_retry_and_challenge_exhaustion(self):
        self.start()
        for _ in range(2):
            self.cmd('challenge', self.key, 'counterexample')
            self.verify(1)
            with self.assertRaises(ValueError):
                self.verify()
            self.move('active')
            self.move('verifying')
        with self.assertRaisesRegex(ValueError, 'challenge budget'):
            self.cmd('challenge', self.key, 'third')
        self.verify(1)
        with self.assertRaisesRegex(ValueError, 'retry budget'):
            self.move('active')
        self.assertEqual(self.cmd('metrics')['failed_checks'], 3)

    def test_interruption_lock_and_recovery(self):
        self.start()
        original = subprocess.run
        def simulate(argv, **kw):
            if argv[0] == sys.executable:
                self.assertIn(self.key, self.cmd('status')['pending'])
                with self.assertRaises(BlockingIOError):
                    self.cmd('interrupt', self.key, 'still running')
                raise KeyboardInterrupt()
            return original(argv, **kw)
        with patch('subprocess.run', simulate), self.assertRaises(KeyboardInterrupt):
            self.verify()
        state = self.cmd('recover')
        self.assertEqual(state['pending'][self.key]['check'], 'usage')
        self.assertEqual(state['work'][self.key]['git']['paths'], ['README.md'])
        with self.assertRaises(ValueError):
            self.verify()
        self.cmd('interrupt', self.key, 'checked interruption, no effects')
        self.finish_review()
        self.move('completed')

    @patch('delivery.preflight')
    @patch('delivery.github')
    def test_mocked_publication_and_postmerge(self, github, preflight):
        self.cfg['delivery'].update(local_only=False, base_branch='trunk')
        self.configure()
        self.git('update-ref', 'refs/remotes/origin/trunk', 'HEAD')
        branch = 'factory/docs/' + self.key
        self.assertEqual(self.git('branch', '--show-current'), branch)
        self.start()
        self.commit()
        self.finish_review()
        self.cmd('permit', self.key, 'push_feature_branch')
        self.cmd('permit', self.key, 'open_pull_request')
        with self.assertRaises(ValueError):
            self.move('delivered')
        pr = dict(url='https://example.invalid/pr/1', branch=branch, base='trunk', head=self.git('rev-parse', 'HEAD'),
                  state='OPEN', ci='failed', approval='passed', protection='passed', conflicts_clear='passed',
                  merge_commit=None, post_merge='unavailable', source='mock')
        self.assertEqual(preflight.call_count, 2)
        with self.assertRaisesRegex(ValueError, 'only for manual'):
            self.cmd('observe', self.key, self.file(pr))
        github.side_effect = lambda *args: dict(pr)
        self.cmd('sync', self.key)
        self.move('delivered')
        self.move('awaiting_review')
        with self.assertRaisesRegex(ValueError, 'failed'):
            self.move('awaiting_merge')
        pr.update(ci='passed')
        self.cmd('sync', self.key)
        self.move('awaiting_merge')
        with self.assertRaisesRegex(ValueError, 'not authorized'):
            self.cmd('permit', self.key, 'merge')
        pr.update(state='MERGED', merge_commit='f' * 40, conflicts_clear='unavailable', protection='unavailable')
        self.cmd('sync', self.key)
        self.move('merged')
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            self.move('completed')
        pr.update(post_merge='passed')
        self.cmd('sync', self.key)
        self.move('completed')

    def rebased(self, github):
        """A delivered task, paused, whose branch the owner rebased onto a newer base and then merged."""
        self.cfg['delivery'].update(local_only=False, base_branch='trunk',
                                    owner_merge={'mergers': ['owner'], 'required_checks': ['unit', 'added-later']})
        self.cfg['execution']['max_open_pull_requests'] = 1
        self.configure()
        self.git('update-ref', 'refs/remotes/origin/trunk', 'HEAD')
        self.start()
        self.commit('docs: update the example')
        self.finish_review()
        old = self.git('rev-parse', 'HEAD')
        pr = dict(url='https://example.invalid/pull/1', branch='factory/docs/' + self.key, base='trunk', head=old,
                  state='OPEN', ci='failed', approval='unavailable', protection='unavailable', conflicts_clear='passed',
                  merge_commit=None, merged_by=None, post_merge='unavailable', source='mock')
        github.side_effect = lambda *args: dict(pr)
        self.cmd('sync', self.key)
        self.move('delivered')
        self.move('awaiting_review')
        self.move('blocked')
        (self.primary / 'ci.yml').write_text('new workflow')  # outside the task's scope
        self.git_from_primary('add', 'ci.yml')
        self.git_from_primary('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                              '-c', 'commit.gpgsign=false', 'commit', '-qm', 'ci: add workflow')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
                 'rebase', '-q', 'main')
        new = self.git('rev-parse', 'HEAD')
        self.assertNotEqual(old, new)
        pr.update(head=new, state='MERGED', merge_commit='f' * 40, merged_by='owner', conflicts_clear='unavailable')
        return pr, old, new

    def approve(self, sha):
        self.cfg['delivery']['accept_rewritten_heads'] = {self.key: sha}
        self.configure()

    def refused(self, message='stale or unrelated PR'):
        before = (self.home / 'work/ledger.json').read_bytes()
        for command in (('sync', self.key), ('transition', self.key, 'merged', 'owner says so')):
            with self.assertRaisesRegex(ValueError, message):
                self.cmd(*command)
        self.assertEqual((self.home / 'work/ledger.json').read_bytes(), before)

    @patch('delivery.github')
    def test_rewritten_head_is_refused_without_matching_approval(self, github):
        pr, old, new = self.rebased(github)
        self.refused()
        for sha in ('0' * 40, old):
            self.approve(sha)
            self.refused()
        self.approve(new)
        for changes, message in [(dict(url='https://example.invalid/pull/2'), 'changed PR identity'),
                                 (dict(branch='factory/docs/other'), 'stale'), (dict(base='other'), 'stale'),
                                 (dict(merged_by='someone-else'), 'stale'), (dict(merged_by=None), 'stale'),
                                 (dict(state='OPEN', merge_commit=None, merged_by=None), 'stale'),
                                 (dict(state='CLOSED', merge_commit=None, merged_by=None), 'stale'),
                                 (dict(merge_commit=None), 'stale')]:
            with self.subTest(changes=changes), patch.dict(pr, changes):
                self.refused(message)

    @patch('delivery.github')
    def test_rewritten_head_reaches_closed_and_frees_capacity(self, github):
        pr, old, new = self.rebased(github)
        self.ready(id='second', objective='second objective', repository='.factory/work/second')
        self.assertIn('PR limit', self.cmd('next')['excluded']['second'])
        before = self.cmd('validate', self.key)['task']
        self.approve(new)
        self.cmd('sync', self.key)
        # Recording the merge frees the slot, before any final state.
        self.assertEqual(self.cmd('next')['next'], 'second')
        self.cmd('sync', self.key)
        self.move('merged')
        with self.assertRaisesRegex(ValueError, 'post_merge'):
            self.move('completed')
        with self.assertRaisesRegex(ValueError, 'close_unverifiable'):
            self.move('closed')
        self.cfg['delivery']['close_unverifiable'] = [self.key]
        self.configure()
        for state in ('pending', 'failed'):
            with self.subTest(post_merge=state), patch.dict(pr, post_merge=state):
                for target in ('completed', 'closed'):
                    with self.assertRaisesRegex(ValueError, 'post.merge'):
                        self.move(target)
        self.move('closed')
        after = self.cmd('validate', self.key)['task']
        self.assertEqual((after['status'], after['revision'], after['delivery']['head']), ('closed', old, new))
        for field in ('revision', 'results', 'report'):
            self.assertEqual(after[field], before[field])
        self.assertEqual(after['history'][:len(before['history'])], before['history'])
        events = [json.loads(e['reason']) for e in after['history'] if e['action'] == 'rewritten-head']
        self.assertEqual(events, [dict(old_head=old, new_head=new, merge_commit='f' * 40, merged_by='owner')])

    @patch('delivery.github')
    def test_rewritten_head_completes_and_cannot_change_again(self, github):
        pr, _, new = self.rebased(github)
        self.approve(new)
        self.move('merged')  # reconciles by itself
        with patch.dict(pr, head='9' * 40):
            self.approve('9' * 40)
            with self.assertRaisesRegex(ValueError, 'merge revision changed'):
                self.cmd('sync', self.key)
        self.approve(new)
        pr.update(post_merge='passed')
        self.move('completed')
        self.assertEqual(self.cmd('metrics')['completed'], 1)
