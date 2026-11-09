from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import ssl
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from host.dev_tls import generate
from host.tls import server_tls


class TLSTests(unittest.TestCase):
    def test_missing_or_partial_certificate_fails_closed_and_http_is_explicit(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):
                server_tls()
            self.assertEqual(server_tls(allow_http=True),{})
        with patch.dict(os.environ,{'TLS_CERT_FILE':'missing.pem','TLS_KEY_FILE':''},clear=True):
            with self.assertRaises(ValueError):
                server_tls(allow_http=True)

    def test_certificate_chain_and_hostname_are_checked_and_keys_not_overwritten(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'verified')
            def log_message(self,*args):
                pass
        with tempfile.TemporaryDirectory() as temporary:
            destination=Path(temporary)/'tls'
            with self.assertRaises(ValueError):
                generate(destination,['invalid-host\nsubjectAltName=DNS:attacker'])
            generate(destination,['127.0.0.1'])
            original=(destination/'ca.key').read_bytes()
            with self.assertRaises(ValueError):
                generate(destination,['different.invalid'])
            self.assertEqual((destination/'ca.key').read_bytes(),original)
            self.assertEqual((destination/'server.key').stat().st_mode & 0o777,0o600)
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(destination/'server.crt',destination/'server.key')
            server=HTTPServer(('127.0.0.1',0),Handler)
            server.socket=context.wrap_socket(server.socket,server_side=True)
            thread=Thread(target=server.serve_forever,daemon=True); thread.start()
            try:
                trusted=ssl.create_default_context(cafile=str(destination/'ca.crt'))
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=trusted))
                url=f'https://127.0.0.1:{server.server_port}/'
                with opener.open(url,timeout=3) as response:
                    self.assertEqual(response.read(),b'verified')
                untrusted=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
                with self.assertRaises(urllib.error.URLError) as failure:
                    untrusted.open(url,timeout=3)
                self.assertIsInstance(failure.exception.reason,ssl.SSLCertVerificationError)
                import socket
                with socket.create_connection(server.server_address,timeout=3) as raw:
                    with self.assertRaises(ssl.SSLCertVerificationError):
                        trusted.wrap_socket(raw,server_hostname='wrong-host.invalid')
            finally:
                server.shutdown(); server.server_close(); thread.join(timeout=3)
