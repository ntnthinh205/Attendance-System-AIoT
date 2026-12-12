"""HTTP checks use synthetic serial data and an isolated temporary database."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
urlopen = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
FAKE = '''
import json, sys, time, serial
from base64 import b64encode
from pathlib import Path
from unittest.mock import patch
from host.viewer import app as camera_viewer
fixture = sys.argv[sys.argv.index('--database')+1]
demo = '--test-manager' in sys.argv
bridge = Path(fixture+'.bridge').exists()
board_mode = 'attendance'
def edge(address, path, token, body=None):
    global board_mode
    assert address == '192.168.1.77'
    if path == '/':
        assert body is None
        return 'a'*48 if board_mode == 'attendance' or token == 'a'*48 else None
    if token != 'a'*48:
        return 403, {'error': 'Not the board session'}
    if path == '/status' and Path(fixture+'.status-lost').exists():
        raise TimeoutError('simulated LAN outage')
    if path == '/manager':
        assert json.loads(body) == {'action':'start'}
        board_mode = 'authenticating'
        if Path(fixture+'.lost-reply').exists():
            raise TimeoutError('simulated lost Manager response')
    return 200, {'mode':board_mode}
class Device:
    in_waiting = 0
    def __init__(self, *a, **kw):
        self.sent_outcome = False
    def read(self, count):
        time.sleep(.1)
        if Path(fixture+'.unplug').exists():
            raise serial.SerialException('simulated disconnect')
        count = Path(fixture+'.count')
        face = dict(model='MBF_S8_V1', faces=int(count.read_text() or '0') if demo else 1,
                    dimensions=0 if demo else 512, embedding=[] if demo else [1.]+[0.]*511, boxes=[])
        if demo:
            face['quality'] = dict(accepted=face['faces'] == 1,
                                   status='accepted' if face['faces'] == 1 else 'no_face')
        if Path(fixture+'.quality').exists():
            face['quality'] = dict(accepted=False, status='too_far')
        frame = b64encode(Path(fixture+'.jpg').read_bytes()) if demo else b'/9j/2Q=='
        output = b'@CAMERA:' + frame + b'\\n@FACE:' + json.dumps(face).encode() + b'\\n'
        if not demo:
            older = b64encode(bytes.fromhex('ffd8') + b'older' + bytes.fromhex('ffd9'))
            output = b'@CAMERA:' + older + b'\\n' + output + b'@CAMERA:!invalid!\\n'
        if bridge:
            wifi = not Path(fixture+'.wifi-off').exists()
            acked = Path(fixture+'.acked').exists()
            output += b'@DEVICE:' + json.dumps(dict(device_id='edge', wifi=wifi, local_ip='192.168.1.77',
                                                    mode=board_mode, syncing_events=wifi and not acked,
                                                    pending_events=0 if acked else 1,
                                                    last_ack_id='edge-event' if acked else '')).encode() + b'\\n'
        if Path(fixture+'.hybrid').exists():
            changed = Path(fixture+'.changed').exists()
            result = dict(status='matched', source='edge', name='Other Person' if changed else 'Edge Person',
                          id='other-id' if changed else 'edge-id', similarity=.9, event_status='none', event_id='')
            if not self.sent_outcome:
                saved = dict(result, event_status='saved', event_id='edge-event')
                output += b'@MATCH:'+json.dumps(saved).encode()+b'\\n'
                self.sent_outcome = True
            output += b'@MATCH:'+json.dumps(result).encode()+b'\\n'
        return output
    def close(self): pass
with patch('host.viewer.app.serial.Serial', Device):
    if bridge:
        with patch('host.viewer.app.device_request', edge):
            camera_viewer.main()
    else:
        camera_viewer.main()
'''


class HttpTests(unittest.TestCase):
    def test_device_session_bootstrap_does_not_download_the_page(self):
        from host.viewer.app import device_request

        with patch('host.viewer.app.HTTPConnection') as connection:
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.getheader.return_value = 'edge_manager=' + 'a' * 48 + '; HttpOnly'
            self.assertEqual(device_request('192.168.1.77', '/', None), 'a' * 48)
            client.request.assert_called_once_with('HEAD', '/', None, {'X-Local-Control': '1'})
            response.read.assert_not_called()

    def test_loopback_control_preserves_the_board_session_and_origin(self):
        with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
            path = Path(directory) / 'faces.json'
            Path(str(path) + '.bridge').touch()
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
            sock.close()
            base = f'http://127.0.0.1:{port}'
            process = subprocess.Popen([sys.executable, '-c', FAKE, '--no-browser', '--http-port', str(port),
                                        '--database', str(path)], cwd=ROOT, stdout=subprocess.DEVNULL)
            try:
                for _ in range(50):
                    try:
                        with urlopen(base + '/status', timeout=1) as response:
                            if json.load(response)['device']:
                                break
                    except OSError:
                        pass
                    time.sleep(.1)
                else:
                    self.fail('Board telemetry unavailable')
                with urlopen(base + '/') as response:
                    self.assertIn(b"window.managerUsbStreamUrl='/stream'", response.read())
                status_request = urllib.request.Request(base + '/control/status', headers={'X-Local-Control':'1'})
                with urlopen(status_request) as response:
                    status = json.load(response)
                    self.assertEqual(status['mode'], 'attendance')
                    self.assertTrue(status['syncing_events'])
                    self.assertEqual(status['pending_events'], 1)
                    self.assertNotIn('Set-Cookie', response.headers)
                Path(str(path) + '.wifi-off').touch()
                Path(str(path) + '.hybrid').touch()
                for _ in range(20):
                    with urlopen(status_request, timeout=1) as response:
                        status = json.load(response)
                        if status.get('check_in') == 'edge-event' and status.get('wifi') is False:
                            break
                    time.sleep(.1)
                else:
                    self.fail('The USB bridge did not publish the offline saved check-in')
                self.assertEqual(status['recognition_status'], 'matched')
                self.assertEqual(status['event_status'], 'saved')
                self.assertEqual(status['pending_events'], 1)
                self.assertFalse(status['control_available'])
                self.assertFalse(status['event_synced'])
                headers = {'X-Local-Control':'1', 'Origin':base, 'Content-Type':'application/json'}
                request = urllib.request.Request(base + '/control/manager', data=b'{"action":"start"}', headers=headers)
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    urlopen(request, timeout=2)
                self.assertEqual(exc.exception.code, 503)
                Path(str(path) + '.wifi-off').unlink()
                Path(str(path) + '.status-lost').touch()
                lost_status_request = urllib.request.Request(
                    base + '/control/status', headers={'X-Local-Control':'1', 'Cookie':'usb_edge_manager=' + 'a'*48})
                for _ in range(20):
                    with urlopen(lost_status_request, timeout=1) as response:
                        status = json.load(response)
                    if status['wifi']:
                        break
                    time.sleep(.1)
                else:
                    self.fail('The USB bridge did not receive new Wi-Fi status')
                self.assertFalse(status['control_available'])
                self.assertEqual(status['check_in'], 'edge-event')
                Path(str(path) + '.status-lost').unlink()
                Path(str(path) + '.acked').touch()
                for _ in range(20):
                    with urlopen(status_request, timeout=1) as response:
                        status = json.load(response)
                    if status['event_synced']:
                        break
                    time.sleep(.1)
                else:
                    self.fail('The USB bridge did not publish the matching server ACK')
                self.assertEqual(status['pending_events'], 0)
                self.assertTrue(status['control_available'])
                Path(str(path) + '.changed').touch()
                for _ in range(20):
                    with urlopen(status_request, timeout=1) as response:
                        status = json.load(response)
                    if status.get('recognition_name') == 'Other Person':
                        break
                    time.sleep(.1)
                else:
                    self.fail('The USB bridge did not receive the newer camera result')
                self.assertEqual(status.get('check_in'), 'edge-event')
                self.assertEqual(status.get('check_in_name'), 'Edge Person')
                for update in ({'Origin':'http://192.168.1.77'}, {'Host':'unrelated.test'}, {'X-Local-Control':'0'}):
                    request = urllib.request.Request(base + '/control/manager', data=b'{"action":"start"}',
                                                     headers={**headers, **update})
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        urlopen(request, timeout=2)
                    self.assertEqual(exc.exception.code, 403)
                request = urllib.request.Request(base + '/control/manager', data=b'{"action":"start"}', headers=headers)
                Path(str(path) + '.lost-reply').touch()
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    urlopen(request, timeout=2)
                self.assertEqual(exc.exception.code, 502)
                cookie = exc.exception.headers['Set-Cookie'].split(';', 1)[0]
                self.assertIn('HttpOnly; SameSite=Strict; Path=/control', exc.exception.headers['Set-Cookie'])
                # Another browser cannot claim the active session or send Manager commands.
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    urlopen(request, timeout=2)
                self.assertEqual(exc.exception.code, 403)
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    urlopen(urllib.request.Request(base + '/control/manager', data=b'{"action":"verify"}',
                                                   headers={**headers, 'Cookie':'usb_edge_manager=' + 'b'*48}), timeout=2)
                self.assertEqual(exc.exception.code, 403)
                status_request.add_header('Cookie', cookie)
                with urlopen(status_request, timeout=2) as response:
                    self.assertEqual(json.load(response)['mode'], 'authenticating')
                    self.assertNotIn('Set-Cookie', response.headers)
            finally:
                process.terminate()
                process.wait(timeout=5)

    def test_read_only_viewer_requires_edge_results_and_reconnects(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'faces.json'
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            process = subprocess.Popen([sys.executable, '-c', FAKE, '--no-browser', '--http-port', str(port), '--database', str(path)], cwd=ROOT,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                base = f'http://127.0.0.1:{port}'
                for _ in range(100):
                    try:
                        with urlopen(base+'/status', timeout=1) as response:
                            if json.load(response)['frames']:
                                break
                    except (OSError, urllib.error.URLError):
                        pass
                    time.sleep(.05)
                else:
                    self.fail('Viewer did not start')
                def enroll(name, header=True):
                    headers = {'Content-Type':'application/json'}
                    if header:
                        headers['X-Camera-Viewer'] = '1'
                    request = urllib.request.Request(base+'/enroll', data=json.dumps({'name':name}).encode(), headers=headers)
                    return urlopen(request, timeout=10)
                with self.assertRaises(urllib.error.HTTPError) as rejected:
                    enroll('An', False)
                self.assertEqual(rejected.exception.code, 403)
                self.assertFalse(path.exists())
                with self.assertRaises(urllib.error.HTTPError) as demo_script:
                    urlopen(base+'/manager-demo.js')
                self.assertEqual(demo_script.exception.code, 404)
                with self.assertRaises(urllib.error.HTTPError) as demo_page:
                    urlopen(base+'/manager-preview')
                self.assertEqual(demo_page.exception.code, 404)
                with self.assertRaises(urllib.error.HTTPError) as unauthorized:
                    enroll('An')
                self.assertEqual(unauthorized.exception.code, 403)
                self.assertFalse(path.exists())
                with urlopen(base+'/status') as response:
                    status = json.load(response)
                self.assertEqual(status['recognition']['status'], 'unavailable')
                self.assertFalse(status['enrollment_enabled'])
                self.assertNotIn('embedding', status['face'])
                with urlopen(base+'/stream', timeout=2) as attendance_stream, \
                        urlopen(base+'/stream', timeout=2) as manager_stream:
                    for stream in (attendance_stream, manager_stream):
                        self.assertIn('multipart/x-mixed-replace', stream.headers['Content-Type'])
                        packet = stream.read(256)
                        self.assertIn(b'\xff\xd8\xff\xd9', packet)
                        self.assertNotIn(b'older', packet)
                with self.assertRaises(urllib.error.HTTPError) as vectors:
                    urlopen(base+'/face')
                self.assertEqual(vectors.exception.code, 410)
                Path(str(path)+'.unplug').touch()
                for _ in range(40):
                    with urlopen(base+'/status') as response:
                        disconnected = json.load(response)
                    if disconnected['error']:
                        break
                    time.sleep(.05)
                self.assertEqual(disconnected['recognition']['status'], 'unavailable')
                with self.assertRaises(urllib.error.HTTPError) as disconnected_request:
                    enroll('Binh')
                self.assertEqual(disconnected_request.exception.code, 403)
                self.assertFalse(path.exists())
                self.assertIsNone(disconnected['face'])
                Path(str(path)+'.unplug').unlink()
                for _ in range(100):
                    with urlopen(base+'/status') as response:
                        recovered = json.load(response)
                    if recovered['face'] and not recovered['error']:
                        break
                    time.sleep(.05)
                else:
                    self.fail('USB did not reconnect automatically')
                self.assertEqual(recovered['recognition']['status'], 'unavailable')
                Path(str(path)+'.hybrid').touch()
                for _ in range(40):
                    with urlopen(base+'/status') as response:
                        hybrid = json.load(response)
                    if hybrid.get('hybrid'):
                        break
                    time.sleep(.05)
                self.assertEqual(hybrid['recognition']['name'], 'Edge Person')
                self.assertEqual(hybrid['recognition']['source'], 'edge')
                self.assertEqual(hybrid['recognition']['event_status'], 'saved')
                self.assertEqual(hybrid['recognition']['event_id'], 'edge-event')
                self.assertEqual(hybrid.get('check_in'), 'edge-event')
                self.assertEqual(hybrid.get('check_in_name'), 'Edge Person')
                Path(str(path)+'.changed').touch()
                for _ in range(40):
                    with urlopen(base+'/status') as response:
                        changed_status = json.load(response)
                    changed = changed_status['recognition']
                    if changed.get('id') == 'other-id':
                        break
                    time.sleep(.05)
                self.assertEqual(changed.get('id'), 'other-id')
                self.assertEqual(changed['event_status'], 'none')
                self.assertEqual(changed['event_id'], '')
                self.assertEqual(changed_status.get('check_in'), 'edge-event')
                self.assertEqual(changed_status.get('check_in_name'), 'Edge Person')
                Path(str(path)+'.quality').touch()
                for _ in range(40):
                    with urlopen(base+'/status') as response:
                        rejected_quality=json.load(response)
                    if rejected_quality.get('face',{}).get('quality'):
                        break
                    time.sleep(.05)
                self.assertEqual(rejected_quality['recognition']['status'],'unavailable')
                self.assertIn('lại gần',rejected_quality['recognition']['reason'])
                with self.assertRaises(urllib.error.HTTPError) as rejected_registration:
                    enroll('Binh')
                self.assertEqual(rejected_registration.exception.code,403)
                self.assertFalse(path.exists())
            finally:
                process.terminate()
                process.communicate(timeout=5)

    def test_manager_preview_uses_shared_usb_stream_without_snapshot_polling(self):
        manager_page = (ROOT / 'esp32s3-firmware/main/local_manager.html').read_text(encoding='utf-8')
        demo_script = (ROOT / 'host/viewer/manager-demo.js').read_text(encoding='utf-8')
        self.assertIn("new URL('/stream', viewer.origin)", manager_page)
        self.assertIn('window.managerUsbStreamUrl', manager_page)
        self.assertNotIn("fetch('/preview.jpg'", manager_page)
        self.assertNotIn('setInterval(refreshPreview', manager_page)
        self.assertIn("window.managerUsbStreamUrl = '/stream'", demo_script)

    def test_manager_demo_is_loopback_only(self):
        result = subprocess.run([sys.executable, '-m', 'host.viewer', '--no-browser',
                                 '--host', '0.0.0.0', '--test-manager'], cwd=ROOT,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertIn('loopback', result.stderr)

    def test_demo_shows_check_in_and_keeps_manager_changes_in_the_tab(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is required for the browser workflow')
        with sync_playwright() as playwright, tempfile.TemporaryDirectory() as directory:
            if not Path(playwright.chromium.executable_path).exists():
                self.skipTest('Install Playwright Chromium for the browser workflow')
            with playwright.chromium.launch(args=['--no-proxy-server']) as browser:
                self.check_manager_demo(browser, Path(directory))

    def check_manager_demo(self, browser, directory):
        from playwright.sync_api import expect

        path = directory / 'unused-faces.json'
        count = Path(str(path)+'.count')
        count.write_text('0')
        Path(str(path)+'.quality').touch()
        Image.new('RGB', (320, 240), '#294d45').save(str(path)+'.jpg')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        base = f'http://127.0.0.1:{port}'
        process = subprocess.Popen([sys.executable, '-c', FAKE, '--no-browser', '--http-port',
                                    str(port), '--database', str(path), '--test-manager',
                                    '--demo-name', 'Minh An'], cwd=ROOT,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                try:
                    with urlopen(base+'/manager-demo-camera', timeout=1) as response:
                        if json.load(response)['sequence']:
                            break
                except OSError:
                    pass
                time.sleep(.05)
            else:
                self.fail('Demo viewer did not start')

            context = browser.new_context(viewport={'width':360, 'height':740})
            page = context.new_page()
            page.on('dialog', lambda dialog: dialog.accept())
            posts = []
            page.on('request', lambda request: posts.append(request.url) if request.method == 'POST' else None)
            page.goto(base)
            expect(page.locator('#manage')).to_be_visible()
            expect(page.locator('#preview-feedback')).to_be_hidden()
            count.write_text('1')
            expect(page.locator('#check-in')).to_be_visible()
            expect(page.locator('#check-in-name')).to_have_text('Minh An')
            expect(page.locator('#guide')).to_be_hidden()
            expect(page.locator('#device')).to_be_hidden()
            with urlopen(base+'/status') as response:
                self.assertEqual(json.load(response)['recognition']['status'], 'unavailable')
            expect(page.locator('#check-in')).to_be_hidden(timeout=5000)
            expect(page.locator('#guide')).to_be_visible()
            count.write_text('2')
            expect(page.locator('#preview-feedback')).to_be_hidden()
            page.locator('#manage').click()
            expect(page.get_by_text('Chế độ thử · Quản lý mẫu')).to_have_count(0)
            page.locator('#start').click()
            expect(page.locator('#mode')).to_have_text('Xác thực quản lý')
            expect(page.locator('#camera-preview')).to_be_visible()
            expect(page.locator('#camera-preview')).to_have_js_property('naturalWidth', 320)
            with page.expect_response('**/manager-demo-camera') as camera_response:
                pass
            self.assertFalse(camera_response.value.json()['present'])
            expect(page.locator('#mode')).to_have_text('Xác thực quản lý')
            count.write_text('1')
            expect(page.locator('#roster')).to_contain_text('Nguyễn Minh An')
            page.locator('#new').click()
            page.locator('#employee-id').fill('NV-DEMO')
            page.locator('#employee-name').fill('Lê Minh An')
            page.locator('#username').fill('demo-an')
            page.locator('#password').fill('mat-khau-mau-123')
            page.locator('#capture').click()
            page.locator('#save').click()
            expect(page.locator('#roster')).to_contain_text('Lê Minh An')
            other = context.new_page()
            other.goto(base)
            other.locator('#manage').click()
            other.locator('#start').click()
            expect(other.locator('#roster')).to_contain_text('Nguyễn Minh An')
            expect(other.locator('#roster')).not_to_contain_text('Lê Minh An')
            other.close()
            person = page.locator('#roster li').filter(has_text='NV-DEMO')
            person.get_by_role('button', name='Sửa').click()
            page.locator('#employee-name').fill('Lê Minh An Mới')
            expect(page.locator('#capture')).to_be_hidden()
            expect(page.locator('#camera-preview')).to_be_hidden()
            page.locator('#save').click()
            expect(person).to_contain_text('Lê Minh An Mới')
            person.get_by_role('button', name='Ngừng hoạt động').click()
            page.locator('#remove').click()
            expect(person).to_have_count(0)
            page.locator('#exit').click()
            expect(page.locator('#check-in')).to_be_visible()
            expect(page.locator('#manage')).to_be_visible()
            Path(str(path)+'.unplug').touch()
            expect(page.locator('#connection')).to_be_visible()
            expect(page.locator('#check-in')).to_be_visible()
            expect(page.locator('#check-in')).to_be_hidden(timeout=5000)

            normal = context.new_page()
            live = dict(age=0, face_age=0, face={'faces': 1, 'quality': {'accepted': True}},
                        recognition={'source': 'edge', 'status': 'matched', 'name': 'An',
                                     'event_status': 'queue_full'})
            normal.route('**/status', lambda route: route.fulfill(json=live))
            normal.goto(base, wait_until='domcontentloaded')
            feedback = normal.locator('#preview-feedback')
            expect(feedback).to_have_text('✓ Đã nhận diện: An')
            live.update(check_in='edge-event', check_in_name='An', face={'faces': 0},
                        recognition={'status': 'unavailable'})
            expect(normal.locator('#check-in')).to_be_visible()
            expect(normal.locator('#check-in-name')).to_have_text('An')
            expect(normal.locator('#guide')).to_be_hidden()
            expect(normal.locator('#check-in')).to_be_hidden(timeout=5000)
            expect(normal.locator('#guide')).to_be_visible()
            self.assertEqual(posts, [])
            request = urllib.request.Request(base+'/manager', data=b'{}')
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urlopen(request)
            self.assertEqual(denied.exception.code, 403)
            self.assertFalse(path.exists())
            context.close()
        finally:
            process.terminate()
            process.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
