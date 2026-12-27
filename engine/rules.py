"""Pure qualification, ordering, review and lifecycle rules."""
from collections import Counter
from datetime import datetime
from functools import lru_cache
from graphlib import TopologicalSorter, CycleError
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

SCHEMAS = Path(__file__).resolve().parent / 'schemas'
ACTIVE = {'active', 'verifying', 'reviewing'}
PR = {'delivered', 'awaiting_review', 'awaiting_merge'}
CHECKOUT = {'revision_verified', 'conventional_commits', 'unauthorized_changes'}  # gates read from the task's checkout
FINAL = {'completed', 'closed', 'cancelled', 'rejected'}
DONE = {'completed', 'closed'}  # merged work; closed lacks post-merge proof by owner decision
EDGES = {
    'discovered': {'qualified', 'rejected'}, 'qualified': {'ready', 'rejected'},
    'ready': {'active', 'rejected'}, 'active': {'verifying'},
    'verifying': {'active', 'reviewing'}, 'reviewing': {'active', 'delivered', 'completed'},
    'delivered': {'awaiting_review', 'active'}, 'awaiting_review': {'awaiting_merge', 'active'},
    'awaiting_merge': {'active', 'awaiting_review', 'merged'}, 'merged': {'completed', 'closed'},
}
LIMITS = {'retry': 'max_implementation_retries', 'challenge': 'max_challenge_rounds',
          'review': 'max_review_iterations', 'ci': 'max_ci_retries'}
REVIEWS = {'docs': [], 'bug': ['red-team'], 'feature': ['architect', 'red-team'],
           'refactor': ['skeptic', 'architect', 'red-team'], 'factory': ['skeptic', 'evolution-critic'],
           'dependency': ['skeptic', 'architect'], 'performance': ['skeptic'],
           'improvement': ['skeptic', 'red-team'], 'ci': ['ci-strategist', 'red-team']}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


@lru_cache(None)
def validator(name):
    schema = load(SCHEMAS / (name + '.schema.json'))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate(name, value):
    error = next(validator(name).iter_errors(value), None)
    if error:
        raise ValueError(f'{name} {error.json_path}: {error.message}')
    return value


def configuration(value):
    d = validate('config', value)['delivery']
    full = value['mode'] == 'fully_autonomous'
    require(full == bool(d['merge']) and (not full or (d['owner_authorization'] and d['merge_categories'] and not d['local_only'])),
            'automatic merge requires full mode, owner authorization, eligible categories and remote gates')
    return value


def improvement(t):
    return t['priority'] >= 7 or t['kind'] in ('improvement', 'performance', 'factory')


def reviews(t):
    needed = set(REVIEWS[t['kind']])
    if improvement(t):
        needed.add('skeptic')
    if t['risk'] == 'high':
        needed.update(['architect', 'red-team'])
    if needed or t['risk'] != 'low' or t['kind'] != 'docs':
        needed.update(['reviewer', 'auditor'])
    return sorted(needed)


def validate_task(t):
    validate('task', t)
    validate('decision', t['authorization'])
    datetime.strptime(t['created'], '%Y-%m-%dT%H:%M:%SZ')
    if t['evidence'] is not None:
        validate('evidence', t['evidence'])
    require(t['priority'] != 8 or t['kind'] == 'factory', 'P8 is factory-only')
    for name in t['scope'] + [t['repository']]:
        require(not Path(name).is_absolute() and '..' not in Path(name).parts, 'unsafe path')
    for path in t['scope']:
        require(Path(path).parts and str(Path(path)) == path, 'use canonical, narrow scope')
        factory = Path(path).parts[0] in ('.factory', 'AGENTS.md', 'CLAUDE.md')
        require(factory == (t['kind'] == 'factory'), 'isolate factory changes')
    if t['status'] == 'blocked':
        require(any(x['action'].startswith('pause:') for x in t['history']), 'missing pause history')
    if t['delivery'] is not None:
        validate('delivery', t['delivery'])
    r = t['report']
    if r is not None:
        validate('report', r)
        validate('decision', r['decision'])
        ids = set()
        for f in r['findings']:
            validate('finding', f)
            require(f['id'] not in ids, 'duplicate finding')
            ids.add(f['id'])
            require(f['evidence'] or f['classification'] in ('HYPOTHESIS', 'PREFERENCE'), 'unsupported finding')
            require(f['status'] == 'open' or f['resolution'], 'missing disposition evidence')
            require(not (f['classification'] == 'BLOCKER' and f['status'] == 'accepted'), 'cannot accept blocker')
    return t


def validate_tasks(tasks):
    for key, task in tasks.items():
        require(validate_task(task)['id'] == key, 'task key mismatch')
    try:
        TopologicalSorter({k: v['dependencies'] for k, v in sorted(tasks.items())}).prepare()
    except CycleError as exc:
        raise ValueError('dependency cycle: ' + ' -> '.join(exc.args[1])) from exc


def qualify(t):
    require(t['authorization']['outcome'] == 'accepted', 'authorization not confirmed')
    require(not improvement(t) or t['evidence'], 'improvement requires baseline and evidence')
    approvals = t.get('owner_approvals', {})
    if t['kind'] in ('dependency', 'ci') or t['risk'] == 'high':
        require(t['kind'] in approvals, 'explicit owner approval required for ' + t['kind'])
    if t['kind'] == 'factory':
        require({'factory-tests', 'replay'} <= t['checks'].keys(), 'factory requires tests and representative replay')
        for path in t['scope']:
            if path in ('AGENTS.md', 'CLAUDE.md', '.factory', '.factory/config.yaml', '.factory/FACTORY.md') or path.startswith('.factory/governance'):
                require('governance' in approvals, 'owner decision required for governance')


def counts(t):
    return Counter(e['action'] for e in t['history'])


def capacity(tasks, cfg, t):
    e = cfg['execution']
    others = [x for x in tasks.values() if x['id'] != t['id']]
    require(sum(x['status'] in ACTIVE for x in others) < e['max_active_tasks'], 'active limit')
    if not cfg['delivery']['local_only']:
        opened = sum(bool(x['delivery'] and x['delivery']['state'] == 'OPEN') for x in others)
        require(opened < e['max_open_pull_requests'], 'PR limit')


def eligible(t, tasks, cfg):
    require(t['status'] == 'ready', 'not ready')
    qualify(t)
    for dep in t['dependencies']:
        require(tasks.get(dep, {}).get('status') in DONE, 'waiting for ' + dep)
    capacity(tasks, cfg, t)


def selection(tasks, cfg):
    options, excluded = [], {}
    for key, t in sorted(tasks.items()):
        if t['status'] in FINAL:
            continue
        try:
            eligible(t, tasks, cfg)
            options.append(t)
        except ValueError as err:
            excluded[key] = str(err)
    def order(t):
        return (t['priority'], -t['severity'], -t['impact'], -t['confidence'], t['effort'], t['created'], t['id'])
    best = min(options, key=order, default=None)
    resume = []
    for key, t in sorted(tasks.items()):
        d = t['delivery'] or {}
        if t['status'] == 'merged':
            # Waiting on post-merge evidence must not starve equally urgent new work.
            resume.append((min(4, t['priority']), 1, key, 'reconcile interrupted work'))
        elif t['status'] in ACTIVE and not best:
            resume.append((min(4, t['priority']), 0, key, 'reconcile interrupted work'))
        elif t['status'] in PR:
            cause = next(((p, field) for p, field in [(2, 'ci'), (3, 'approval'), (4, 'conflicts_clear')]
                          if d.get(field) == 'failed'), None)
            if cause:
                action = 'ci' if cause[0] == 2 else 'review'
                if counts(t)[action] < cfg['execution'][LIMITS[action]]:
                    resume.append((cause[0], 0, key, cause[1]))
                else:
                    excluded[key] = action + ' budget exhausted'
            elif d.get('state') == 'MERGED':
                resume.append((4, 0, key, 'confirm merge'))
    if resume and (not best or min(resume)[:2] <= (best['priority'], 0)):
        priority, _, key, cause = min(resume)
        return dict(next=None, resume=key, priority=priority, reason=cause, idle=False, excluded=excluded)
    if not best:
        return dict(next=None, idle=True, excluded=excluded)
    return dict(next=best['id'], idle=False, order=order(best), support=best['support'], excluded=excluded)


def passed(value):
    return 'passed' if value else 'failed'


def stage(t):
    """Current status, or the status a blocked task was paused from."""
    if t['status'] != 'blocked':
        return t['status']
    return next((x['action'][6:] for x in reversed(t['history']) if x['action'].startswith('pause:')), None)


def rewritten(t, cfg, record):
    """Whether record is an owner's merge of a head other than the verified revision, approved by exact SHA in config.

    Only for tasks that already passed the delivery gates. It accepts an observed merge; it proves nothing about the new head.
    """
    policy = owner_merge(cfg)
    return bool(policy and record and t['revision'] and record['head'] != t['revision']
                and record['head'] == cfg['delivery'].get('accept_rewritten_heads', {}).get(t['id'])
                and record['state'] == 'MERGED' and record['merge_commit']
                and record.get('merged_by') in policy['mergers'] and stage(t) in PR | {'merged'})


def gates(t, cfg, snap, base):
    r, d = t['report'] or {}, t['delivery'] or {}
    local = cfg['delivery']['local_only']
    revision = t['revision']
    results = {x['check']: x['exit'] for x in t['results'] if x['revision'] == revision
               and x['command'] == t['checks'].get(x['check'])}
    checks = [results.get(k) for k in t['checks']]
    findings = r.get('findings', [])
    current = bool(revision and revision == snap['revision'])
    paths = snap['paths']
    scoped = paths is not None and all(any(p == s or p.startswith(s.rstrip('/') + '/') for s in t['scope']) for p in paths)
    proof = r.get('decision', {}).get('outcome') == 'accepted'
    core = dict(valid_task_record='passed', authorization_confirmed=passed(t['authorization']['outcome'] == 'accepted'),
                conventional_commits=passed(snap.get('invalid_commits') == []),
                revision_verified=passed(current), acceptance_criteria_satisfied=passed(set(t['criteria']) == set(r.get('criteria', {}))),
                applicable_checks_passed='failed' if any(checks) else 'pending' if None in checks else 'passed',
                evidence_validated=passed(proof and (not improvement(t) or t['evidence'])),
                required_reviews_completed=passed(set(reviews(t)) <= set(r.get('reviews', {}))),
                unauthorized_changes=passed(scoped and r.get('scope_verified')))
    for level in ('BLOCKER', 'MAJOR'):
        core[level] = passed(not any(f['classification'] == level and f['status'] == 'open' for f in findings))
    if local:
        return dict(implementation=core, remote={'status': 'not_applicable', 'reason': 'explicit local_only policy'})
    branch = snap['branch']
    expected = bool(branch and branch == t['branch'] and branch.startswith(cfg['delivery']['branch_prefix'])
                    and branch.endswith('/' + t['id']) and base and branch != base and snap['clean'] and paths)
    delivery = dict(branch_scope_verified=passed(expected),
                    delivery_authorized=passed(t['authorization']['outcome'] == 'accepted'),
                    pull_request=passed(d.get('state') in ('OPEN', 'MERGED') and d.get('branch') == branch
                                        and (d.get('head') == revision or rewritten(t, cfg, t['delivery']))
                                        and d.get('base') == base))
    merge = {k: d.get(k, 'unavailable') for k in ('ci', 'approval', 'conflicts_clear', 'protection')}
    complete = dict(merged=passed(d.get('state') == 'MERGED' and d.get('merge_commit')),
                    post_merge=d.get('post_merge', 'unavailable'))
    return dict(implementation=core, delivery=delivery, merge=merge, completion=complete)


def enforce(group):
    missing = {name: value for name, value in group.items() if value != 'passed'}
    require(not missing, f'gates not passed: {missing}')


def event(t, action, reason):
    t['history'].append(dict(action=action, reason=reason))


def spend(t, cfg, action, reason):
    require(counts(t)[action] < cfg['execution'][LIMITS[action]], f'{action} budget exhausted')
    event(t, action, reason)


def owner_merge(cfg):
    """Owner-merge policy, or None: a configured merger's merge stands in for merge readiness."""
    d = cfg['delivery']
    return d.get('owner_merge') if d['provider'] != 'manual' and not d['local_only'] else None


def move(t, target, reason, tasks, cfg, checks):
    old = t['status']
    allowed = EDGES.get(old, set())
    # Only a provider-observed merge by a configured merger opens the owner path; the factory never merges here.
    policy = owner_merge(cfg)
    merged_by_owner = bool(policy and checks.get('completion', {}).get('merged') == 'passed'
                           and (t['delivery'] or {}).get('merged_by') in policy['mergers'])
    owner_path = merged_by_owner and (target == 'merged' or (old == 'merged' and counts(t)['owner-merge']))
    if old == 'blocked':
        prior = stage(t)
        require(prior, 'missing pause history')
        allowed = {prior} | ({'merged'} if merged_by_owner and prior in PR else set())
    elif merged_by_owner and old in PR:
        allowed = allowed | {'merged'}
    if old == 'ready' and target == 'active':
        eligible(t, tasks, cfg)
    if old not in FINAL and old != 'merged':
        allowed = allowed | {'cancelled'}
        if old != 'blocked':
            allowed = allowed | {'blocked'}
    require(target in allowed, f'invalid transition {old} -> {target}')
    if target == 'cancelled':
        require(not t['delivery'] or t['delivery']['state'] == 'CLOSED', 'reconcile open or merged PR first')
    if target == 'blocked':
        event(t, 'pause:' + old, reason)
    elif target not in ('rejected', 'cancelled', 'discovered'):
        qualify(t)
        if target in ACTIVE:
            capacity(tasks, cfg, t)
        if old != 'blocked' or target == 'merged':
            if target == 'active' and old != 'ready':
                action = 'retry' if old == 'verifying' else 'ci' if (t['delivery'] or {}).get('ci') == 'failed' else 'review'
                spend(t, cfg, action, reason)
                if t['report']:
                    event(t, 'previous-report', json.dumps(t['report'], sort_keys=True))
                t['revision'] = None
                t['report'] = None
            if target == 'reviewing':
                enforce({k: checks['implementation'][k] for k in ('revision_verified', 'applicable_checks_passed')})
            if target in ('delivered', 'awaiting_merge', 'merged', 'completed'):
                # The checkout gates passed for the verified revision at delivery. They cannot describe a rewritten head,
                # so the owner's approval of that exact SHA stands in for them; `gates` still reports them as they are.
                skip = CHECKOUT if rewritten(t, cfg, t['delivery']) else set()
                enforce({k: v for k, v in checks['implementation'].items() if k not in skip})
                if cfg['delivery']['local_only']:
                    require(target == 'completed', 'local-only workflow')
                else:
                    require(target != 'completed' or old == 'merged', 'PR has not merged')
                    enforce(checks['delivery'])
                    if target != 'delivered' and not owner_path:
                        enforce(checks['merge'])
                    if target == 'merged':
                        enforce({'merged': checks['completion']['merged']})
                        if owner_path:
                            event(t, 'owner-merge', json.dumps(dict(merge_commit=t['delivery']['merge_commit'],
                                                                     merged_by=t['delivery']['merged_by'])))
                    if target == 'completed':
                        enforce(checks['completion'])
            if target == 'closed':
                # Owner decision, recorded in configuration: merged work whose post-merge evidence cannot exist.
                require(not cfg['delivery']['local_only'], 'local-only workflow')
                require(t['id'] in cfg['delivery'].get('close_unverifiable', []), 'owner has not listed this task in delivery.close_unverifiable')
                enforce({'merged': checks['completion']['merged']})
                post = checks['completion']['post_merge']
                require(post != 'passed', 'post-merge checks passed; complete instead')
                require(post == 'unavailable', 'post-merge checks are ' + post + '; fix or wait, do not close')
                event(t, 'close-evidence', json.dumps(dict(merge_commit=t['delivery']['merge_commit'], post_merge=post)))
    event(t, target, reason)
    t['status'] = target


def metrics(tasks):
    rows = list(tasks.values())
    actions = sum((counts(t) for t in rows), Counter())
    return validate('metrics', dict(discovered=len(rows), completed=actions['completed'],
        blocked=sum(t['status'] == 'blocked' for t in rows), implementation_retries=actions['retry'],
        review_iterations=actions['review'], ci_retries=actions['ci'], challenges=actions['challenge'],
        failed_checks=sum(x['exit'] != 0 for t in rows for x in t['results']),
        prs_opened=sum(bool(counts(t)['delivered']) for t in rows), prs_merged=actions['merged'], owner_merges=actions['owner-merge'], closed=actions['closed'],
        verified_improvements=sum(t['status'] == 'completed' and improvement(t) for t in rows)))
