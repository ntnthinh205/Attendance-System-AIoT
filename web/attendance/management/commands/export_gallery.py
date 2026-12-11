import json
import os
from pathlib import Path
import tempfile

from django.core.management.base import BaseCommand, CommandError
import psycopg

from host.api.gallery import publish_gallery
from host.gallery.model import MODEL_CONFIG_PATH, read_model
from host.paths import EDGE_CONFIG_PATH, GALLERY_SNAPSHOT_PATH


class Command(BaseCommand):
    help = 'Export the canonical PostgreSQL gallery for firmware embedding; never reads templates from local JSON.'

    def add_arguments(self, parser):
        parser.add_argument('--output', default=str(GALLERY_SNAPSHOT_PATH))
        parser.add_argument('--config', default=str(EDGE_CONFIG_PATH))

    def handle(self, **options):
        temporary = None
        try:
            config = json.loads(Path(options['config']).read_text())
            model, _, threshold, margin, _ = read_model(MODEL_CONFIG_PATH, config)
            binary, revision = publish_gallery(os.environ['DATABASE_URL'], threshold, margin, model=model)
            output = Path(options['output'])
            output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
                temporary = stream.name
                stream.write(binary)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, output)
            temporary = None
        except (OSError, ValueError, KeyError, psycopg.Error) as exc:
            raise CommandError('Cannot export canonical gallery; check migrated database and configuration') from exc
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)
        self.stdout.write(f'Canonical gallery exported: {len(binary)} bytes; revision {revision}')
