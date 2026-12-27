"""Factory policy tests. Run with engine/ on PYTHONPATH."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import delivery
import rules
from workspace import FRAMEWORK

TEMPLATE = FRAMEWORK / 'workspace/config.yaml'


HEAD = 'a' * 40
BRANCH = 'factory/fix'
DECISION = dict(outcome='accepted', reason='reproduced', source='issue #1')


def task(key='fix', **overrides):
    record = dict(id=key, title='Fix parser', source='issue #1', repository='.',
                  priority=2, severity=2, impact=1, confidence=3, effort=1,
                  created='2026-01-01T00:00:00Z', kind='bug', objective='Parse zero',
                  support=['failing test'], scope=['src'], criteria=['zero'], dependencies=[],
                  risk='low', authorization=DECISION.copy(), checks={'unit':['test']}, references=[],
                  evidence=None, status='ready', report=None, delivery=None, results=[],
                  history=[], revision=None, base=None, branch=None, run=None)
    record.update(overrides)
    return rules.validate_task(record)


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.cfg = rules.configuration(rules.load(TEMPLATE))

    def test_automatic_merge_authority(self):
        self.cfg['mode'] = 'fully_autonomous'
        self.cfg['delivery'].update(merge=True, owner_authorization='owner decision #2',
                                    merge_categories=['bug'])
        rules.configuration(self.cfg)
        for field, value in [('merge', False), ('owner_authorization', None),
                             ('merge_categories', []), ('merge_categories', ['factory']),
                             ('local_only', True), ('mode', 'autonomous')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                cfg = deepcopy(self.cfg)
                (cfg if field == 'mode' else cfg['delivery'])[field] = value
                rules.configuration(cfg)

    def test_policy_and_permissions_cannot_be_weakened(self):
        for section, field, value in [(self.cfg['delivery']['permissions'], 'force_push', True),
                                      (self.cfg['policy'], 'require_human_approval', False),
                                      (self.cfg['policy']['evolution'], 'allow_permission_expansion', True)]:
            with self.subTest(field=field), patch.dict(section, {field: value}), self.assertRaises(ValueError):
                rules.configuration(self.cfg)

    def test_authorization_and_improvement_evidence(self):
        with self.assertRaisesRegex(ValueError, 'authorization'):
            rules.qualify(task(authorization=dict(DECISION, outcome='inconclusive')))
        for kind, priority in [('bug', 7), ('improvement', 2), ('performance', 3), ('factory', 8)]:
            with self.subTest(kind=kind):
                t = task(kind=kind, priority=priority, scope=['.factory/core'] if kind == 'factory' else ['src'])
                with self.assertRaisesRegex(ValueError, 'baseline'):
                    rules.qualify(t)
                t['evidence'] = dict(description='slow', source='trace', reproduction='run unit',
                                     baseline='2s', impact='delay', change='cache', expected_outcome='1s')
                if kind == 'factory':
                    t['checks'] = {'factory-tests': ['test'], 'replay': ['replay']}
                rules.qualify(rules.validate_task(t))
                del t['evidence']['baseline']
                with self.assertRaisesRegex(ValueError, 'baseline'):
                    rules.validate_task(t)

    def test_factory_isolation_and_scope(self):
        for path in ['.', './', '../outside', '/root', '.factory/core', 'AGENTS.md', 'CLAUDE.md']:
            with self.subTest(path=path), self.assertRaises(ValueError):
                task(scope=[path])
        with self.assertRaisesRegex(ValueError, 'factory-only'):
            task(priority=8)
        task(kind='factory', priority=8, scope=['.factory/core'])

    def test_restricted_categories_and_governance(self):
        for kind in ('dependency', 'ci'):
            with self.assertRaisesRegex(ValueError, 'owner approval'):
                rules.qualify(task(kind=kind))
        t = task(kind='factory', scope=['.factory/config.yaml'], evidence=dict(description='slow', source='trace',
                 reproduction='run unit', baseline='2s', impact='delay', change='cache', expected_outcome='1s'))
        with self.assertRaisesRegex(ValueError, 'representative replay'):
            rules.qualify(t)
        t['checks'] = {'factory-tests':['test'], 'replay':['replay']}
        with self.assertRaisesRegex(ValueError, 'governance'):
            rules.qualify(t)

    def test_resume_precedes_backlog_but_waiting_review_does_not(self):
        tasks = {'work': task('work', priority=5), 'pr': task('pr', status='awaiting_review')}
        tasks['pr']['delivery'] = {'state': 'OPEN', 'ci': 'pending'}
        self.assertEqual(rules.selection(tasks, self.cfg)['next'], 'work')
        tasks['pr']['delivery']['ci'] = 'failed'
        self.assertEqual(rules.selection(tasks, self.cfg)['resume'], 'pr')

    def test_merged_task_does_not_starve_equal_priority_work(self):
        tasks = {'work': task('work', priority=0), 'old': task('old', priority=0, status='merged')}
        self.assertEqual(rules.selection(tasks, self.cfg)['next'], 'work')
        tasks['work']['priority'] = 5
        self.assertEqual(rules.selection(tasks, self.cfg)['resume'], 'old')
        # Other resumable work still wins ties, as before.
        tasks['work']['priority'] = 2
        tasks['pr'] = task('pr', priority=2, status='awaiting_review')
        tasks['pr']['delivery'] = {'state': 'OPEN', 'ci': 'failed'}
        del tasks['old']
        self.assertEqual(rules.selection(tasks, self.cfg)['resume'], 'pr')

    def test_closed_satisfies_dependencies(self):
        tasks = {'a': task('a', dependencies=['b']), 'b': task('b', status='closed')}
        rules.eligible(tasks['a'], tasks, self.cfg)

    def test_cycle_and_dependency_completion(self):
        tasks = {'a': task('a', dependencies=['b']), 'b': task('b', dependencies=['a'])}
        with self.assertRaisesRegex(ValueError, 'dependency cycle'):
            rules.validate_tasks(tasks)
        tasks['b'].update(dependencies=[], status='delivered')
        rules.validate_tasks(tasks)
        result = rules.selection(tasks, self.cfg)
        self.assertTrue(result['idle'])
        self.assertEqual(result['excluded']['a'], 'waiting for b')
        tasks['b']['status'] = 'completed'
        self.assertEqual(rules.selection(tasks, self.cfg)['next'], 'a')

    def test_selection_orders_by_priority_then_severity_then_id(self):
        tasks = {k: task(k) for k in ('b', 'a')}
        for changes, expected in [({}, 'a'), ({'severity': 3}, 'b'), ({'priority': 3}, 'a')]:
            tasks['b'].update(changes)
            self.assertEqual(rules.selection(tasks, self.cfg)['next'], expected)

    def test_capacity_excludes_self_and_local_ignores_open_prs(self):
        self.cfg['execution'].update(max_active_tasks=1, max_open_pull_requests=1)
        current = task(status='active')
        tasks = {'fix': current, 'other': task('other', status='reviewing')}
        with self.assertRaisesRegex(ValueError, 'active limit'):
            rules.capacity(tasks, self.cfg, current)
        tasks['other'].update(status='delivered', delivery={'state': 'OPEN'})
        with self.assertRaisesRegex(ValueError, 'PR limit'):
            rules.capacity(tasks, self.cfg, current)
        self.cfg['delivery']['local_only'] = True
        rules.capacity(tasks, self.cfg, current)

    def test_budgets_stop_at_configured_limit(self):
        for action, setting in [('retry', 'max_implementation_retries'), ('ci', 'max_ci_retries'),
                                ('challenge', 'max_challenge_rounds'), ('review', 'max_review_iterations')]:
            with self.subTest(action=action):
                t = task()
                limit = self.cfg['execution'][setting]
                for _ in range(limit):
                    rules.spend(t, self.cfg, action, 'attempt')
                with self.assertRaisesRegex(ValueError, 'budget exhausted'):
                    rules.spend(t, self.cfg, action, 'one too many')
                self.assertEqual(rules.counts(t)[action], limit)

    def test_reviews_scale_with_kind_priority_and_risk(self):
        common = {'reviewer', 'auditor'}
        self.assertEqual(rules.reviews(task(kind='docs')), [])
        self.assertEqual(set(rules.reviews(task(kind='docs', risk='high'))), common | {'architect', 'red-team'})
        self.assertEqual(set(rules.reviews(task(priority=7))), common | {'skeptic', 'red-team'})
        self.assertEqual(set(rules.reviews(task(kind='factory', scope=['.factory/core']))), common | {'skeptic', 'evolution-critic'})


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.cfg = rules.configuration(rules.load(TEMPLATE))
        self.snap = dict(revision=HEAD, branch=BRANCH, clean=True, paths=['src/parser.py'], invalid_commits=[])
        self.pr = dict(url='https://example.org/pull/1', branch=BRANCH, head=HEAD, base='main',
                       state='OPEN', ci='passed', approval='passed', conflicts_clear='passed',
                       protection='passed', merge_commit=None, post_merge='unavailable', source='manual')
        self.report = dict(summary='fixed', criteria={'zero': 'test_zero'}, scope_verified=True,
                           reviews={'reviewer': 'ok', 'auditor': 'ok', 'red-team': 'ok'},
                           limitations=[], findings=[], environment='linux', comparison='now passes',
                           decision=DECISION.copy())
        self.t = task(status='reviewing', branch=BRANCH, revision=HEAD, delivery=self.pr,
                      report=self.report, results=[dict(check='unit', command=['test'], revision=HEAD, exit=0)])
        self.tasks = {'fix': self.t}

    def move(self, target):
        gates = rules.gates(self.t, self.cfg, self.snap, 'main')
        rules.move(self.t, target, 'test transition', self.tasks, self.cfg, gates)

    def denied(self, target, message):
        before = deepcopy(self.t)
        with self.assertRaisesRegex(ValueError, message):
            self.move(target)
        self.assertEqual(self.t, before)

    def test_remote_delivery_is_not_completion(self):
        self.pr['ci'] = 'pending'
        self.denied('completed', 'PR has not merged')
        self.move('delivered')
        metrics = rules.metrics(self.tasks)
        self.assertEqual((metrics['prs_opened'], metrics['completed']), (1, 0))
        self.denied('completed', 'invalid transition')
        self.move('awaiting_review')
        self.denied('awaiting_merge', 'pending')
        self.pr['ci'] = 'passed'
        self.move('awaiting_merge')
        self.denied('merged', 'merged')
        self.pr['state'] = 'MERGED'
        self.denied('merged', 'merged')
        self.pr['merge_commit'] = 'b' * 40
        self.move('merged')
        self.denied('completed', 'post_merge')
        self.pr['post_merge'] = 'passed'
        self.move('completed')
        self.denied('active', 'invalid transition')
        metrics = rules.metrics(self.tasks)
        self.assertEqual((metrics['prs_merged'], metrics['completed']), (1, 1))

    def test_local_lifecycle_and_pause_resume(self):
        self.cfg['delivery']['local_only'] = True
        self.t.update(status='discovered', delivery=None)
        for state in ['qualified', 'ready', 'active', 'blocked']:
            self.move(state)
        self.denied('verifying', 'invalid transition')
        for state in ['active', 'verifying', 'reviewing']:
            self.move(state)
        self.denied('delivered', 'local-only')
        self.move('completed')
        self.assertEqual(rules.metrics(self.tasks)['prs_opened'], 0)

    def test_every_merge_signal_must_pass_even_after_queueing(self):
        self.cfg['delivery']['owner_merge'] = None
        for old, target in [('awaiting_review', 'awaiting_merge'), ('awaiting_merge', 'merged')]:
            self.t['status'] = old
            if target == 'merged':
                self.pr.update(state='MERGED', merge_commit='b' * 40)
            for key in ['ci', 'approval', 'conflicts_clear', 'protection']:
                for state in ['pending', 'failed', 'unavailable']:
                    with self.subTest(target=target, key=key, state=state), patch.dict(self.pr, {key: state}):
                        self.denied(target, f'{key}.*{state}')

    def owner_ready(self):
        self.cfg['delivery']['owner_merge'] = {'mergers': ['owner'], 'required_checks': ['unit']}
        self.pr.update(ci='failed', approval='unavailable', protection='unavailable', conflicts_clear='unavailable',
                       state='MERGED', merge_commit='b' * 40, merged_by='owner')

    def test_owner_merge_completion_policy(self):
        self.owner_ready()
        self.t['status'] = 'awaiting_review'
        # Disabled, absent or manual-provider policy keeps the readiness path.
        for change in ({'owner_merge': None}, {'provider': 'manual'}):
            with self.subTest(change=change), patch.dict(self.cfg['delivery'], change):
                self.denied('merged', 'invalid transition')
        policy = self.cfg['delivery'].pop('owner_merge')
        self.denied('merged', 'invalid transition')
        self.cfg['delivery']['owner_merge'] = policy
        # Only an observed merge by a configured merger counts.
        for field, value in [('merged_by', 'some-bot'), ('merged_by', None), ('state', 'OPEN'), ('merge_commit', None)]:
            with self.subTest(field=field), patch.dict(self.pr, {field: value}):
                self.denied('merged', 'invalid transition')
        # Implementation and delivery identity still bind the merged PR to this task.
        for field, value in [('head', 'c' * 40), ('base', 'other')]:
            with self.subTest(field=field), patch.dict(self.pr, {field: value}):
                self.denied('merged', 'pull_request')
        self.snap['paths'] = ['src-other/parser.py']
        self.denied('merged', 'unauthorized_changes')
        self.snap['paths'] = ['src/parser.py']
        self.move('merged')
        self.assertEqual(json.loads(self.t['history'][-2]['reason']), {'merge_commit': 'b' * 40, 'merged_by': 'owner'})
        self.assertEqual(self.t['history'][-2]['action'], 'owner-merge')
        # Completion still needs the required checks green on the merge SHA.
        for state in ('unavailable', 'pending', 'failed'):
            with self.subTest(post_merge=state), patch.dict(self.pr, {'post_merge': state}):
                self.denied('completed', 'post_merge')
        self.pr['post_merge'] = 'passed'
        self.move('completed')
        metrics = rules.metrics(self.tasks)
        self.assertEqual((metrics['completed'], metrics['owner_merges']), (1, 1))

    def test_readiness_path_completion_is_unchanged_by_policy(self):
        # A task merged through readiness gates does not skip them at completion.
        self.owner_ready()
        self.t.update(status='merged', history=[])
        self.pr['post_merge'] = 'passed'
        self.denied('completed', 'gates not passed')

    def test_owner_closes_unverifiable_merge(self):
        self.t['status'] = 'merged'
        self.pr.update(state='MERGED', merge_commit='b' * 40, post_merge='unavailable')
        # The owner must list the task; prose in the reason is not enough.
        self.denied('closed', 'close_unverifiable')
        self.cfg['delivery']['close_unverifiable'] = ['fix']
        for state, message in [('passed', 'complete instead'), ('pending', 'pending'), ('failed', 'failed')]:
            with self.subTest(post_merge=state), patch.dict(self.pr, {'post_merge': state}):
                self.denied('closed', message)
        with patch.dict(self.cfg['delivery'], {'local_only': True}):
            self.denied('closed', 'local-only')
        self.move('closed')
        self.assertEqual(json.loads(self.t['history'][-2]['reason']), {'merge_commit': 'b' * 40, 'post_merge': 'unavailable'})
        self.denied('completed', 'invalid transition')
        metrics = rules.metrics(self.tasks)
        self.assertEqual((metrics['completed'], metrics['closed']), (0, 1))
        # Closed work is never resumed or selected.
        self.assertTrue(rules.selection(self.tasks, self.cfg)['idle'])
        # Only merged tasks with provider merge proof can close.
        self.t.update(status='awaiting_review', history=[])
        self.denied('closed', 'invalid transition')
        self.t.update(status='merged', history=[])
        self.pr.update(state='OPEN', merge_commit=None)
        self.denied('closed', 'merged')

    def test_owner_merge_resumes_pr_tasks_paused_as_blocked(self):
        self.owner_ready()
        for prior in ('delivered', 'awaiting_review', 'awaiting_merge'):
            with self.subTest(prior=prior):
                self.t.update(status=prior, history=[])
                self.move('blocked')
                self.move('merged')
        # Tasks paused before delivery cannot jump to merged.
        self.t.update(status='reviewing', history=[])
        self.move('blocked')
        self.denied('merged', 'invalid transition')
        # Local-only workflows never take the owner path.
        self.cfg['delivery']['local_only'] = True
        self.t.update(status='awaiting_review', history=[])
        self.denied('merged', 'invalid transition')

    def rewritten_ready(self):
        self.owner_ready()
        self.pr['head'] = 'c' * 40
        self.cfg['delivery']['accept_rewritten_heads'] = {'fix': 'c' * 40}
        # The checkout follows the rebase: other commits, and paths brought in by the newer base.
        self.snap.update(head='c' * 40, revision='c' * 40, paths=['ci.yml', 'src/parser.py'], invalid_commits=['e' * 40])

    def test_rewritten_head_needs_exact_owner_approval(self):
        self.rewritten_ready()
        self.t['status'] = 'awaiting_review'
        for approvals in (None, {}, {'fix': 'd' * 40}, {'other': 'c' * 40}):
            with self.subTest(approvals=approvals):
                delivery_cfg = {k: v for k, v in self.cfg['delivery'].items() if k != 'accept_rewritten_heads'}
                if approvals is not None:
                    delivery_cfg['accept_rewritten_heads'] = approvals
                with patch.dict(self.cfg, delivery=delivery_cfg):
                    self.denied('merged', 'gates not passed')
        for field, value in [('merged_by', 'some-bot'), ('merged_by', None), ('state', 'OPEN'), ('state', 'CLOSED'),
                             ('merge_commit', None)]:
            with self.subTest(field=field, value=value), patch.dict(self.pr, {field: value}):
                self.denied('merged', 'invalid transition')
        for field, value in [('base', 'other'), ('branch', 'other')]:
            with self.subTest(field=field), patch.dict(self.pr, {field: value}):
                self.denied('merged', 'pull_request')
        for change in ({'owner_merge': None}, {'provider': 'manual'}):
            with self.subTest(change=change), patch.dict(self.cfg['delivery'], change):
                self.denied('merged', 'invalid transition')

    def test_rewritten_head_does_not_borrow_old_proof(self):
        self.rewritten_ready()
        self.t['status'] = 'awaiting_review'
        # Gates still say the merged head was not the one verified.
        core = rules.gates(self.t, self.cfg, self.snap, 'main')['implementation']
        self.assertEqual({k for k, v in core.items() if v != 'passed'}, rules.CHECKOUT)
        # Recorded checks, reviews and findings of the verified revision are still required.
        with patch.dict(self.t['results'][0], {'exit': 1}):
            self.denied('merged', 'applicable_checks_passed')
        with patch.dict(self.report, {'reviews': {}}):
            self.denied('merged', 'required_reviews_completed')
        proof = deepcopy({k: self.t[k] for k in ('revision', 'results', 'report')})
        self.move('merged')
        self.assertEqual({k: self.t[k] for k in proof}, proof)

    def test_rewritten_head_applies_only_after_delivery(self):
        self.rewritten_ready()
        for status in ('reviewing', 'active', 'verifying'):
            self.t.update(status=status, history=[])
            self.assertFalse(rules.rewritten(self.t, self.cfg, self.pr))
            self.move('blocked')
            self.assertFalse(rules.rewritten(self.t, self.cfg, self.pr))
            self.denied('merged', 'invalid transition')
        for status in ('delivered', 'awaiting_review', 'awaiting_merge'):
            with self.subTest(status=status):
                self.t.update(status=status, history=[])
                self.move('blocked')
                self.move('merged')

    def test_rewritten_head_keeps_final_state_rules(self):
        self.rewritten_ready()
        self.cfg['delivery']['close_unverifiable'] = ['fix']
        for post, completes, closes in [('passed', True, False), ('unavailable', False, True),
                                        ('pending', False, False), ('failed', False, False)]:
            for target, allowed in [('completed', completes), ('closed', closes)]:
                with self.subTest(post_merge=post, target=target):
                    self.t.update(status='awaiting_review', history=[])
                    self.pr['post_merge'] = post
                    self.move('merged')
                    if allowed:
                        self.move(target)
                        self.assertEqual(self.t['status'], target)
                    else:
                        self.denied(target, 'post.merge')
        self.t.update(status='merged', history=[])
        self.pr['post_merge'] = 'unavailable'
        self.cfg['delivery']['close_unverifiable'] = []
        self.denied('closed', 'close_unverifiable')

    def test_rewritten_head_setting_is_optional_and_strict(self):
        old = deepcopy(self.cfg)
        del old['delivery']['accept_rewritten_heads']
        rules.configuration(old)
        for value in ({}, {'fix': 'c' * 40}):
            self.cfg['delivery']['accept_rewritten_heads'] = value
            rules.configuration(self.cfg)
        for value in ({'fix': 'c' * 7}, {'fix': 'C' * 40}, {'Bad ID': 'c' * 40}, {'fix': None}, ['fix'], None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.cfg['delivery']['accept_rewritten_heads'] = value
                rules.configuration(self.cfg)

    def test_delivery_checks_scope_and_pr_identity(self):
        for field, value in [('head', 'c' * 40), ('branch', 'other'), ('base', 'other'), ('state', 'CLOSED')]:
            with self.subTest(field=field), patch.dict(self.pr, {field: value}):
                self.denied('delivered', 'pull_request')
        self.snap['paths'] = ['src-other/parser.py']
        self.denied('delivered', 'unauthorized_changes')
        self.snap.update(paths=['src/parser.py'], clean=False)
        self.denied('delivered', 'branch_scope_verified')

    def test_verification_is_revision_bound(self):
        self.t['status'] = 'verifying'
        self.snap['revision'] = 'changed'
        self.denied('reviewing', 'revision_verified')
        self.snap['revision'] = HEAD
        result = self.t['results'][0]
        result['revision'] = 'old'
        self.denied('reviewing', 'pending')
        self.t['results'].append(dict(result, revision=HEAD, exit=1))
        self.denied('reviewing', 'failed')
        self.t['results'].append(dict(result, revision=HEAD))
        self.move('reviewing')

    def test_rework_spends_correct_budget_and_invalidates_review(self):
        for old, ci, action in [('verifying', 'passed', 'retry'), ('reviewing', 'passed', 'review'),
                                ('awaiting_review', 'failed', 'ci')]:
            with self.subTest(old=old), patch.dict(self.t, status=old, history=[]):
                self.pr['ci'] = ci
                self.move('active')
                self.assertEqual(rules.counts(self.t)[action], 1)
                self.assertIsNone(self.t['revision'])
                self.assertIsNone(self.t['report'])

    def test_review_and_findings(self):
        with patch.dict(self.report['reviews']):
            del self.report['reviews']['red-team']
            self.denied('delivered', 'required_reviews_completed')
        finding = dict(id='f1', agent='red-team', claim='throws', evidence=['trace'], consequence='crash',
                       reproduction='parse zero', resolution_criteria='returns zero', status='open', resolution=None)
        self.report['findings'] = [finding]
        for level in ['BLOCKER', 'MAJOR']:
            finding['classification'] = level
            rules.validate_task(self.t)
            self.denied('delivered', level)
        for changes, message in [({'evidence': []}, 'unsupported finding'),
                                 ({'status': 'resolved'}, 'missing disposition'),
                                 (dict(classification='BLOCKER', status='accepted', resolution='waived'), 'cannot accept')]:
            with patch.dict(finding, changes), self.assertRaisesRegex(ValueError, message):
                rules.validate_task(self.t)
        self.report['findings'].append(dict(finding, claim='different'))
        with self.assertRaisesRegex(ValueError, 'duplicate finding'):
            rules.validate_task(self.t)
        self.report['findings'].pop()
        finding.update(status='resolved', resolution='test_zero passed')
        rules.validate_task(self.t)
        self.move('delivered')


class AdapterTest(unittest.TestCase):
    def test_ci_rollup(self):
        for states, expected in [([], 'unavailable'), (['SKIPPED'], 'unavailable'),
                                 (['SUCCESS', 'QUEUED'], 'pending'), (['PENDING', 'FAILURE'], 'failed'),
                                 (['SUCCESS'], 'passed')]:
            with self.subTest(states=states):
                self.assertEqual(delivery.ci_status([{'state': s} for s in states]), expected)

    @patch('delivery.output')
    def test_github_requires_independent_protection_evidence(self, output):
        pr = dict(url='https://example.org/pull/1', headRefName=BRANCH, headRefOid=HEAD,
                  baseRefName='main', state='OPEN', reviewDecision='APPROVED', mergeable='MERGEABLE',
                  statusCheckRollup=[{'conclusion': 'SUCCESS'}], mergeStateStatus='CLEAN',
                  mergeCommit=None, isCrossRepository=False)
        for required, expected in [(ValueError('unavailable'), 'unavailable'), ('[]', 'unavailable'),
                                   ('[{"state":"SUCCESS"}]', 'passed')]:
            with self.subTest(required=required):
                output.side_effect = [json.dumps(pr), 'true', required]
                result = rules.validate('delivery', delivery.github('.', BRANCH))
                self.assertEqual(result['protection'], expected)
                self.assertEqual(result['post_merge'], 'unavailable')
        merged = dict(pr, state='MERGED', mergeCommit={'oid': HEAD}, mergeStateStatus='UNKNOWN', mergedBy={'login': 'owner'})
        policy = {'mergers': ['owner'], 'required_checks': ['types', 'unit']}
        def runs(**conclusions):
            return json.dumps([{'total_count': len(conclusions), 'check_runs': [
                dict(name=n, head_sha=HEAD, status='completed', conclusion=c) for n, c in conclusions.items()]}])
        for protected, checks, expected in [
                ('false', runs(types='success', unit='success', other='success'), 'passed'),
                ('false', runs(types='success', unit='failure'), 'failed'),
                ('false', runs(types='success', unit='skipped'), 'unavailable'),
                ('false', runs(types='success', other='success'), 'unavailable'),  # required check missing
                ('false', runs(), 'unavailable'),
                ('false', ValueError('gh failed'), 'unavailable'),
                (ValueError('HTTP 403'), None, 'unavailable')]:  # protection unknown: fail closed
            with self.subTest(protected=protected, checks=checks):
                output.side_effect = [json.dumps(merged), protected] + ([checks] if checks else [])
                result = rules.validate('delivery', delivery.github('.', BRANCH, policy=policy))
                self.assertEqual((result['post_merge'], result['merged_by']), (expected, 'owner'))
        # A protected base keeps GitHub's required checks even with the policy.
        output.side_effect = [json.dumps(merged), 'true', '[{"name":"gh-required","state":"SUCCESS"}]',
                              runs(types='success', unit='success')]
        self.assertEqual(delivery.github('.', BRANCH, policy=policy)['post_merge'], 'unavailable')
        output.side_effect = [json.dumps(merged), 'true', '[{"name":"gh-required","state":"SUCCESS"}]',
                              runs(**{'gh-required': 'success'})]
        self.assertEqual(delivery.github('.', BRANCH, policy=policy)['post_merge'], 'passed')
        # Without the policy an unprotected base yields no post-merge evidence.
        output.side_effect = [json.dumps(merged), 'false']
        self.assertEqual(delivery.github('.', BRANCH)['post_merge'], 'unavailable')
        output.side_effect = [json.dumps(dict(pr, isCrossRepository=True))]
        with self.assertRaisesRegex(ValueError, 'foreign branch'):
            delivery.github('.', BRANCH)
