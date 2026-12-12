"""Capture one on-device face embedding over USB and save it to a private file."""

import argparse
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import secrets
import struct
import tempfile
from threading import Event, Lock, Thread
import time
import webbrowser

import serial

from host.gallery.database import QUALITY_MESSAGES
from host.gallery.model import valid_model_id
from host.paths import PROJECT_ROOT

VECTOR = struct.Struct('<512f')
CAMERA_LINE_LIMIT = 48 * 1024


def capture(port, nonce, on_camera=None, on_hint=None):
    request = b'\nENROLL1 ' + nonce + b'\n'
    if port.write(request) != len(request):
        raise OSError('Could not send the full USB capture request')
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        line = port.read_until(size=CAMERA_LINE_LIMIT)
        if line.startswith(b'@CAMERA:'):
            if on_camera is not None:
                on_camera(line)
            continue
        fields = line.split()
        if fields[:2] != [b'@ENROLL1', nonce]:
            continue
        if len(fields) == 4 and fields[2] == b'STATUS':
            status = fields[3].decode('ascii', errors='replace')
            if status in ('capture_timeout', 'capture_error'):
                raise ValueError('The board did not capture a usable embedding. Adjust your position and try again.')
            hint = QUALITY_MESSAGES.get(status)
            if hint:
                print(hint, flush=True)
                if on_hint is not None:
                    on_hint(hint)
            continue
        if len(fields) != 5 or fields[2] != b'DATA':
            raise ValueError('Invalid USB capture header')
        model = fields[3].decode('ascii', errors='replace')
        if not valid_model_id(model):
            raise ValueError('The board reported an invalid model version')
        payload = bytearray()
        while len(payload) < VECTOR.size and time.monotonic() < deadline:
            payload.extend(port.read(VECTOR.size - len(payload)))
        if len(payload) != VECTOR.size or hashlib.sha256(payload).hexdigest().encode('ascii') != fields[4]:
            raise ValueError('The USB embedding payload was incomplete or corrupt')
        values = VECTOR.unpack(payload)
        norm_squared = sum(value * value for value in values)
        if not math.isfinite(norm_squared) or not .9 <= norm_squared <= 1.1:
            raise ValueError('The board did not return a normalized embedding')
        return dict(model=model, faces=1, dimensions=len(values), embedding=values)
    raise TimeoutError('No capture received. Check the USB port and confirm the initial enrollment firmware is running.')


def save_embedding(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def preview(port, output, *, open_browser=True):
    page = Path(__file__).with_name('capture_preview.html').read_bytes()
    lock = Lock()
    saved_seen = Event()
    state = {'camera': None, 'phase': 'waiting', 'message': 'Waiting for the ESP32-S3 camera…'}
    last_frame = 0
    route = '/' + secrets.token_urlsafe(24)

    def on_camera(line):
        nonlocal last_frame
        if not line.startswith(b'@CAMERA:') or not line.endswith(b'\n'):
            return
        encoded = line[8:].strip()
        try:
            jpeg = base64.b64decode(encoded, validate=True)
        except ValueError:
            return
        if not jpeg.startswith(b'\xff\xd8') or not jpeg.endswith(b'\xff\xd9'):
            return
        with lock:
            state['camera'] = encoded.decode('ascii')
            last_frame = time.monotonic()
            if state['phase'] == 'waiting':
                state.update(phase='ready', message='Center your face in the guide.')

    def on_hint(hint):
        with lock:
            state['message'] = hint

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, status, content_type='text/plain', data=b''):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get('Host') != host:
                self.respond(403)
            elif self.path == route + '/':
                self.respond(200, 'text/html; charset=utf-8', page)
            elif self.path == route + '/state':
                with lock:
                    snapshot = state.copy()
                    if time.monotonic() - last_frame > 3:
                        snapshot['camera'] = None
                        if snapshot['phase'] == 'ready':
                            snapshot.update(phase='waiting', message='Waiting for fresh camera frames. Check the USB connection.')
                self.respond(200, 'application/json', json.dumps(snapshot).encode())
                if snapshot['phase'] == 'saved':
                    saved_seen.set()
            else:
                self.respond(404)

        def do_POST(self):
            if self.headers.get('Host') != host or self.headers.get('Origin') != origin:
                self.respond(403)
            elif self.path != route + '/capture':
                self.respond(404)
            else:
                with lock:
                    ready = state['phase'] == 'ready' and time.monotonic() - last_frame <= 3
                    if ready:
                        state.update(phase='capturing', message='Hold still and look at the camera.')
                self.respond(202 if ready else 409)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        host = f'127.0.0.1:{server.server_port}'
        origin = 'http://' + host
        url = origin + route + '/'
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print(f'Open the enrollment preview: {url}', flush=True)
            if open_browser:
                webbrowser.open(url)
            while True:
                with lock:
                    phase = state['phase']
                if phase == 'capturing':
                    try:
                        record = capture(port, secrets.token_hex(8).encode('ascii'), on_camera, on_hint)
                        save_embedding(output, record)
                    except (TimeoutError, ValueError) as exc:
                        with lock:
                            state.update(phase='ready', message=str(exc))
                        continue
                    with lock:
                        state.update(phase='saved', camera=None, message='Embedding saved. You can close this page.')
                    print_saved(output, record)
                    saved_seen.wait(timeout=30)
                    return
                else:
                    on_camera(port.read_until(size=CAMERA_LINE_LIMIT))
        finally:
            server.shutdown()
            thread.join()


def print_saved(output, record):
    print(f"Saved a {record['dimensions']}-value embedding for {record['model']} to {output}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='/dev/ttyACM0')
    parser.add_argument('--output', type=Path, default=PROJECT_ROOT / 'var/initial-manager.embedding.json')
    parser.add_argument('--preview', action='store_true', help='Show the USB camera and a Capture button in a local browser')
    parser.add_argument('--no-browser', action='store_true', help='Print the preview URL without opening a browser')
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error('The output path already exists. Choose a new file with --output.')
    try:
        with serial.Serial(args.port, 115200, timeout=.25, write_timeout=2, exclusive=True) as port:
            if args.preview:
                preview(port, args.output, open_browser=not args.no_browser)
                return
            print('Face the ESP32-S3 camera with one person in view.', flush=True)
            record = capture(port, secrets.token_hex(8).encode('ascii'))
        save_embedding(args.output, record)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')
    except KeyboardInterrupt:
        return
    print_saved(args.output, record)


if __name__ == '__main__':
    main()
