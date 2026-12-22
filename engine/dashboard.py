"""Optional, read-only local view of the ledger. Never writes, locks, runs Git or calls a provider."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import signal

from rules import configuration, load, metrics, reviews, selection, validate_tasks
from workspace import VERSION, compatible

PAGE = Path(__file__).with_name('dashboard.html')
HEADERS = {
    'Cache-Control': 'no-store',
    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
}


def checks(task):
    """Latest recorded exit per planned check, for the revision last verified."""
    latest = {r['check']: r['exit'] for r in task['results']
              if r['revision'] == task['revision'] and r['command'] == task['checks'].get(r['check'])}
    return [dict(name=name, command=argv, exit=latest.get(name)) for name, argv in task['checks'].items()]


def summary(task):
    report = task['report'] or {}
    stage = task['status']
    if stage == 'blocked':
        stage = next(e['action'][6:] for e in reversed(task['history']) if e['action'].startswith('pause:'))
    return dict(
        {key: task[key] for key in ('id', 'title', 'status', 'kind', 'risk', 'priority', 'created', 'objective',
                                    'source', 'scope', 'dependencies', 'branch', 'delivery')},
        stage=stage, checks=checks(task),
        criteria=[dict(text=text, evidence=report.get('criteria', {}).get(text)) for text in task['criteria']],
        reviews=[dict(role=role, result=report.get('reviews', {}).get(role)) for role in reviews(task)],
        findings=[{key: f.get(key) for key in ('id', 'classification', 'claim', 'status')}
                  for f in report.get('findings', [])],
        history=[e for e in task['history'] if e['action'] not in ('observe', 'previous-report')
                 and not e['action'].startswith('pause:')])


def state(home):
    config = load(home / 'config.yaml')
    compatible(config)
    configuration(config)
    # Writers replace the ledger atomically, so reading needs no lock and never delays an agent.
    ledger = load(home / 'work/ledger.json')
    tasks = ledger['tasks']
    validate_tasks(tasks)
    pending = ledger['pending'] or {}
    running = sorted({pending['task']} if isinstance(pending.get('task'), str) else pending)
    return dict(project=home.parent.name, version=VERSION, mode=config['mode'],
                local_only=config['delivery']['local_only'], limits=config['execution'],
                selection=selection(tasks, config), metrics=metrics(tasks), running=running,
                tasks=[summary(task) for _, task in sorted(tasks.items())])


def server(home, port=0):
    """Loopback server under an unguessable path: other sites and local users cannot read the ledger."""
    base = '/' + secrets.token_urlsafe(16) + '/'

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, kind = 200, 'text/html; charset=utf-8'
            if self.path == base:
                body = PAGE.read_bytes()
            elif self.path == base + 'state':
                kind = 'application/json'
                try:
                    data = state(home)
                except (ValueError, OSError, KeyError, TypeError, StopIteration) as exc:
                    code, data = 503, {'error': str(exc)}
                body = json.dumps(data).encode()
            else:
                code, kind, body = 404, 'text/plain', b'not found\n'
            self.send_response(code)
            for name, value in {**HEADERS, 'Content-Type': kind, 'Content-Length': str(len(body))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    httpd.daemon_threads = True
    return httpd, f'http://127.0.0.1:{httpd.server_port}{base}'


def serve(home, port=0):
    state(home)  # Fail now rather than in the browser.
    httpd, url = server(home, port)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    print(json.dumps({'url': url}), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
