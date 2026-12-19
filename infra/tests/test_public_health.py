"""Les erreurs du chemin public bloquent l'ouverture et donnent un diagnostic sûr."""
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('public_preflight', ROOT / 'infra/scripts/preflight-d5.py')
preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preflight)


class PublicHealthTests(unittest.TestCase):
    def test_valid_response_identifies_the_deployment_client(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        response.__enter__.return_value.headers = {'X-Cafe-Release': 'a' * 40}
        with patch.object(preflight, 'urlopen', return_value=response) as request:
            preflight.check_public_health('cafe.example.com')
        sent = request.call_args.args[0]
        self.assertEqual(sent.full_url, 'https://cafe.example.com/healthz')
        self.assertEqual(sent.get_header('User-agent'), 'CafeDolbeau-Deployment/1.0')
        self.assertEqual(sent.get_header('Accept'), 'application/json')
        self.assertEqual(sent.get_header('Cache-control'), 'no-cache')

    def test_non_200_and_missing_release_are_still_refused(self):
        for status, headers in ((403, {'X-Cafe-Release': 'a' * 40}), (200, {})):
            response = MagicMock()
            response.__enter__.return_value.status = status
            response.__enter__.return_value.headers = headers
            with self.subTest(status=status), patch.object(preflight, 'urlopen', return_value=response):
                with self.assertRaises(RuntimeError):
                    preflight.check_public_health('cafe.example.com')

    def test_challenge_reports_ray_without_leaking_body_or_other_headers(self):
        error = HTTPError('https://cafe.example.com/healthz', 403, 'private-message',
                          {'CF-Ray': 'a6c21950b8dba25a-YUL', 'CF-Mitigated': 'challenge',
                           'Set-Cookie': 'private-cookie'}, io.BytesIO(b'private-body'))
        with patch.object(preflight, 'urlopen', side_effect=error):
            with self.assertRaises(RuntimeError) as raised:
                preflight.check_public_health('cafe.example.com')
        message = str(raised.exception)
        self.assertIn('HTTP 403', message)
        self.assertIn('Défi Cloudflare détecté', message)
        self.assertIn('a6c21950b8dba25a-YUL', message)
        self.assertIn('200 reste obligatoire', message)
        self.assertNotIn('private', message)

    def test_other_http_errors_do_not_claim_cloudflare_challenge(self):
        error = HTTPError('https://cafe.example.com/healthz', 503, 'private',
                          {'CF-Ray': 'invalid-private-value'}, io.BytesIO(b'private'))
        with patch.object(preflight, 'urlopen', side_effect=error):
            with self.assertRaises(RuntimeError) as raised:
                preflight.check_public_health('cafe.example.com')
        self.assertIn('HTTP 503', str(raised.exception))
        self.assertNotIn('Cloudflare', str(raised.exception))
        self.assertNotIn('private', str(raised.exception))

    def test_network_error_is_masked_and_stops_opening(self):
        with patch.object(preflight, 'urlopen', side_effect=URLError('private-network-details')):
            with self.assertRaises(RuntimeError) as raised:
                preflight.check_public_health('cafe.example.com')
        self.assertIn('DNS, TLS et réseau', str(raised.exception))
        self.assertNotIn('private', str(raised.exception))


if __name__ == '__main__':
    unittest.main()
