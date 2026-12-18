"""USB attendance console: python -m host.viewer --port /dev/ttyACM0."""
import argparse
import base64
import json
import ipaddress
import re
import secrets
from pathlib import Path
from host.gallery.database import QUALITY_MESSAGES
from host.gallery.model import valid_model_id
from host.paths import EDGE_CONFIG_PATH, FACES_PATH
from collections import deque
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection, HTTPException
from http.cookies import CookieError, SimpleCookie

import serial

PAGE = Path(__file__).with_name('index.html').read_bytes()
LAN_NETWORKS = tuple(map(ipaddress.ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
DEVICE_COOKIE = re.compile(r'[0-9a-f]{48}')
DEVICE_PREVIEW_BYTES = 32 * 1024  # CAMERA_PREVIEW_BYTES on the ESP32


def device_request(address, path, token, body=None, *, viewer_port=None):
    headers = {'X-Local-Control': '1'}
    if token:
        headers['Cookie'] = f'edge_manager={token}'
    if body is not None:
        headers.update(Origin=f'http://{address}', **{'Content-Type': 'application/json'})
        headers['X-Viewer-Port'] = str(viewer_port)
    preview = path == '/preview'
    if preview:
        headers['X-Enrollment-Preview'] = '1'
    connection = HTTPConnection(address, timeout=3 if preview else 45)
    try:
        bootstrap = path == '/admin' and body is None
        method = 'HEAD' if bootstrap else 'POST' if body is not None else 'GET'
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        if bootstrap:
            cookie = (response.getheader('Set-Cookie') or '').split(';', 1)[0]
            token = cookie.removeprefix('edge_manager=')
            return token if (response.status == 200 and cookie.startswith('edge_manager=') and
                             DEVICE_COOKIE.fullmatch(token)) else None
        if preview:
            if response.status != 200:
                return response.status, None
            frame = response.read(DEVICE_PREVIEW_BYTES + 1)
            if (response.getheader('Content-Type') != 'image/jpeg' or len(frame) > DEVICE_PREVIEW_BYTES
                    or not frame.startswith(b'\xff\xd8') or not frame.endswith(b'\xff\xd9')):
                raise HTTPException('Unexpected device preview')
            return response.status, frame
        data = response.read(65537)
        if len(data) > 65536 or not (response.getheader('Content-Type') or '').startswith('application/json'):
            raise HTTPException('Unexpected device response')
        return response.status, json.loads(data)
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='/dev/ttyACM0')
    parser.add_argument('--http-port', type=int, default=8765)
    parser.add_argument('--host', default='127.0.0.1', help='Listen address; use computer Wi-Fi IP for LAN viewing')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--test-manager', action='store_true', help='Thử giao diện Quản lý từ trình xem điểm danh')
    parser.add_argument('--demo-name', default='Bạn', help='Tên hiển thị khi điểm danh trình diễn')
    parser.add_argument('--database', default=str(FACES_PATH), help='Deprecated compatibility argument; viewer never reads face data')
    args = parser.parse_args()
    try:
        loopback = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = False
    if args.test_manager and not loopback:
        parser.error('Chế độ thử Quản lý chỉ chạy trên địa chỉ loopback.')
    demo_page = None
    demo_script = None
    control_page = None
    password_api_origin = ''
    manager_page = Path(__file__).resolve().parents[2] / 'esp32s3-firmware/main/local_manager.html'
    if args.test_manager:
        demo_page = (manager_page.read_text(encoding='utf-8')
                .replace('fetch(', 'managerDemoRequest(')
                .replace('<script>', '<script src="/manager-demo.js"></script>\n<script>', 1)
                .replace('</style>', '#password-login{display:none}\n</style>', 1)
                .replace('Đã tạm dừng điểm danh.', '')
                .encode('utf-8'))
        demo_script = Path(__file__).with_name('manager-demo.js').read_bytes()
    elif args.host == '127.0.0.1':
        control_page = manager_page.read_bytes().replace(
            b'<script>', b"<script>window.managerStatusUrl='/admin/status';"
            b"window.managerPreviewUrl='/admin/preview';", 1)
        try:
            origin = json.loads(EDGE_CONFIG_PATH.read_bytes()).get('server_url')
            if isinstance(origin, str) and re.fullmatch(r'https://[A-Za-z0-9.:[\]-]+', origin):
                password_api_origin = ' ' + origin
        except (OSError, ValueError, AttributeError):
            pass
    access_key = secrets.token_urlsafe(12) if not loopback else None
    authorization = ('Basic ' + base64.b64encode(('camera:' + access_key).encode()).decode()) if access_key else None
    state = dict(frame=None, frames=0, received=0., error='', face=None, face_received=0., face_sequence=0,
                 usb_generation=0, hybrid=False, match=None, match_received=0., device=None, device_received=0.,
                 check_in='', check_in_name='', check_in_received=0.)
    lock = threading.Lock()
    manager_start = threading.Lock()
    changed = threading.Condition(lock)
    timestamps = deque(maxlen=120)
    stop = threading.Event()

    def recent_check_in(now):
        elapsed = now - state['check_in_received']
        if state['check_in'] and elapsed < 4:
            return dict(check_in=state['check_in'], check_in_name=state['check_in_name'],
                        check_in_ms=max(0, round(3000 - 1000 * elapsed)))
        return {}

    def receive():
        last_error = None
        while not stop.is_set():
            device = None
            pending = bytearray()
            try:
                device = serial.Serial(args.port, 115200, timeout=0.1, exclusive=True)
                print(f'USB opened: {args.port}; waiting for frames', flush=True)
                while not stop.is_set():
                    pending.extend(device.read(max(1, min(device.in_waiting, 65536))))
                    end = pending.rfind(b'\n')
                    if end < 0:
                        if len(pending) > 2_000_000:
                            pending.clear()
                        continue
                    records = pending[:end].split(b'\n')
                    del pending[:end + 1]
                    camera_records = []
                    for line in records:
                        if line.startswith(b'@CAMERA:'):
                            camera_records.append(line)
                            continue
                        if line.startswith(b'@DEVICE:'):
                            try:
                                status = json.loads(line[8:])
                                if not isinstance(status, dict) or not isinstance(status.get('device_id'), str):
                                    continue
                            except (ValueError, TypeError):
                                continue
                            with lock:
                                state.update(device=status, device_received=time.monotonic())
                            continue
                        if line.startswith(b'@MATCH:'):
                            try:
                                result = json.loads(line[7:])
                                if not isinstance(result, dict) or result.get('source') not in ('edge', 'server'):
                                    continue
                                if result.get('status') not in ('matched', 'unknown', 'empty', 'unavailable'):
                                    continue
                            except (ValueError, TypeError):
                                continue
                            with lock:
                                now = time.monotonic()
                                event_id = result.get('event_id')
                                if (result['source'] == 'edge' and result['status'] == 'matched'
                                        and result.get('event_status') == 'saved' and isinstance(event_id, str)
                                        and event_id and event_id != state['check_in']):
                                    name = result.get('name')
                                    state.update(check_in=event_id, check_in_name=name if isinstance(name, str) else '',
                                                 check_in_received=now)
                                previous = state['match']
                                # A save outcome can arrive and be replaced between HTTP polls.
                                if (result.get('source') == 'edge' and result['status'] in ('matched', 'unknown')
                                        and result.get('event_status') == 'none' and previous
                                        and previous.get('source') == 'edge'
                                        and previous['status'] == result['status']
                                        and previous.get('id') == result.get('id')
                                        and previous.get('event_status') in ('saved', 'queue_full', 'storage_error', 'clock_unready')
                                        and now - state['match_received'] <= 3):
                                    result['event_status'] = previous['event_status']
                                    result['event_id'] = previous.get('event_id', '')
                                state.update(hybrid=True, match=result, match_received=now)
                            continue
                        if line.startswith(b'@FACE:'):
                            try:
                                face = json.loads(line[6:])
                                if not isinstance(face, dict) or not valid_model_id(face.get('model')):
                                    continue
                                if face.get('dimensions') not in (0, 512):
                                    continue
                                # Old firmware may still transmit vectors; never retain or expose them.
                                face.pop('embedding', None)
                            except (ValueError, TypeError):
                                continue
                            with lock:
                                state.update(face=face, face_received=time.monotonic(), face_sequence=state['face_sequence']+1)
                                changed.notify_all()
                            continue
                        if (b'face_ai:' in line or b'camera_stream:' in line or b'Guru Meditation' in line
                                or b'hybrid:' in line or b'esp-tls' in line or b'transport_base:' in line
                                or b'transport:' in line or b'mbedtls:' in line or b'HTTP_CLIENT:' in line
                                or b'psa_crypto_driver' in line or b'esp-aes:' in line):
                            print(line.decode(errors='replace'), flush=True)
                    # Drain telemetry in order, then publish only the newest usable JPEG in this batch.
                    for line in reversed(camera_records):
                        try:
                            data = base64.b64decode(line[8:].strip(), validate=True)
                        except ValueError:
                            continue
                        if not (data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9')):
                            continue
                        with lock:
                            state.update(frame=data, frames=state['frames']+1,
                                         received=time.monotonic(), error='')
                            count = state['frames']
                            timestamps.append(state['received'])
                            changed.notify_all()
                        if count == 1:
                            print(f'First JPEG received: {len(data)} bytes', flush=True)
                        break
            except (serial.SerialException, OSError) as exc:
                message = f'USB disconnected: {exc}. Đang tự kết nối lại; kiểm tra cáp USB/nguồn bo.'
                with changed:
                    state.update(error=message, frame=None, face=None, received=0., face_received=0.,
                                 usb_generation=state['usb_generation']+1, match=None, match_received=0.)
                    state.update(device=None, device_received=0.)
                    timestamps.clear()
                    changed.notify_all()
                if message != last_error:
                    print(message, flush=True)
                    last_error = message
            finally:
                if device is not None:
                    try:
                        device.close()
                    except OSError:
                        pass
            stop.wait(1)

    class Handler(BaseHTTPRequestHandler):
        def authority(self):
            port = self.server.server_port
            return args.host if port == 80 else f'{args.host}:{port}'

        def json_response(self, code, payload, token=None):
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if token:
                self.send_header('Set-Cookie', f'usb_edge_manager={token}; HttpOnly; SameSite=Strict; Path=/admin')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def preview_response(self, frame):
            self.send_response(200)
            self.send_header('Content-Type', 'image/jpeg')
            self.send_header('Content-Length', str(len(frame)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            try:
                self.wfile.write(frame)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            if self.path == '/admin':
                return self.relay_control('/admin')
            self.json_response(403, dict(error='Mở /admin để quản lý nhân viên.'))

        def relay_control(self, path):
            authority = self.authority()
            origins = self.headers.get_all('Origin', [])
            if (control_page is None or self.headers.get_all('Host') != [authority] or
                    self.headers.get_all('X-Local-Control') != ['1'] or
                    (origins != [f'http://{authority}'] and (origins or path == '/admin'))):
                return self.json_response(403, {'error': 'Chỉ dùng điều khiển từ trang USB nội bộ.'})

            with lock:
                now = time.monotonic()
                telemetry = (state['device'] or {}) if now - state['device_received'] <= 3 else {}
                reported_address = telemetry.get('local_ip') if telemetry.get('wifi') else None
            attendance = {'mode': 'attendance', 'device_id': telemetry.get('device_id'),
                          'device_name': telemetry.get('device_name')}
            try:
                address = ipaddress.IPv4Address(reported_address)
            except ipaddress.AddressValueError:
                address = None
            if address is None or not any(address in network for network in LAN_NETWORKS):
                if path == '/status':
                    return self.json_response(200, {**attendance, 'control_available': False})
                return self.json_response(503, {'error': 'Đang chờ thiết bị kết nối Wi-Fi.'})
            address = str(address)

            cookies = SimpleCookie()
            try:
                cookies.load(self.headers.get('Cookie', ''))
            except CookieError:
                return self.json_response(403, {'error': 'Phiên điều khiển không hợp lệ.'})
            cookie = cookies.get('usb_edge_manager')
            token = cookie.value if cookie and DEVICE_COOKIE.fullmatch(cookie.value) else None
            if path == '/preview':
                if not token or telemetry.get('mode') not in ('manager', 'enrolling'):
                    return self.json_response(403, {'error': 'Cần phiên quản trị để xem camera.'})
                try:
                    status, frame = device_request(address, path, token)
                except (OSError, HTTPException):
                    status, frame = 502, None
                if status == 200:
                    return self.preview_response(frame)
                return self.json_response(status, {'error': 'Chưa nhận được hình camera.'})

            body = None
            action = None
            if path == '/admin':
                lengths = self.headers.get_all('Content-Length', [])
                if (self.headers.get('Transfer-Encoding') or len(lengths) != 1 or
                        not re.fullmatch(r'[0-9]{1,4}', lengths[0]) or not 0 < int(lengths[0]) <= 4096 or
                        self.headers.get_content_type() != 'application/json'):
                    return self.json_response(400, {'error': 'Yêu cầu điều khiển không hợp lệ.'})
                self.connection.settimeout(5)
                try:
                    body = self.rfile.read(int(lengths[0]))
                    command = json.loads(body)
                    if len(body) != int(lengths[0]) or not isinstance(command, dict):
                        raise ValueError('Invalid request')
                    action = command.get('action')
                except (OSError, ValueError, RecursionError):
                    return self.json_response(400, {'error': 'Yêu cầu điều khiển không đầy đủ.'})
                if not token and action != 'start':
                    return self.json_response(403, {'error': 'Hãy mở chế độ Quản lý trước.'})

            replacement = None
            try:
                if action == 'start':
                    # Only an explicit start can claim the board's browser cookie.
                    with manager_start:
                        replacement = device_request(address, '/admin', token)
                        if not replacement:
                            return self.json_response(403, {'error': 'Thiết bị đang dùng một phiên Quản lý khác.'})
                        status, data = device_request(address, path, replacement, body, viewer_port=self.server.server_port)
                else:
                    if not token:
                        mode = telemetry.get('mode')
                        if mode == 'attendance':
                            return self.json_response(200, {**attendance, 'control_available': True})
                        return self.json_response(403, {**attendance, 'error': 'Thiết bị đang dùng một phiên Quản lý khác.'})
                    status, data = device_request(address, path, token, body, viewer_port=self.server.server_port)
                    if path == '/status' and status == 403 and telemetry.get('mode') == 'attendance':
                        return self.json_response(200, {**attendance, 'control_available': True})
                    if path == '/status' and status == 403:
                        data = {**attendance, **data}
            except (OSError, HTTPException, ValueError):
                if path == '/status' and telemetry.get('mode') == 'attendance':
                    return self.json_response(200, {**attendance, 'control_available': False})
                # Keep the board-issued cookie if the command reply was lost after delivery.
                return self.json_response(502, {'error': 'Chưa nhận được phản hồi từ thiết bị.'}, replacement)
            return self.json_response(status, data, replacement)

        def do_GET(self):
            if authorization and not secrets.compare_digest(self.headers.get('Authorization', ''), authorization):
                self.send_response(401)
                self.send_header('WWW-Authenticate', 'Basic realm="ESP32 Camera"')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            self.connection.settimeout(5)
            path = self.path.split('?')[0]
            if path == '/admin/status':
                return self.relay_control('/status')
            if path == '/admin/preview':
                return self.relay_control('/preview')
            if path == '/stream':
                self.send_response(200)
                self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                last = 0
                try:
                    while not stop.is_set():
                        with changed:
                            changed.wait_for(lambda: state['frames'] != last or stop.is_set(), timeout=2)
                            if stop.is_set():
                                break
                            frame, count = state['frame'], state['frames']
                        if frame is None or count == last:
                            continue
                        last = count
                        self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ' +
                                         str(len(frame)).encode() + b'\r\n\r\n' + frame + b'\r\n')
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, TimeoutError):
                    pass
                return
            with lock:
                frame = state['frame']
                recent = [t for t in timestamps if time.monotonic() - t < 5]
                fps = round((len(recent)-1)/(recent[-1]-recent[0]), 1) if len(recent)>1 else 0
                face = state['face']
                face_sequence = state['face_sequence']
                face_summary = {k: v for k, v in face.items() if k != 'embedding'} if face else None
                status = dict(face=face_summary, face_age=round(time.monotonic()-state['face_received'],1) if face else None, frames=state['frames'], fps=fps, error=state['error'],
                              age=round(time.monotonic()-state['received'], 1) if frame else None)
                hybrid = state['hybrid']
                match = state['match']
                match_age = time.monotonic()-state['match_received']
                device = state['device'] if time.monotonic()-state['device_received'] <= 3 else None
                status.update(recent_check_in(time.monotonic()))
            fresh = not status['error'] and status['age'] is not None and status['age'] <= 2 and status['face_age'] is not None and status['face_age'] <= 2
            status.update(recognition=dict(status='unavailable', reason='Cần firmware nhận diện tại Edge.'),
                          people=[], enrollment_enabled=False)
            if hybrid and match and match.get('source') == 'edge':
                status['recognition'] = match if fresh and match_age <= 3 else dict(status='unavailable', reason='Đang chờ kết quả từ ESP32.')
            quality = face.get('quality') if face else None
            if fresh and isinstance(quality, dict) and quality.get('accepted') is not True:
                status['recognition'] = dict(status='unavailable', source='edge' if hybrid else 'computer', reason=QUALITY_MESSAGES.get(quality.get('status'), 'Khuôn mặt chưa đạt chất lượng.'))
            status['hybrid'] = hybrid
            status['device'] = device
            status['local_admin'] = control_page is not None
            if args.test_manager:
                status['manager_demo'] = True
                status['demo_name'] = args.demo_name.strip() or 'Bạn'
            if path == '/':
                code, mime, body = 200, 'text/html; charset=utf-8', PAGE
            elif path == '/admin' and control_page is not None:
                if self.headers.get_all('Host') != [self.authority()]:
                    return self.json_response(403, {'error': 'Hãy mở trang bằng địa chỉ USB nội bộ.'})
                code, mime, body = 200, 'text/html; charset=utf-8', control_page
            elif path == '/manager-preview' and demo_page is not None:
                code, mime, body = 200, 'text/html; charset=utf-8', demo_page
            elif path == '/manager-demo.js' and demo_script is not None:
                code, mime, body = 200, 'text/javascript; charset=utf-8', demo_script
            elif path == '/manager-demo-camera' and args.test_manager:
                return self.json_response(200, dict(sequence=face_sequence, present=bool(fresh and face and face.get('faces') == 1)))
            elif path == '/manager-demo-frame' and args.test_manager:
                if frame and status['age'] <= 1:
                    return self.preview_response(frame)
                return self.json_response(503, {'error': 'Đang chờ hình camera.'})
            elif path == '/face':
                code, mime, body = 410, 'application/json', b'{"error":"Face vectors stay on the Edge; use local Manager Mode"}'
            elif path == '/status':
                code, mime, body = 200, 'application/json', json.dumps(status).encode()
            else:
                code, mime, body = 404, 'text/plain', b'Not found'
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            if path == '/admin' and control_page is not None:
                self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                 f"connect-src 'self'{password_api_origin}; style-src 'self' 'unsafe-inline'; "
                                 "img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            if path == '/manager-preview' and demo_page is not None:
                self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                 "style-src 'self' 'unsafe-inline'; img-src 'self' blob:; "
                                 "form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass

    try:
        server = ThreadingHTTPServer((args.host, args.http_port), Handler)
        reader = threading.Thread(target=receive, daemon=True)
        reader.start()
        browser_host = '127.0.0.1' if args.host == '0.0.0.0' else args.host
        url = f'http://{browser_host}:{args.http_port}'
        if args.test_manager:
            print(f'Camera viewer: {url}', flush=True)
        else:
            print(f'Camera viewer: {url}', flush=True)
            print('Read-only diagnostics; face data is canonical in PostgreSQL and matching runs on Edge', flush=True)
        if access_key:
            print(f'LAN login: camera / {access_key}', flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    finally:
        stop.set()
        with changed:
            changed.notify_all()
        if 'reader' in locals():
            reader.join(timeout=2)


if __name__ == '__main__':
    main()
