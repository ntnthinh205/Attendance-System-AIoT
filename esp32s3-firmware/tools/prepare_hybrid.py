"""Generate the initial gallery and private firmware settings at CMake configure time."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import struct
import ssl
from urllib.parse import urlsplit
from host.gallery.snapshot import validate_canonical_snapshot
from host.gallery.model import LEGACY_MODEL, read_model

p = argparse.ArgumentParser()
p.add_argument('--config', required=True)
p.add_argument('--output', required=True)
p.add_argument('--quality', required=True)
p.add_argument('--model-config', type=Path)
p.add_argument('--initial-enrollment', action='store_true')
p.add_argument('--snapshot', required=True, type=Path,
               help='Canonical PostgreSQL snapshot exported by manage export_gallery')
a = p.parse_args()
config = {}
if not a.initial_enrollment and Path(a.config).exists():
    config = json.loads(Path(a.config).read_text())
output = Path(a.output)
output.mkdir(parents=True, exist_ok=True)
model, artifact, threshold, margin, evaluation = read_model(a.model_config, config, for_device=True)
if not a.initial_enrollment:
    binary = b''
    if not evaluation:
        if not a.snapshot.exists():
            raise ValueError('Export the canonical gallery first: ./run-local.sh manage export_gallery')
        binary = a.snapshot.read_bytes()
        policy = validate_canonical_snapshot(binary, model=model, require_manager=model != LEGACY_MODEL)
        if struct.pack('<ff', *policy) != struct.pack('<ff', threshold, margin):
            raise ValueError('Snapshot policy differs from configuration; export the canonical gallery again')
    (output/'edge_gallery.bin').write_bytes(binary)
if artifact is not None:
    (output/'configured_face.espdl').write_bytes(artifact)
lines = ['#pragma once',
         f'#define EDGE_CUSTOM_MODEL {int(model != LEGACY_MODEL)}',
         f'static constexpr const char *EDGE_FACE_MODEL = "{model}";',
         f'static constexpr float EDGE_MODEL_THRESHOLD = {float(threshold).hex()}f;',
         f'static constexpr float EDGE_MODEL_MARGIN = {float(margin).hex()}f;',
         f'static constexpr bool EDGE_MODEL_EVALUATION = {str(evaluation).lower()};']
if not a.initial_enrollment:
    device_name = config.get('device_name', 'ESP32-S3')
    if (not isinstance(device_name, str) or not device_name.strip()
            or not device_name.isprintable() or len(device_name.encode()) > 96):
        raise ValueError('device_name must contain 1–96 bytes of printable UTF-8 text')
    lines.append(f'static constexpr const char *EDGE_DEVICE_NAME = {json.dumps(device_name.strip(), ensure_ascii=False)};')
    keys = {'wifi_ssid':'', 'wifi_password':'', 'server_url':'', 'api_token':''}
    for key, default in keys.items():
        value = config.get(key, default)
        if not isinstance(value, str) or '\0' in value or '\n' in value or '\r' in value:
            raise ValueError(f'Invalid {key}')
        lines.append(f'static constexpr const char *EDGE_{key.upper()} = {json.dumps(value)};')
    server = urlsplit(config.get('server_url', ''))
    if server.scheme not in ('https', 'http') or not server.hostname or server.username or server.password or server.query or server.fragment or server.path not in ('', '/'):
        raise ValueError('server_url must be an HTTPS origin without credentials, path, query or fragment')
    if config['server_url'].endswith('/'):
        raise ValueError('server_url must not end with a slash')
    if server.scheme == 'http' and config.get('allow_http_development') is not True:
        raise ValueError('HTTPS is required; HTTP requires explicit allow_http_development=true and is not acceptance evidence')
    certificate = ''
    ca_path = config.get('server_ca_path', '')
    if not isinstance(ca_path, str) or any(c in ca_path for c in ('\0', '\n', '\r')):
        raise ValueError('Invalid server_ca_path')
    if ca_path:
        path = Path(ca_path)
        if not path.is_absolute():
            path = Path(a.config).resolve().parent / path
        certificate = path.read_text(encoding='ascii')
        if len(certificate) > 16384 or 'PRIVATE KEY' in certificate:
            raise ValueError('server_ca_path must contain only bounded public CA certificates')
        ssl.create_default_context(cadata=certificate)
    lines.append(f'static constexpr const char *EDGE_SERVER_CA_PEM = {json.dumps(certificate)};')
    if len(config.get('wifi_ssid', '').encode()) > 32 or len(config.get('wifi_password', '').encode()) > 63:
        raise ValueError('Wi-Fi SSID/password too long')
(output/'edge_settings.h').write_text('\n'.join(lines)+'\n')

import math
quality = json.loads(Path(a.quality).read_text())
ranges = {
    'min_width_ratio': (.05, .8), 'min_height_ratio': (.05, .9),
    'border_ratio': (0, .1), 'min_detection_score': (0, 1),
    'min_eye_distance_ratio': (.01, .3), 'max_roll_degrees': (1, 45),
    'max_yaw_ratio': (.01, .5), 'min_nose_height_ratio': (0, .6),
    'max_nose_height_ratio': (.4, 1),
    'min_laplacian_variance': (1, 10000), 'min_mean_luma': (1, 128),
    'max_mean_luma': (128, 254), 'max_clipped_ratio': (.01, .95),
}
for key, (lower, upper) in ranges.items():
    value = quality.get(key)
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not lower <= value <= upper:
        raise ValueError(f'Invalid quality threshold: {key}')
if quality['min_nose_height_ratio'] >= quality['max_nose_height_ratio']:
    raise ValueError('Nose height thresholds out of order')
if quality['min_width_ratio'] >= 1-2*quality['border_ratio'] or quality['min_height_ratio'] >= 1-2*quality['border_ratio']:
    raise ValueError('Face size thresholds conflict with border margin')
lines = ['#pragma once', '#include "face_quality.h"', 'static constexpr face_quality::Config FACE_QUALITY_CONFIG = {']
lines += [f'    .{key} = {float(quality[key])}f,' for key in ranges]
lines += ['};']
(output/'face_quality_settings.h').write_text('\n'.join(lines)+'\n')
