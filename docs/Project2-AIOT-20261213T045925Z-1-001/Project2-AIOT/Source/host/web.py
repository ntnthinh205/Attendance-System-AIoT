"""Serve the existing Django website and static assets over direct HTTPS."""
import argparse
import os
from pathlib import Path
import sys

import uvicorn

from host.tls import server_tls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--allow-http', action='store_true', help='Explicit HTTP development mode; never acceptance evidence')
    args = parser.parse_args()
    try:
        tls = server_tls(args.allow_http)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    os.environ['DJANGO_HTTPS'] = '1' if tls else '0'
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
    from django.core.asgi import get_asgi_application
    from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
    application = ASGIStaticFilesHandler(get_asgi_application())
    uvicorn.run(application, host=args.host, port=args.port, proxy_headers=False, **tls)


if __name__ == '__main__':
    main()
