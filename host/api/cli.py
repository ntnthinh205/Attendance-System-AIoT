"""Start the device API using the existing private configuration files."""
import argparse
import json
import os
from pathlib import Path

import uvicorn

from host.paths import EDGE_CONFIG_PATH, FACES_PATH
from .app import create_app


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host',default='0.0.0.0')
    p.add_argument('--port',type=int,default=8766)
    p.add_argument('--database',default=str(FACES_PATH))
    p.add_argument('--config',default=str(EDGE_CONFIG_PATH))
    args=p.parse_args()
    config=json.loads(Path(args.config).read_text())
    app=create_app(args.database,os.environ.get('DATABASE_URL'),config['api_token'],config.get('threshold',.5),config.get('match_margin',.05))
    uvicorn.run(app,host=args.host,port=args.port)
