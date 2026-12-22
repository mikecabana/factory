"""The dashboard reads the ledger, and does nothing else."""
import http.client
import json
from pathlib import Path
import signal
import subprocess
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

import dashboard
import test_engine
from workspace import PACKAGE


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.fixture = test_engine.FactoryTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.home, self.key = self.fixture.home, self.fixture.key

    def task(self):
        return next(t for t in dashboard.state(self.home)['tasks'] if t['id'] == self.key)

    def test_progress_follows_the_ledger(self):
        self.assertTrue(dashboard.state(self.home)['selection']['idle'])
        self.fixture.start()
        self.assertEqual([c['exit'] for c in self.task()['checks']], [None])
        self.fixture.verify(1)
        self.assertEqual([c['exit'] for c in self.task()['checks']], [1])
        self.fixture.move('active')
        self.assertEqual([c['exit'] for c in self.task()['checks']], [None])  # a retry discards old results
        self.fixture.move('blocked')
        self.assertEqual((self.task()['status'], self.task()['stage']), ('blocked', 'active'))
        self.fixture.move('active')
        self.fixture.move('verifying')
        self.fixture.finish_review()
        self.fixture.move('completed')
        self.assertEqual([c['exit'] for c in self.task()['checks']], [0])
        self.assertTrue(all(c['evidence'] for c in self.task()['criteria']))

    def test_reads_without_waiting_for_a_writer_or_changing_anything(self):
        import fcntl
        self.fixture.ready()
        def files():
            return {p: p.stat().st_mtime_ns for p in self.home.rglob('*') if p.is_file()}
        before = files()
        with (self.home / 'work/lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(dashboard.state(self.home)['selection']['next'], self.key)
        self.assertEqual(files(), before)

    def test_server_is_private_and_read_only(self):
        httpd, url = dashboard.server(self.home)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.assertEqual(httpd.server_address[0], '127.0.0.1')
        self.assertIn("default-src 'none'", urlopen(url).headers['Content-Security-Policy'])
        self.assertEqual(json.load(urlopen(url + 'state'))['tasks'], [])
        root = url[:url.index('/', 8)]
        for path in ('/', '/state', '/guess/state'):
            with self.assertRaises(HTTPError) as caught:
                urlopen(root + path)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()
        connection = http.client.HTTPConnection('127.0.0.1', httpd.server_port)
        self.addCleanup(connection.close)
        connection.request('POST', url[len(root):] + 'state', body='{}')
        self.assertEqual(connection.getresponse().status, 501)
        (self.home / 'config.yaml').write_text('{}')
        with self.assertRaises(HTTPError) as caught:
            urlopen(url + 'state')
        self.assertEqual(caught.exception.code, 503)
        caught.exception.close()

    def test_command_prints_url_and_stops_cleanly(self):
        process = subprocess.Popen([PACKAGE / 'bin/factory', 'dashboard'], cwd=self.fixture.primary,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            url = json.loads(process.stdout.readline())['url']
            self.assertIn('<title>Factory</title>', urlopen(url).read().decode())
        finally:
            process.send_signal(signal.SIGTERM)
            _, errors = process.communicate(timeout=20)
        self.assertEqual((process.returncode, errors), (0, ''))

    def test_page_never_builds_markup_from_ledger_text(self):
        page = Path(dashboard.PAGE).read_text()
        for unsafe in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval('):
            self.assertNotIn(unsafe, page)


if __name__ == '__main__':
    unittest.main()
