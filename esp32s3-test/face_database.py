"""Compatibility imports; implementation lives in host.gallery.database."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host.gallery.database import FaceDatabase, MODEL, QUALITY_MESSAGES, face_vector, normalized
from host.gallery.database import os  # Preserve existing mock/diagnostic import paths.
