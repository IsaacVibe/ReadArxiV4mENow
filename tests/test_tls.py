import os
import ssl
import unittest
from urllib.error import URLError
from unittest.mock import Mock, patch

from arxiv_tls import CertificateError, create_ssl_context, resolve_ca_bundle_path
from fetch_arxiv import fetch_latest_arxiv
from fetch_arxiv_list import fetch_bytes, fetch_bytes_api
from fetch_arxiv_ids import fetch_bytes as fetch_id


class TLSTests(unittest.TestCase):
    def test_untrusted_chain_fails_on_first_attempt(self):
        for fetch in (fetch_bytes, fetch_bytes_api, fetch_id, fetch_latest_arxiv):
            with self.subTest(fetch=fetch):
                client = Mock()
                client.open.side_effect = URLError(ssl.SSLCertVerificationError('untrusted'))
                with self.assertRaises(CertificateError), patch('time.sleep') as sleep:
                    if fetch is fetch_latest_arxiv:
                        fetch(client)
                    else:
                        fetch(client, 'https://arxiv.org/')
                client.open.assert_called_once()
                sleep.assert_not_called()

    def test_explicit_ca_is_authoritative(self):
        with patch.dict(os.environ, {'SSL_CERT_FILE': 'system.pem', 'RAVEN_SSL_CA_BUNDLE': 'office.pem'}):
            self.assertEqual(resolve_ca_bundle_path('manual.pem'), 'manual.pem')
            self.assertEqual(resolve_ca_bundle_path(None), 'office.pem')
            with self.assertRaises(CertificateError):
                create_ssl_context('/missing/explicit-root.pem', False)

    def test_transient_timeout_still_retries(self):
        from io import BytesIO
        client = Mock()
        client.open.side_effect = [URLError(TimeoutError()), BytesIO(b'OK')]
        with patch('time.sleep'):
            self.assertEqual(fetch_bytes(client, 'https://arxiv.org/', max_retries=2), b'OK')
        self.assertEqual(client.open.call_count, 2)
