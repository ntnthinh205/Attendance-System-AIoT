"""Bounded JPEG validation and private, durable image storage; no public media URLs."""
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import tempfile


def detection_digest(detection_id):
    return hashlib.sha256(detection_id.encode('ascii')).hexdigest()


def detection_lock(detection_id):
    return int.from_bytes(bytes.fromhex(detection_digest(detection_id))[:8], 'big', signed=True)


def validate_jpeg(data):
    from PIL import Image

    if not 0 < len(data) <= 32768 or not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
        raise ValueError('Expected a complete JPEG of at most 32 KiB')
    try:
        with Image.open(BytesIO(data), formats=['JPEG']) as image:
            if image.size != (320, 240):
                raise ValueError('Expected the configured 320×240 camera frame')
            image.verify()
        with Image.open(BytesIO(data), formats=['JPEG']) as image:
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError('JPEG cannot be decoded') from exc
    return hashlib.sha256(data).hexdigest()


def image_path(root, key):
    if not re.fullmatch(r'images/[a-f0-9]{64}\.jpg', key):
        raise ValueError('Invalid private image key')
    root = Path(root).resolve()
    path = (root / key).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Image path escapes private storage')
    return path


def store_image(root, key, data):
    path = image_path(root, key)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f'.upload-{path.stem}-', delete=False) as stream:
            temporary = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        descriptor = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)
