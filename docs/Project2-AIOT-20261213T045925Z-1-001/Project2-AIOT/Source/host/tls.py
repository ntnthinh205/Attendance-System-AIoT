"""Direct HTTPS configuration shared by the API and attendance website."""
import os
from pathlib import Path
import ssl


def server_tls(allow_http=False):
    certificate, key = os.environ.get('TLS_CERT_FILE'), os.environ.get('TLS_KEY_FILE')
    if bool(certificate) != bool(key):
        raise ValueError('Set both TLS_CERT_FILE and TLS_KEY_FILE')
    if not certificate:
        if allow_http:
            return {}
        raise ValueError('HTTPS requires TLS_CERT_FILE and TLS_KEY_FILE; see docs/HTTPS.md')
    certificate, key = str(Path(certificate).resolve()), str(Path(key).resolve())
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    return {'ssl_certfile': certificate, 'ssl_keyfile': key, 'ssl_version': ssl.PROTOCOL_TLS_SERVER}
