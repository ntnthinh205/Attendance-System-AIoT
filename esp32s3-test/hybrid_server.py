"""Compatibility entry point. Prefer ./run-local.sh api or python -m host.api."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host.api.app import create_app
from host.api.cli import main
from host.api.schemas import AttendanceEvent, EventAck
from host.api.storage import psycopg  # Preserve existing diagnostic/mock import paths.

if __name__ == '__main__':
    main()
