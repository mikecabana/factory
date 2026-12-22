"""Read-only GitHub adapter tests, with no repository or network access."""
import json
import subprocess
import unittest
from unittest.mock import patch

import delivery
import rules


BASE, OLD, HEAD, MERGE = (c * 40 for c in 'abcd')
BRANCH = 'factory/docs/fix'
URL = 'https://github.com/org/project'
PR_URL = URL + '/pull/42'


class PostMergeTest(unittest.TestCase):
    def setUp(self):
        self.pr = dict(url=PR_URL, headRefName=BRANCH, headRefOid=HEAD, baseRefName='main', state='MERGED',
                       reviewDecision='APPROVED', mergeable='UNKNOWN', mergeStateStatus='UNKNOWN',
                       statusCheckRollup=[{'conclusion': 'SUCCESS'}], isCrossRepository=False,
                       mergeCommit={'oid': MERGE})
        self.required = [dict(name='test', state='SUCCESS'), dict(name='lint', state='SUCCESS')]
        self.runs = [dict(name=r['name'], status='completed', conclusion='success', head_sha=MERGE)
                     for r in self.required]

    def observe(self):
        pages = [dict(total_count=len(self.runs), check_runs=[run]) for run in self.runs]
        with patch('delivery.output', side_effect=[json.dumps(self.pr), 'true', json.dumps(self.required),
                                                   json.dumps(pages)]) as output:
            result = rules.validate('delivery', delivery.github('.', BRANCH, PR_URL))
        self.assertIn('42', output.call_args_list[0].args)
        self.assertIn('42', output.call_args_list[2].args)
        if len(output.call_args_list) == 4:
            self.assertIn(f'/commits/{MERGE}/check-runs?', output.call_args.args[3])
        return result['post_merge']

    def test_exact_merge_checks(self):
        self.assertEqual(self.observe(), 'passed')
        for changes, status in [(dict(head_sha=HEAD), 'unavailable'), (dict(name='other'), 'unavailable'),
                                (dict(status='queued', conclusion=None), 'pending'),
                                (dict(conclusion='failure'), 'failed'), (dict(conclusion='skipped'), 'unavailable')]:
            with self.subTest(changes=changes), patch.dict(self.runs[1], changes):
                self.assertEqual(self.observe(), status)

    def test_missing_evidence_never_passes(self):
        self.required.append(self.required[0])
        self.assertEqual(self.observe(), 'unavailable')
        self.required = [{}]
        self.assertEqual(self.observe(), 'unavailable')
        self.required = []
        self.assertEqual(self.observe(), 'unavailable')
        with patch('delivery.output', side_effect=[json.dumps(self.pr), 'true', '[{"name":"test","state":"SUCCESS"}]',
                                                   ValueError('not available')]):
            self.assertEqual(delivery.github('.', BRANCH, PR_URL)['post_merge'], 'unavailable')

    def test_changed_identity_rejected(self):
        with patch('delivery.output', return_value=json.dumps(self.pr)), self.assertRaises(ValueError):
            delivery.github('.', BRANCH, URL + '/pull/11')


class PreflightTest(unittest.TestCase):
    def setUp(self):
        self.task = dict(branch=BRANCH, revision=HEAD, base=BASE, delivery=None)
        self.remote = None
        self.push_url = 'git@github.com:org/project.git'
        self.rules = []
        self.default = 'main'
        self.http = 200
        self.exit = 0
        self.prs = []
        self.open = [[{'head': {'ref': 'unrelated'}}], []]
        self.info = dict(name=BRANCH, protected=False, commit=dict(sha=HEAD))
        self.ancestors = {(BASE, HEAD), (OLD, HEAD)}

    def read(self, repo, *args):
        if args[:2] == ('git', 'branch'):
            return BRANCH
        if args[:2] == ('git', 'rev-parse'):
            return HEAD
        if args[:3] == ('git', 'merge-base', '--is-ancestor'):
            if args[3:] not in self.ancestors:
                raise ValueError('unrelated commits')
            return ''
        if args[:3] == ('git', 'remote', 'get-url'):
            return self.push_url if '--push' in args else URL
        if args[:2] == ('git', 'ls-remote'):
            return BASE + '\trefs/heads/main' + (f'\n{self.remote}\trefs/heads/{BRANCH}' if self.remote else '')
        if args[:3] == ('gh', 'repo', 'view'):
            return json.dumps(dict(url=URL, defaultBranchRef=dict(name=self.default)))
        if args[:3] == ('gh', 'pr', 'list'):
            self.assertIn('all', args)
            self.assertIn(BRANCH, args)
            return json.dumps(self.prs)
        if args[:2] == ('gh', 'api'):
            endpoint = args[2]
            if '/branches/' in endpoint:
                return json.dumps(self.info)
            if '/pulls?' in endpoint:
                self.assertIn('--paginate', args)
                return json.dumps(self.open)
        self.fail(f'unexpected command {args}')

    def permit(self, op='push_feature_branch'):
        payload = f'HTTP/2.0 {self.http} Test\nX-Test: 1\r\n\r\n{json.dumps(self.rules)}'.encode()
        response = subprocess.CompletedProcess([], self.exit, stdout=payload)
        with patch('delivery.output', side_effect=self.read), patch('delivery.run', return_value=response) as run:
            delivery.preflight('.', self.task, 'main', op, 1)
            if self.remote is None:
                run.assert_called_once_with('.', 'gh', 'api', '--include',
                                            'repos/org/project/rules/branches/factory%2Fdocs%2Ffix')
            else:
                run.assert_not_called()

    def existing(self, sha):
        self.remote = self.info['commit']['sha'] = sha
        self.task['delivery'] = dict(branch=BRANCH, base='main', head=sha, url=PR_URL, state='OPEN')
        self.prs = [dict(url=PR_URL, headRefName=BRANCH, headRefOid=sha, baseRefName='main',
                         state='OPEN', isCrossRepository=False)]
        self.open[1] = [dict(head=dict(ref=BRANCH), html_url=PR_URL)]

    def test_first_push_then_open(self):
        self.permit()
        with self.assertRaises(ValueError):
            self.permit('open_pull_request')
        self.remote = HEAD
        self.permit('open_pull_request')
        for op in ('push_feature_branch', 'update_pull_request', 'merge'):
            with self.subTest(op=op), self.assertRaises(ValueError):
                self.permit(op)
        self.prs = [{'state': 'CLOSED'}]
        with self.assertRaises(ValueError):
            self.permit('open_pull_request')

    def test_plan_restriction_only_allows_fresh_non_default_branch(self):
        self.http, self.exit = 403, 1
        self.rules = dict(status='403', message='Upgrade to GitHub Pro or make this repository public to enable this feature.')
        self.permit()
        for default in (None, BRANCH):
            self.default = default
            with self.assertRaisesRegex(ValueError, 'default branch'):
                self.permit()
        self.default = 'main'
        self.prs = [dict(state='CLOSED')]
        with self.assertRaisesRegex(ValueError, 'existing PR'):
            self.permit()
        self.prs = []
        self.remote = HEAD
        self.info['protected'] = True
        with self.assertRaisesRegex(ValueError, 'protected'):
            self.permit('open_pull_request')

    def test_other_errors_are_not_plan_restrictions(self):
        self.exit = 1
        message = 'Upgrade to GitHub Pro or make this repository public to enable this feature.'
        for status, body in [(403, dict(status='403', message='Resource not accessible by integration')),
                             (403, dict(status='403', message='API rate limit exceeded')),
                             (403, dict(message=message)), (403, []),
                             (401, dict(status='403', message=message)), (500, [])]:
            self.http, self.rules = status, body
            with self.subTest(status=status, body=body), self.assertRaises(ValueError):
                self.permit()

    def test_existing_pr_and_fast_forward(self):
        self.existing(OLD)
        self.permit()
        self.ancestors.remove((OLD, HEAD))
        with self.assertRaises(ValueError):
            self.permit()
        self.existing(HEAD)
        self.permit('update_pull_request')
        for changes in [dict(url='other'), dict(state='CLOSED'), dict(headRefOid=OLD),
                        dict(baseRefName='other'), dict(isCrossRepository=True)]:
            with self.subTest(changes=changes), patch.dict(self.prs[0], changes), self.assertRaises(ValueError):
                self.permit('update_pull_request')

    def test_unknown_or_changed_branch(self):
        for changes in [dict(base=MERGE), dict(base=OLD), dict(branch='other'), dict(revision=OLD)]:
            with self.subTest(changes=changes), patch.dict(self.task, changes), self.assertRaises(ValueError):
                self.permit()
        self.rules = [{'type': 'creation'}]
        with self.assertRaises(ValueError):
            self.permit()
        self.remote = HEAD
        for changes in [dict(protected=None), dict(protected=True), dict(commit=dict(sha=OLD))]:
            with self.subTest(changes=changes), patch.dict(self.info, changes), self.assertRaises(ValueError):
                self.permit('open_pull_request')

    def test_capacity_and_unknown_remote(self):
        self.open[1] = [dict(head=dict(ref='factory/other'))]
        with self.assertRaisesRegex(ValueError, 'limit'):
            self.permit()
        self.push_url = 'git@github.com:org/fork.git'
        with self.assertRaisesRegex(ValueError, 'origin'):
            self.permit()
        with patch('delivery.output', side_effect=subprocess.TimeoutExpired('git', 30)), self.assertRaises(ValueError):
            delivery.preflight('.', self.task, 'main', 'push_feature_branch', 1)
