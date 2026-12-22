"""Read-only reconciliation. Publishing is a separate, authorized harness operation."""
import hashlib
import json
import os
import re
import subprocess
import sys
from urllib.parse import quote


def run(repo, *args):
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_INDEX_FILE', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GH_REPO')}
    return subprocess.run(args, cwd=repo, capture_output=True, timeout=30, env=env)


def output(repo, *args):
    p = run(repo, *args)
    if p.returncode:
        raise ValueError(f'{args[0]} {args[1]} unavailable (exit {p.returncode})')
    return p.stdout.decode().rstrip('\n')


def git(repo, *args):
    try:
        return output(repo, 'git', *args)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


COMMIT_HEADER = re.compile(r'[a-z][a-z0-9-]*(?:\([^()\s]+\))?!?: \S.*')


def invalid_commits(repo, base, head):
    # Inspect task history only, not commits brought in by merging the base.
    log = output(repo, 'git', 'log', '--first-parent', '--no-merges', '--format=%H %s', f'{base}..{head}', '--')
    return [line.partition(' ')[0] for line in log.splitlines()
            if not COMMIT_HEADER.fullmatch(line.partition(' ')[2])]


def snapshot(repo, base=None):
    head = git(repo, 'rev-parse', '--verify', 'HEAD')
    branch = git(repo, 'branch', '--show-current')
    if not head:
        return dict(head=None, branch=branch, revision=None, clean=None, paths=None)
    changes = output(repo, 'git', 'status', '--porcelain', '-z', '--untracked-files=all')
    paths = output(repo, 'git', 'diff', '--no-renames', '--name-only', '-z', base or 'HEAD', '--')
    extra = output(repo, 'git', 'ls-files', '-z', '--others', '--exclude-standard')
    paths = sorted(set(filter(None, (paths + extra).split('\0'))))
    revision = head
    if changes:
        digest = hashlib.sha256((head + changes).encode())
        for diff in ([], ['--cached']):
            digest.update(output(repo, 'git', 'diff', '--no-ext-diff', '--binary', *diff, 'HEAD', '--').encode())
        for name in filter(None, extra.split('\0')):
            path = repo / name
            if path.is_symlink():
                digest.update(os.readlink(path).encode())
            elif path.is_file():
                digest.update(path.read_bytes())
            else:
                raise ValueError('cannot fingerprint untracked directory or special file')
        revision += ':' + digest.hexdigest()
    return dict(head=head, branch=branch, revision=revision, clean=not changes, paths=paths,
                invalid_commits=invalid_commits(repo, base, head) if base else None)


def ci_status(checks):
    if not checks:
        return 'unavailable'
    states = [x.get('conclusion') or x.get('state') or x.get('status') for x in checks]
    if any(s in ('FAILURE', 'ERROR', 'TIMED_OUT', 'CANCELLED', 'ACTION_REQUIRED') for s in states):
        return 'failed'
    if all(s == 'SUCCESS' for s in states):
        return 'passed'
    if any(s in ('PENDING', 'QUEUED', 'IN_PROGRESS', 'WAITING') for s in states):
        return 'pending'
    return 'unavailable'


def is_sha(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[0-9a-f]{40}(?:[0-9a-f]{24})?', value))


def post_merge_status(repo, sha, required):
    names = [check['name'] for check in required]
    if not is_sha(sha) or not names or not all(isinstance(n, str) and n.strip() for n in names):
        return 'unavailable'
    endpoint = f'repos/{{owner}}/{{repo}}/commits/{sha}/check-runs?filter=latest&per_page=100'
    pages = json.loads(output(repo, 'gh', 'api', endpoint, '--paginate', '--slurp'))
    runs = [run for page in pages for run in page['check_runs']]
    if not pages or any(page['total_count'] != len(runs) for page in pages):
        return 'unavailable'
    run_names = [r['name'] for r in runs]
    if len(set(names)) != len(names) or any(run_names.count(name) != 1 for name in names):
        return 'unavailable'
    states = []
    for run in runs:
        if run['head_sha'] != sha:
            return 'unavailable'
        state = run['status']
        if state == 'completed':
            state = run['conclusion']
        elif state not in ('pending', 'queued', 'in_progress', 'waiting'):
            return 'unavailable'
        states.append({'state': state.upper() if isinstance(state, str) else None})
    return ci_status(states)


def github(repo, branch, url=None, policy=None):
    """Observe a PR. `policy` (owner-merge config) supplies required checks when the base is unprotected."""
    fields = ('url,headRefName,headRefOid,baseRefName,state,statusCheckRollup,'
              'reviewDecision,mergeable,mergeStateStatus,mergeCommit,mergedBy,isCrossRepository')
    selector = branch
    if url is not None:
        match = re.search(r'/pull/([1-9][0-9]*)$', url)
        if not match:
            raise ValueError('invalid recorded PR URL')
        selector = match[1]
    pr = json.loads(output(repo, 'gh', 'pr', 'view', selector, '--json', fields))
    if pr['headRefName'] != branch or (url is not None and pr['url'] != url):
        raise ValueError('changed PR identity')
    if pr['isCrossRepository'] is not False:
        raise ValueError('foreign branch; verify ownership')
    decision = pr['reviewDecision']
    approval = {'APPROVED': 'passed', 'CHANGES_REQUESTED': 'failed',
                'REVIEW_REQUIRED': 'pending'}.get(decision, 'unavailable')
    conflicts = {'MERGEABLE': 'passed', 'CONFLICTING': 'failed'}.get(pr['mergeable'], 'unavailable')
    # A clean merge state alone does not demonstrate protection or required checks.
    protection = 'unavailable'
    ci = ci_status(pr['statusCheckRollup'])
    merge = (pr['mergeCommit'] or {}).get('oid')
    post_merge = 'unavailable'
    try:
        protected = output(repo, 'gh', 'api', 'repos/{owner}/{repo}/branches/' + quote(pr['baseRefName'], safe=''), '--jq', '.protected')
        if protected == 'false' and policy and pr['state'] == 'MERGED':
            # Free plans cannot enforce required checks; the owner declares them in configuration.
            post_merge = post_merge_status(repo, merge, [{'name': n} for n in policy['required_checks']])
        if protected == 'true' and (pr['mergeStateStatus'] == 'CLEAN' or pr['state'] == 'MERGED'):
            required = json.loads(output(repo, 'gh', 'pr', 'checks', selector, '--required', '--json', 'name,state'))
            if ci_status(required) == 'passed' and pr['mergeStateStatus'] == 'CLEAN':
                protection = 'passed'
            if pr['state'] == 'MERGED':
                post_merge = post_merge_status(repo, merge, required)
    except (ValueError, OSError, subprocess.TimeoutExpired, TypeError, KeyError, AttributeError):
        pass
    return dict(url=pr['url'], head=pr['headRefOid'], branch=pr['headRefName'], base=pr['baseRefName'],
                state=pr['state'], ci=ci, approval=approval, conflicts_clear=conflicts,
                protection=protection, merge_commit=merge, merged_by=(pr.get('mergedBy') or {}).get('login'),
                post_merge=post_merge, source='gh pr view + required checks; merge SHA check runs')


def github_origin(repo, branch):
    metadata = json.loads(output(repo, 'gh', 'repo', 'view', '--json', 'url,defaultBranchRef'))
    default = metadata['defaultBranchRef']['name']
    if not default or default == branch:
        raise ValueError('default branch is unknown or targeted')
    url = metadata['url']
    if not re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+', url):
        raise ValueError('unknown GitHub repository')
    name = url.removeprefix('https://github.com/')
    for flags in ((), ('--push',)):
        remote = output(repo, 'git', 'remote', 'get-url', *flags, '--all', 'origin')
        if remote.removesuffix('.git').lower() not in (url.lower(), 'git@github.com:' + name.lower(),
                                                       'ssh://git@github.com/' + name.lower()):
            raise ValueError('origin does not match GitHub repository')
    return name


def check_new_branch_rules(repo, name, ref):
    # Only this endpoint and a nonexistent feature ref qualify for the plan exception.
    response = run(repo, 'gh', 'api', '--include', f'repos/{name}/rules/branches/{ref}')
    headers, _, body = response.stdout.decode().replace('\r\n', '\n').partition('\n\n')
    status = headers.partition('\n')[0].split()
    if len(status) < 2 or not status[0].startswith('HTTP/'):
        raise ValueError('missing GitHub branch rules status')
    data = json.loads(body)
    if response.returncode == 0 and status[1] == '200' and data == []:
        return
    if (response.returncode == 1 and status[1] == '403' and isinstance(data, dict)
            and data.get('status') == '403'
            and data.get('message') == 'Upgrade to GitHub Pro or make this repository public to enable this feature.'):
        print('GitHub plan lacks branch rules lookup; new branch only, server enforcement applies.', file=sys.stderr)
        return
    raise ValueError('feature branch rules present or unknown')


def remote_head(repo, name, branch, base, start):
    refs = output(repo, 'git', 'ls-remote', '--heads', 'origin', 'refs/heads/' + base, 'refs/heads/' + branch)
    heads = {}
    for line in refs.splitlines():
        sha, ref = line.split('\t')
        if not is_sha(sha) or ref in heads:
            raise ValueError('ambiguous remote branches')
        heads[ref] = sha
    base_sha = heads.get('refs/heads/' + base)
    if not base_sha:
        raise ValueError('remote base branch unavailable')
    if base_sha != start:
        output(repo, 'git', 'merge-base', '--is-ancestor', start, base_sha)
    sha = heads.get('refs/heads/' + branch)
    ref = quote(branch, safe='')
    if sha is None:
        check_new_branch_rules(repo, name, ref)
    else:
        info = json.loads(output(repo, 'gh', 'api', f'repos/{name}/branches/{ref}'))
        if info['name'] != branch or info['protected'] is not False or info['commit']['sha'] != sha:
            raise ValueError('protected or inconsistent remote feature branch')
    return sha


def reconcile_prs(repo, name, branch, base, remote, prior, limit):
    # Include closed and merged PRs: an absent open PR does not prove a fresh branch.
    fields = 'url,state,headRefName,headRefOid,baseRefName,isCrossRepository'
    prs = json.loads(output(repo, 'gh', 'pr', 'list', '--repo', name, '--state', 'all', '--head', branch,
                            '--limit', '2', '--json', fields))
    if prior is None:
        if prs != []:
            raise ValueError('reconcile existing PR before publication')
    else:
        expected = dict(url=prior['url'], state='OPEN', headRefName=branch, headRefOid=remote,
                        baseRefName=base, isCrossRepository=False)
        if (not remote or prior['state'] != 'OPEN' or prior['branch'] != branch or prior['base'] != base
                or prior['head'] != remote or prs != [expected] or prs[0]['isCrossRepository'] is not False):
            raise ValueError('reconcile changed or missing PR before publication')

    pages = json.loads(output(repo, 'gh', 'api', f'repos/{name}/pulls?state=open&per_page=100', '--paginate', '--slurp'))
    if not isinstance(pages, list) or not pages or not all(isinstance(page, list) for page in pages):
        raise ValueError('unknown open PR capacity')
    owned = [p for page in pages for p in page if p['head']['ref'].startswith('factory/')]
    matches = [p['html_url'] for p in owned if p['head']['ref'] == branch]
    if matches != ([prior['url']] if prior else []):
        raise ValueError('inconsistent open PR listing')
    if type(limit) is not int or len(owned) + (prior is None) > limit:
        raise ValueError('GitHub factory PR limit reached')


def preflight(repo, t, base, op, limit):
    """Read-only, point-in-time GitHub publication checks. Raise ValueError on uncertainty."""
    try:
        branch, head, start, prior = t['branch'], t['revision'], t['base'], t['delivery']
        push = op == 'push_feature_branch'
        if not push and op not in ('open_pull_request', 'update_pull_request'):
            raise ValueError('unknown publication operation')
        if (not base or not branch.startswith('factory/') or branch == base or not is_sha(start)
                or not is_sha(head) or head == start or output(repo, 'git', 'branch', '--show-current') != branch
                or output(repo, 'git', 'rev-parse', '--verify', 'HEAD') != head):
            raise ValueError('unverified local feature branch or revision')
        output(repo, 'git', 'merge-base', '--is-ancestor', start, head)
        name = github_origin(repo, branch)
        remote = remote_head(repo, name, branch, base, start)
        if push:
            if remote is not None:
                if prior is None or remote == head:
                    raise ValueError('reconcile existing or already pushed feature branch')
                output(repo, 'git', 'merge-base', '--is-ancestor', remote, head)
        elif remote != head or (prior is None) != (op == 'open_pull_request'):
            raise ValueError('remote head or recorded PR does not match operation')
        reconcile_prs(repo, name, branch, base, remote, prior, limit)
    except (OSError, subprocess.TimeoutExpired, KeyError, TypeError, AttributeError) as exc:
        raise ValueError('GitHub preflight evidence unavailable') from exc


def base_name(repo, config):
    name = config['delivery']['base_branch']
    if name != 'auto':
        return name
    ref = git(repo, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD')
    return ref.removeprefix('origin/') if ref else None
