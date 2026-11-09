"""Start the device API using the existing private configuration files."""
import argparse
import json
import logging
import os
from pathlib import Path

import uvicorn

from host.paths import EDGE_CONFIG_PATH, FACES_PATH
from .app import create_app
from host.tls import server_tls


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host',default='0.0.0.0')
    p.add_argument('--port',type=int,default=8766)
    p.add_argument('--database',default=str(FACES_PATH))
    p.add_argument('--config',default=str(EDGE_CONFIG_PATH))
    p.add_argument('--allow-http', action='store_true', help='Explicit HTTP development mode; never acceptance evidence')
    args=p.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s: %(message)s')
    try:
        tls = server_tls(args.allow_http)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    config=json.loads(Path(args.config).read_text())
    from host.paths import PRIVATE_MEDIA_ROOT
    app=create_app(args.database,os.environ.get('DATABASE_URL'),config['api_token'],config.get('threshold',.5),
                   config.get('match_margin',.05), device_id=os.environ.get('EDGE_DEVICE_ID') or config.get('device_id'),
                   media_root=os.environ.get('PRIVATE_MEDIA_ROOT') or PRIVATE_MEDIA_ROOT)
    uvicorn.run(app,host=args.host,port=args.port,proxy_headers=False,**tls)
