import hashlib
from io import BytesIO
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from host.gallery.capture_initial import VECTOR, capture, save_embedding

ROOT = Path(__file__).resolve().parents[1]
NONCE = b'0123456789abcdef'
MODEL = 'custom_' + 'a' * 24


class FakeUSB:
    def __init__(self, incoming):
        self.incoming = BytesIO(incoming)
        self.request = b''

    def write(self, request):
        self.request = request
        return len(request)

    def read_until(self, *, size):
        return self.incoming.readline(size)

    def read(self, size):
        return self.incoming.read(min(size, 113))


def reply(payload, nonce=NONCE, digest=None):
    checksum = digest or hashlib.sha256(payload).hexdigest()
    return b'@ENROLL1 %s DATA %s %s\n' % (nonce, MODEL.encode(), checksum.encode()) + payload


class InitialEnrollmentTests(unittest.TestCase):
    def test_captures_one_current_sample_and_saves_privately(self):
        payload = VECTOR.pack(1., *([0.] * 511))
        old_status = b'@ENROLL1 0000000000000000 STATUS capture_error\n'
        connection = FakeUSB(b'boot log\n' + old_status + reply(payload))
        record = capture(connection, NONCE)
        self.assertEqual(connection.request, b'\nENROLL1 ' + NONCE + b'\n')
        self.assertEqual((record['model'], record['faces'], record['dimensions']), (MODEL, 1, 512))
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'manager.json'
            save_embedding(output, record)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            self.assertEqual(json.loads(output.read_bytes())['embedding'], list(VECTOR.unpack(payload)))
            with self.assertRaises(FileExistsError):
                save_embedding(output, {})
            self.assertEqual(list(output.parent.iterdir()), [output])

    def test_rejects_corruption_and_invalid_vectors(self):
        normalized = VECTOR.pack(1., *([0.] * 511))
        with self.assertRaisesRegex(ValueError, 'corrupt'):
            capture(FakeUSB(reply(normalized, digest='0' * 64)), NONCE)
        with self.assertRaisesRegex(ValueError, 'normalized'):
            capture(FakeUSB(reply(VECTOR.pack(*([0.] * 512)))), NONCE)

    def test_preview_frames_and_hints_do_not_interfere_with_capture(self):
        frame = b'@CAMERA:' + b'j' * 180 + b'\n'
        hint = b'@ENROLL1 ' + NONCE + b' STATUS no_face\n'
        payload = VECTOR.pack(1., *([0.] * 511))
        frames, hints = [], []
        record = capture(FakeUSB(frame + hint + frame + reply(payload)), NONCE, frames.append, hints.append)
        self.assertEqual(frames, [frame, frame])
        self.assertEqual(len(hints), 1)
        self.assertEqual(record['embedding'], VECTOR.unpack(payload))

    def test_build_settings_require_no_server_or_gallery(self):
        firmware = ROOT / 'esp32s3-firmware'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            invalid_network_config = root / 'malformed.json'
            invalid_network_config.write_text('{')
            output = root / 'generated'
            subprocess.run(
                [sys.executable, str(firmware / 'tools/prepare_hybrid.py'), '--initial-enrollment',
                 '--config', str(invalid_network_config), '--snapshot', str(root / 'absent.bin'),
                 '--quality', str(firmware / 'face_quality.json'), '--output', str(output)],
                check=True,
            )
            settings = (output / 'edge_settings.h').read_text()
            self.assertIn('MBF_S8_V1', settings)
            self.assertNotIn('EDGE_WIFI', settings)
            self.assertNotIn('EDGE_API_TOKEN', settings)
            self.assertFalse((output / 'edge_gallery.bin').exists())
