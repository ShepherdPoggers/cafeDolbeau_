"""D5_DOCKER_TESTS=1 : Nginx réel, conteneurs et réseau jetables isolés."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get('D5_DOCKER_TESTS') == '1', 'Activer D5_DOCKER_TESTS pour Nginx isolé')
class D5ProxyTests(unittest.TestCase):
    def test_health_host_forwarding_static_files_and_maintenance(self):
        suffix = uuid.uuid4().hex[:10]
        network = f'cafe-d5-test-{suffix}'
        image = f'cafe-d5-test:{suffix}'
        app = f'cafe-d5-app-{suffix}'
        proxies = [f'cafe-d5-{role}-{suffix}' for role in ('one', 'two', 'maintenance')]

        def docker(*args, check=True):
            return subprocess.run(['docker', *map(str, args)], capture_output=True, text=True,
                                  check=check, timeout=240)

        def cleanup():
            docker('rm', '-f', app, *proxies, check=False)
            docker('network', 'rm', network, check=False)
            docker('image', 'rm', image, check=False)
        self.addCleanup(cleanup)
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            folder.chmod(0o755)
            (folder / 'test.css').write_text('body { color: black; }')
            docker('build', '-f', 'docker/proxy.d5.Dockerfile', '-t', image, ROOT)
            docker('network', 'create', network, '--internal')
            backend = '''import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status = 503 if Path('/tmp/db-unavailable').exists() else 200
        if self.headers['Host'] != 'cafe.example.com': status = 400
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(dict(host=self.headers['Host'], proto=self.headers['X-Forwarded-Proto'])).encode())
HTTPServer(('0.0.0.0', 8000), Handler).serve_forever()
'''
            client_image = 'python:3.12.13-slim-bookworm'
            docker('run', '-d', '--name', app, '--network', network, '--network-alias', 'app',
                   '--entrypoint', 'python', client_image, '-c', backend)
            for index, proxy in enumerate(proxies):
                docker('run', '-d', '--name', proxy, '--network', network,
                       '-e', 'PUBLIC_DOMAIN=cafe.example.com', '-e', 'RELEASE_SHA=' + 'a' * 40,
                       '-e', f'D5_MAINTENANCE={int(index == 2)}', '-v', f'{folder}:/app/staticfiles:ro', image)
                for attempt in range(30):
                    result = docker('exec', proxy, 'wget', '-qO-', 'http://127.0.0.1:8080/healthz', check=False)
                    if result.returncode == 0:
                        break
                    time.sleep(0.2)
                else:
                    self.fail('Le proxy isolé ne devient pas sain.')
            checks = '''import http.client, json, sys
for index, proxy in enumerate(json.loads(sys.argv[1])):
    def get(path, host='cafe.example.com'):
        c = http.client.HTTPConnection(proxy, 8080, timeout=5)
        c.request('GET', path, headers={'Host':host, 'X-Forwarded-Proto':'http'})
        r = c.getresponse(); result = (r.status, dict(r.getheaders()), r.read()); c.close(); return result
    status, headers, body = get('/healthz', '10.42.1.7:8080')
    assert status == 200 and json.loads(body)['host'] == 'cafe.example.com'
    assert headers['X-Cafe-Release'] == 'a' * 40 and 'no-store' in headers['Cache-Control']
    assert get('/static/test.css')[2] == b'body { color: black; }'
    status, headers, body = get('/connexion/')
    assert status == (503 if index == 2 else 200)
    if index != 2: assert json.loads(body)['proto'] == 'https'
'''
            docker('run', '--rm', '--network', network, '--entrypoint', 'python', client_image,
                   '-c', checks, json.dumps(proxies))
            docker('exec', app, 'touch', '/tmp/db-unavailable')
            for proxy in proxies:
                self.assertNotEqual(docker('exec', proxy, 'wget', '-qO-',
                                          'http://127.0.0.1:8080/healthz', check=False).returncode, 0)
