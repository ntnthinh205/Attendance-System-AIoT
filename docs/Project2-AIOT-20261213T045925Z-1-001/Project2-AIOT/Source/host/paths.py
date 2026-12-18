"""Stable data locations shared by service entry points and firmware tooling."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEVICE_DIR = PROJECT_ROOT / 'esp32s3-firmware'
FACES_PATH = DEVICE_DIR / 'faces.json'
EDGE_CONFIG_PATH = DEVICE_DIR / 'edge_config.json'
PRIVATE_MEDIA_ROOT = PROJECT_ROOT / 'var' / 'private-media'
GALLERY_SNAPSHOT_PATH = DEVICE_DIR / 'gallery_snapshot.bin'
