"""Model identity and matching policy shared by firmware generation and the server."""

import hashlib
import json
import math
from pathlib import Path
import re
import struct

LEGACY_MODEL = 'MBF_S8_V1'
MODEL_PATTERN = r'^(?:MBF_S8_V1|custom_[a-f0-9]{24})$'
MODEL_CONFIG_PATH = Path(__file__).resolve().parents[2] / 'esp32s3-firmware/face_model.json'


def valid_model_id(value):
    return isinstance(value, str) and re.fullmatch(MODEL_PATTERN, value) is not None


def read_model(path, edge_config, *, for_device=False):
    config = json.loads(path.read_text()) if path is not None else {'artifact': None}
    if not isinstance(config, dict) or 'artifact' not in config:
        raise ValueError('Model configuration requires an artifact field')
    artifact = config['artifact']
    if artifact is None:
        return LEGACY_MODEL, None, edge_config.get('threshold', .5), edge_config.get('match_margin', .05), False
    checksum, evaluation = config.get('sha256'), config.get('evaluation_only')
    if (not isinstance(artifact, str) or not artifact or not isinstance(evaluation, bool) or
            not isinstance(checksum, str) or not re.fullmatch(r'[a-f0-9]{64}', checksum)):
        raise ValueError('Custom model requires an artifact path, full SHA-256 and evaluation_only flag')
    threshold, margin = config.get('threshold'), config.get('margin')
    for value, lower, upper in ((threshold, -1, 1), (margin, 0, 2)):
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not lower <= value <= upper:
            raise ValueError('Invalid custom model threshold or margin')
    if not for_device and evaluation:
        return read_model(None, edge_config)
    binary = None
    if for_device:
        binary = (path.parent / artifact).read_bytes()
        if (len(binary) < 16 or struct.unpack_from('<4sII', binary) != (b'EDL2', 0, len(binary) - 16) or
                hashlib.sha256(binary).hexdigest() != checksum):
            raise ValueError('Custom artifact must be an unencrypted EDL2 model matching its configured SHA-256')
    return 'custom_' + checksum[:24], binary, threshold, margin, evaluation
