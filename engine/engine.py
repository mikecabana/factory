"""Single-writer ledger and command dispatcher. No remote mutations."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import fcntl
import json
import os
import subprocess
import sys
import tempfile

import delivery
from discovery import discover
from rules import (ACTIVE, DONE, FINAL, PR, SCHEMAS, configuration, enforce, event, gates, load, metrics, owner_merge,
                   move, require, reviews, rewritten, selection, spend, validate, validate_tasks, validator)
from workspace import VERSION, canonical_home, common_dir, compatible


def write(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def read_input(name):
    return json.load(sys.stdin) if name == '-' else load(name)


def repository(root, t):
    path = (root / t['repository']).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_dir(), 'repository outside workspace')
    require(delivery.git(path, 'rev-parse', '--show-prefix') == '', 'need repository root and Git')
    common = common_dir(path)
    require(common != Path(delivery.output(path, 'git', 'rev-parse', '--absolute-git-dir')).resolve(),
            'task requires a linked Git worktree, not a primary checkout or clone')
    if (root / '.git').exists():
        require(common == common_dir(root), 'worktree belongs to another repository')
    return path


def task_base(repo, cfg):
    name = delivery.base_name(repo, cfg)
    require(name, 'base branch unavailable')
    return ('refs/heads/' if cfg['delivery']['local_only'] else 'refs/remotes/origin/') + name


def prepare(root, task, cfg):
    require(cfg['delivery']['permissions']['create_branch'], 'branch creation not authorized')
    dest = root / '.factory' / 'work' / task['id']
    require(root / task['repository'] == dest and dest.resolve() == dest, 'use .factory/work/<id> as repository')
    require(not dest.exists(), 'existing path; reconcile with git worktree list before claiming')
    kind = {'factory': 'evolution', 'feature': 'feat', 'bug': 'fix'}.get(task['kind'], task['kind'])
    branch = cfg['delivery']['branch_prefix'] + kind + '/' + task['id']
    delivery.output(root, 'git', 'worktree', 'add', '--no-track', '-b', branch, str(dest), task_base(root, cfg))
    return dict(branch=branch, worktree=str(dest))


def register(tasks, data):
    defaults = dict(status='discovered', report=None, delivery=None, results=[], history=[],
                    revision=None, base=None, branch=None, run=None)
    require(isinstance(data, dict) and not defaults.keys() & data.keys(), 'input contains lifecycle fields')
    t = {**defaults, **data}
    validate('task', t)
    require(t['id'] not in tasks, 'duplicate id')
    for other in tasks.values():
        if other['status'] not in ('cancelled', 'rejected'):
            require(other['objective'].strip().casefold() != t['objective'].strip().casefold(), 'duplicate objective')
    tasks[t['id']] = t
    validate_tasks(tasks)
    return t


def window(db, cfg):
    done = sorted(k for k, t in db['tasks'].items() if t['status'] in DONE)  # closed outcomes get reviewed too
    new = sorted(set(done) - set(db['reviewed']))
    return dict(new=new, failures=db['failures'], due=bool(db['failures']) or len(new) >= cfg['retrospective_interval'])


def context(root, t, cfg):
    repo = repository(root, t)
    snap = delivery.snapshot(repo, t['base'])
    base = delivery.base_name(repo, cfg)
    return repo, snap, base, gates(t, cfg, snap, base)


def recovery(root, t, cfg, remote):
    result = dict(task=t)
    try:
        repo, snap, _, checks = context(root, t, cfg)
        result.update(git=snap, gates=checks)
        if remote and t['branch'] and not cfg['delivery']['local_only']:
            result['observed'] = delivery.github(repo, t['branch'], policy=owner_merge(cfg))
    except (ValueError, OSError, subprocess.TimeoutExpired) as err:
        result['unavailable'] = str(err)
    return result


def reconcile(t, repo, base, cfg, manual=None):
    prior = t['delivery']
    record = validate('delivery', manual if manual is not None else
                      delivery.github(repo, t['branch'], prior['url'] if prior else None, owner_merge(cfg)))
    # A different head needs a recorded PR and the owner's approval of that exact merged SHA.
    accepted = bool(prior) and rewritten(t, cfg, record)
    require(record['branch'] == t['branch'] and (record['head'] == t['revision'] or accepted) and record['base'] == base,
            'stale or unrelated PR')
    require(not prior or prior['url'] == record['url'], 'changed PR identity')
    require((record['state'] == 'MERGED') == bool(record['merge_commit']), 'merge proof mismatch')
    if prior and prior['state'] == 'MERGED':
        require(record['merge_commit'] == prior['merge_commit'] and record['head'] == prior['head'], 'merge revision changed')
    if record['state'] == 'MERGED' and prior and prior['head'] == record['head'] and t['status'] in ('awaiting_merge', 'merged'):
        # GitHub no longer computes mergeability after merge. Retain observed readiness for this exact head.
        record = dict(record)
        for field in ('approval', 'conflicts_clear', 'protection', 'ci'):
            if record[field] == 'unavailable' and prior[field] == 'passed':
                record[field] = 'passed'
    if accepted and record['head'] != prior['head']:
        event(t, 'rewritten-head', json.dumps(dict(old_head=prior['head'], new_head=record['head'],
                                                   merge_commit=record['merge_commit'], merged_by=record['merged_by'])))
    if record != prior:
        event(t, 'observe', json.dumps(record, sort_keys=True))
        t['delivery'] = record
    return record


def dispatch(root, db, cfg, command, args, checkpoint, unlocked):
    tasks = db['tasks']
    current = window(db, cfg)
    if command == 'discover':
        return discover(root)
    if command == 'metrics':
        return metrics(tasks)
    if command == 'next':
        return selection(tasks, cfg)
    if command == 'status':
        return dict(selection=selection(tasks, cfg), retrospective=current, metrics=metrics(tasks),
                    investigations=db['investigations'], pending=db['pending'],
                    work={k: dict(status=t['status'], branch=t['branch'], delivery=t['delivery'],
                                  last=t['history'][-1:] or None) for k, t in tasks.items()})
    if command == 'recover':
        return dict(pending=db['pending'], work={k: recovery(root, tasks[k], cfg, bool(args))
                    for k in sorted(tasks) if tasks[k]['status'] in ACTIVE | PR | {'merged', 'blocked'}})
    if command == 'retrospective':
        if args and (current['new'] or current['failures']):
            db['reviewed'].extend(current['new'])
            db['retrospectives'].append(dict(current, conclusion=args[0]))
            db['failures'] = []
        return current
    if command == 'failure':
        require(args[0].strip(), 'missing failure evidence')
        if args[0] not in db['failures'] and not any(args[0] in r['failures'] for r in db['retrospectives']):
            db['failures'].append(args[0])
        return window(db, cfg)
    if command == 'investigate':
        key, result = args
        require(key.strip() and result.strip(), 'use repository:revision:area and result')
        require(key not in db['investigations'], 'already investigated')
        db['investigations'][key] = result
        return {key: result}
    if command == 'add':
        return register(tasks, read_input(args[0]))
    key, *params = args
    require(key in tasks, 'unknown task')
    t = tasks[key]
    if command == 'validate':
        return dict(task=t, required_reviews=reviews(t))
    if command == 'interrupt':
        require(key in db['pending'], 'no interrupted command')
        event(t, 'interrupted', json.dumps(db['pending'].pop(key)) + ': ' + params[0])
        t['revision'] = None
        return t
    require(key not in db['pending'], 'reconcile interrupted check first')
    if command == 'worktree':
        require(selection(tasks, cfg)['next'] == key, 'not the next eligible task')
        return prepare(root, t, cfg)
    if command == 'note':
        event(t, 'note', params[0])
        return t['history'][-1]
    if command == 'challenge':
        require(t['status'] in ACTIVE, 'challenge requires active work')
        spend(t, cfg, 'challenge', params[0])
        return t
    if command == 'claim':
        run = params[0]
        require(selection(tasks, cfg)['next'] == key, 'not the next eligible task')
        require(sum(x['run'] == run for x in tasks.values()) < cfg['execution']['max_tasks_per_run'], 'run limit')
        repo = repository(root, t)
        for other in tasks.values():
            if other['id'] != key and other['run'] and other['status'] not in FINAL:
                require((root / other['repository']).resolve() != repo, 'worktree already claimed')
        snap = delivery.snapshot(repo)
        require(snap['clean'], 'need clean isolated repository with HEAD')
        require(snap['branch'] and snap['branch'].startswith(cfg['delivery']['branch_prefix']) and
                snap['branch'].endswith('/' + key) and snap['branch'] != delivery.base_name(repo, cfg),
                'use isolated task branch')
        require(delivery.git(repo, 'rev-parse', '--verify', task_base(repo, cfg)) == snap['head'],
                'confirm base and start at configured base revision')
        t.update(run=run, base=snap['head'], branch=snap['branch'])
        move(t, 'active', 'claim ' + run, tasks, cfg, {})
        return t
    if command == 'transition':
        target, reason = params
        require(target != 'active' or t['status'] != 'ready', 'use claim')
        checks = {}
        if target in ('verifying', 'reviewing', 'delivered', 'awaiting_merge', 'merged', 'completed', 'closed'):
            repo, snap, base, checks = context(root, t, cfg)
            require(snap['branch'] == t['branch'], 'restore claimed branch')
            if (target in ('delivered', 'awaiting_merge', 'merged', 'completed', 'closed') and t['delivery']
                    and cfg['delivery']['provider'] != 'manual'):
                reconcile(t, repo, base, cfg)
                checkpoint()
                checks = gates(t, cfg, snap, base)
            if target == 'awaiting_merge':
                require(t['delivery'] and t['delivery']['state'] == 'OPEN', 'need live open PR readiness')
        move(t, target, reason, tasks, cfg, checks)
        return t
    repo, snap, base, checks = context(root, t, cfg)
    if command == 'gates':
        return checks
    if command == 'check':
        name, *argv = params
        require(t['status'] == 'verifying' and name in t['checks'], 'not a planned verification')
        require(argv == t['checks'][name], 'command differs from verification plan')
        require(snap['revision'] and snap['branch'] == t['branch'], 'branch or revision unavailable')
        if t['results'] and t['results'][-1]['exit'] != 0 and t['revision']:
            raise ValueError('return to active for a budgeted retry')
        db['pending'][key] = dict(task=key, command=argv, check=name, revision=snap['revision'])
        checkpoint()
        with unlocked():
            try:
                code = subprocess.run(argv, cwd=repo, stdin=subprocess.DEVNULL, stdout=sys.stderr, timeout=900).returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                print(str(exc), file=sys.stderr)
                code = 125
        t = db['tasks'][key]
        if delivery.snapshot(repo, t['base']) != snap:
            event(t, 'drift', 'repository changed during check ' + name)
            code = 125
        t['revision'] = snap['revision']
        t['results'].append(dict(command=argv, check=name, revision=snap['revision'], exit=code))
        del db['pending'][key]
        return t['results'][-1]
    if command == 'report':
        require(t['status'] == 'reviewing' and t['revision'] == snap['revision'], 'review current verified revision only')
        report = validate('report', read_input(params[0]))
        require(not t['report'], 'return to active before revising a report')
        t['report'] = report
        validate_tasks(tasks)
        for entry in t['history']:
            if entry['action'] == 'previous-report':
                for old in json.loads(entry['reason'])['findings']:
                    new = next((f for f in report['findings'] if f['id'] == old['id']), None)
                    if old['classification'] in ('BLOCKER', 'MAJOR') and old['status'] == 'open':
                        require(new and new['classification'] == old['classification'], 'retain material finding and disposition')
                    if new and old['status'] == 'dismissed' and new['status'] == 'open':
                        require(set(new['evidence']) - set(old['evidence']), 'new evidence required to reopen')
        return gates(t, cfg, snap, base)
    if command in ('observe', 'sync'):
        require(t['status'] in PR | {'reviewing', 'merged', 'blocked'} and not cfg['delivery']['local_only'], 'not a PR task')
        manual = cfg['delivery']['provider'] == 'manual'
        require(manual == (command == 'observe'), 'use sync for GitHub; observe only for manual providers')
        return reconcile(t, repo, base, cfg, read_input(params[0]) if manual else None)
    if command == 'permit':
        op = params[0]
        d = cfg['delivery']
        require(not d['local_only'] and cfg['mode'] != 'supervised', 'human-controlled delivery')
        require(t['status'] in PR | {'reviewing'}, 'not in delivery')
        enforce(checks['implementation'])
        enforce({'branch': checks['delivery']['branch_scope_verified']})
        if op == 'merge':
            require(cfg['mode'] == 'fully_autonomous' and d['merge'] and t['kind'] in d['merge_categories']
                    and t['status'] == 'awaiting_merge' and t['delivery']['state'] == 'OPEN', 'merge not authorized')
            enforce(checks['delivery'])
            enforce(checks['merge'])
            require(cfg['delivery']['provider'] != 'manual', 'manual provider requires human merge')
            fresh = delivery.github(repo, t['branch'])
            require(fresh['state'] == 'OPEN' and fresh['url'] == t['delivery']['url'], 'reconcile PR before merge')
            live = gates({**t, 'delivery': fresh}, cfg, snap, base)
            enforce(live['delivery'])
            enforce(live['merge'])
        else:
            require(op in ('push_feature_branch', 'open_pull_request', 'update_pull_request') and d['permissions'][op], 'not permitted')
            if op == 'open_pull_request':
                require(not t['delivery'], 'reconcile existing PR')
            if op == 'update_pull_request':
                require(t['delivery'] and t['delivery']['state'] == 'OPEN', 'no open PR')
            require(d['provider'] != 'manual', 'manual provider requires human publication')
            delivery.preflight(repo, t, base, op, cfg['execution']['max_open_pull_requests'])
        event(t, 'intent:' + op, snap['head'])
        return dict(operation=op, head=snap['head'], branch=t['branch'])
    raise ValueError('unknown command')


ARGS = {'init': 0, 'doctor': 0, 'discover': 0, 'next': 0, 'status': 0, 'metrics': 0,
        'recover': (0, 1), 'retrospective': (0, 1), 'failure': 1, 'investigate': 2,
        'add': 1, 'note': 2, 'worktree': 1, 'claim': 2, 'validate': 1, 'transition': 3, 'gates': 1, 'report': 2,
        'observe': 2, 'sync': 1, 'check': (3, 256), 'interrupt': 2, 'challenge': 2, 'permit': 2}


def execute(home, command, *args):
    require(command in ARGS, 'commands: ' + ', '.join(ARGS))
    length = ARGS[command]
    lo, hi = length if isinstance(length, tuple) else (length, length)
    require(lo <= len(args) <= hi and all(x.strip() for x in args), 'wrong arguments; see: factory guide REFERENCE')
    require(command != 'recover' or not args or args[0] == '--remote', 'use recover [--remote]')
    home = canonical_home(home)
    cfg = load(home / 'config.yaml')
    compatible(cfg)
    cfg = configuration(cfg)
    state = home / 'work'
    if command == 'init':
        for path in (state, home / 'runtime/state', home / 'runtime/logs', home / 'runtime/cache'):
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'ledger.json'
    with ExitStack() as stack:
        lock = stack.enter_context((state / 'lock').open('a'))
        fcntl.flock(lock, fcntl.LOCK_EX)
        if command == 'init' and not path.exists():
            write(path, dict(tasks={}, reviewed=[], retrospectives=[], failures=[], pending={}, investigations={}))
        db = load(path)
        tasks = db['tasks']
        validate_tasks(tasks)
        # Upgrade the original single pending-command record without losing it.
        if db['pending'] is None:
            db['pending'] = {}
        elif isinstance(db['pending'].get('task'), str):
            db['pending'] = {db['pending']['task']: db['pending']}
        if command in ('check', 'interrupt') and args[0] in tasks:
            guard = stack.enter_context((state / ('check-' + args[0] + '.lock')).open('a'))
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)

        @contextmanager
        def unlocked():
            # Other worktrees can verify while this task's guard stays held.
            fcntl.flock(lock, fcntl.LOCK_UN)
            yield
            fcntl.flock(lock, fcntl.LOCK_EX)
            db.update(load(path))
        if command in ('init', 'doctor'):
            for schema in sorted(SCHEMAS.glob('*.schema.json')):
                validator(schema.name.split('.')[0])
            return dict(valid=True, workspace=str(home.parent), version=VERSION, requires=cfg.get('requires'),
                        base=delivery.base_name(home.parent, cfg), mode=cfg['mode'], python=sys.version.split()[0], tasks=len(tasks))
        before = json.dumps(db)
        result = dispatch(home.parent, db, cfg, command, args, lambda: write(path, db), unlocked)
        if json.dumps(db) != before:
            validate_tasks(db['tasks'])
            write(path, db)
        return result
