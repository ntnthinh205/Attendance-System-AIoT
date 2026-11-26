"""Compatibility imports; implementation lives in host.gallery.snapshot."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host.gallery.snapshot import HEADER, RECORD, MAX_SAMPLES, gallery
