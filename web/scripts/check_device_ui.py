"""Exercise the shipped local and USB interfaces at phone widths with simulated data."""

import os
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = Path(os.environ.get('UI_ARTIFACTS', ROOT / '.test-artifacts'))
ARTIFACTS.mkdir(parents=True, exist_ok=True)


def capture(page, name):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert page.locator('html').get_attribute('lang') == 'vi'
    page.screenshot(path=ARTIFACTS / f'{name}.png', full_page=True, animations='disabled')


def check_desktop_capture(page, panel_selector):
    expect(page.locator('#alignment-guide')).to_be_visible()
    preview = page.locator('#guide').bounding_box()
    panel = page.locator(panel_selector).bounding_box()
    assert abs(preview['width'] - 476) < 1 and abs(preview['height'] - 357) < 1
    assert abs(panel['y'] - preview['y']) < 1
    assert panel['x'] > preview['x'] + preview['width']


def watch_check_in_animations(page):
    page.evaluate("""() => {
        window.checkInAnimations = 0;
        document.getElementById('check-in').addEventListener('animationstart', event => {
            if (event.animationName === 'check-in-enter') window.checkInAnimations++;
        });
    }""")


def local_workflow(browser):
    page = browser.new_page(viewport={'width': 360, 'height': 740}, locale='vi-VN')
    origin = 'http://edge.review'
    viewer = 'http://127.0.0.1:8765'
    board = {'mode': 'attendance', 'message': '', 'face_ready': False,
             'capture_quality_status': 'no_face'}
    employee = {'employee_id': 'NV-101', 'name': 'Lê Minh An', 'role': 'employee', 'version': 7}
    roster = [employee]
    changes = []
    errors = []
    failed_challenges = set()
    retry_message = 'Chưa thể bắt đầu xác thực. Hãy thử lại.'
    photo = BytesIO()
    sample = Image.new('RGB', (320, 240), '#294d45')
    draw = ImageDraw.Draw(sample)
    draw.ellipse((123, 35, 197, 118), fill='#9ed6c4')
    draw.rounded_rectangle((97, 132, 223, 215), radius=25, fill='#9ed6c4')
    sample.save(photo, 'JPEG')
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('dialog', lambda dialog: dialog.accept())

    def respond(route):
        path = urlparse(route.request.url).path
        if path == '/':
            return route.fulfill(path=ROOT / 'esp32s3-firmware/main/local_manager.html', content_type='text/html')
        if path == '/status':
            return route.fulfill(json=board)
        if path == '/preview':
            assert route.request.headers['x-local-control'] == '1'
            return route.fulfill(body=photo.getvalue(), content_type='image/jpeg')
        fields = route.request.post_data_json
        action = fields['action']
        assert route.request.headers['x-local-control'] == '1'
        extra = {}
        if action in ('start', 'delete_begin') and action not in failed_challenges:
            failed_challenges.add(action)
            board.update(face_ready=False, message=retry_message)
            return route.fulfill(json=board)
        if action == 'start':
            board.update(mode='authenticating', idle_seconds_left=24, face_ready=False, message='')
        elif action == 'verify':
            assert board['face_ready']
            deleting = board['mode'] == 'reauthenticating'
            board.update(mode='manager', face_ready=False, delete_ready=deleting, idle_seconds_left=176)
        elif action == 'list':
            extra['employees'] = roster
        elif action == 'enroll':
            board.update(mode='enrolling', face_ready=False,
                         capture_quality_status='too_far', message='')
        elif action == 'change':
            changes.append(fields)
            if fields['kind'] == 'update':
                assert board['mode'] == 'manager' and not board['face_ready']
                # An earlier commit id must never be mistaken for this rejected edit.
                board['message'] = 'Dữ liệu bị trùng hoặc đã thay đổi.'
            else:
                board.update(retry_pending=True, message='Máy chủ chưa phản hồi.')
        elif action == 'retry':
            assert board['retry_pending'] and len(changes) == 1
            roster.append({'employee_id': 'NV-102', 'name': 'Vũ Gia Hân', 'role': 'employee', 'version': 1})
            board.update(mode='manager', retry_pending=False, face_ready=False, cache_applied=False,
                         committed_revision='revision-demo', message='Máy chủ đã lưu. Thiết bị chưa cập nhật.')
            extra['change_committed'] = True
        elif action == 'apply':
            board.update(cache_applied=True, message='Thiết bị đã cập nhật.')
        elif action == 'cancel':
            board.update(mode='manager', face_ready=False, delete_ready=False, message='')
        elif action == 'delete_begin':
            assert fields == {'action': action, 'employee_id': 'NV-101', 'version': 7, 'confirmed': True}
            board.update(mode='reauthenticating', face_ready=False, message='')
        elif action == 'remove':
            assert board['delete_ready']
            roster.remove(employee)
            board.update(delete_ready=False, committed_revision='revision-demo-2',
                         cache_applied=True, message='Đã lưu và cập nhật thiết bị.')
            extra['change_committed'] = True
        else:
            raise AssertionError(action)
        return route.fulfill(json={**board, **extra})

    page.route(origin + '/**', respond)
    page.route(viewer + '/stream', lambda route: route.fulfill(body=photo.getvalue(), content_type='image/jpeg'))
    page.goto(origin + '/?from=camera', referer=viewer + '/')
    expect(page.locator('#start')).to_be_enabled()
    expect(page.locator('#camera-preview')).to_be_hidden()
    capture(page, 'thiet-bi-01-diem-danh')
    page.locator('#start').click()
    expect(page.locator('#message')).to_have_text(retry_message)
    expect(page.locator('#verify')).to_be_hidden()
    expect(page.locator('#start')).to_be_enabled()
    page.locator('#start').click()
    expect(page.locator('#verify')).to_be_disabled()
    expect(page.locator('#camera-preview')).to_be_visible()
    expect(page.locator('#password-login')).to_be_hidden()
    expect(page.locator('#manager-password')).to_be_disabled()
    page.wait_for_function("document.querySelector('#camera-preview').naturalWidth === 320")
    alignment = page.locator('#alignment-guide')
    expect(alignment).to_be_visible()
    expect(alignment.locator('path[d="M102 91H218"]')).to_have_count(1)
    preview, panel = page.locator('#guide').bounding_box(), page.locator('#session').bounding_box()
    assert abs(preview['width'] - 326) < 1
    assert panel['y'] >= preview['y'] + preview['height']
    capture(page, 'thiet-bi-02-xac-thuc')
    page.set_viewport_size({'width': 1100, 'height': 800})
    check_desktop_capture(page, '#session')
    capture(page, 'thiet-bi-02-xac-thuc-desktop')
    page.set_viewport_size({'width': 360, 'height': 740})
    board['face_ready'] = True
    page.locator('#verify').click()
    expect(page.locator('#roster')).to_contain_text('Lê Minh An')
    expect(page.locator('#camera-preview')).to_be_hidden()
    expect(page.locator('#editor')).to_be_hidden()
    capture(page, 'thiet-bi-03-danh-sach')
    page.set_viewport_size({'width': 1100, 'height': 800})
    page.locator('#new').click()
    check_desktop_capture(page, '#editor')
    expect(page.locator('#face-feedback')).to_be_hidden()
    expect(page.locator('#save')).to_be_hidden()
    page.locator('#employee-id').fill('NV-102')
    page.locator('#employee-name').fill('Vũ Gia Hân')
    page.locator('#username').fill('gia-han')
    page.locator('#password').fill('1234567890')
    page.locator('#capture').click()
    expect(page.locator('#capture-state')).to_contain_text('Đưa mặt lại gần camera hơn.')
    check_desktop_capture(page, '#editor')
    expect(page.locator('#face-feedback')).to_contain_text('Đưa mặt lại gần camera hơn.')
    expect(page.locator('#save')).to_be_hidden()
    expect(page.locator('#capture-face')).to_have_count(0)
    board['face_ready'] = True
    expect(page.locator('#save')).to_be_visible()
    page.locator('#save').click()
    expect(page.locator('#message')).to_contain_text('Mật khẩu không được chỉ gồm chữ số')
    assert not changes
    page.locator('#password').fill('ChiLaMatKhauMau123')
    capture(page, 'thiet-bi-04-them-desktop')
    page.set_viewport_size({'width': 360, 'height': 740})
    capture(page, 'thiet-bi-04-them')
    page.locator('#save').click()
    expect(page.locator('#retry')).to_be_visible()
    assert changes[0]['kind'] == 'create' and changes[0]['expected_version'] == 0
    page.locator('#retry').click()
    expect(page.locator('#editor')).to_be_hidden()
    expect(page.locator('#camera-preview')).to_be_hidden()
    expect(page.locator('#roster')).to_contain_text('Vũ Gia Hân')
    expect(page.locator('#apply')).to_be_visible()
    capture(page, 'thiet-bi-05-cho-dong-bo')
    page.locator('#apply').click()
    expect(page.locator('#apply')).to_be_hidden()

    page.set_viewport_size({'width': 1100, 'height': 800})
    page.get_by_role('button', name='Sửa', exact=True).first.click()
    expect(page.locator('#camera-preview')).to_be_hidden()
    expect(page.locator('#face-feedback')).to_be_hidden()
    expect(page.locator('#capture')).to_be_hidden()
    expect(page.locator('#account-fields')).to_be_hidden()
    expect(page.locator('#employee-id')).to_have_value('NV-101')
    page.locator('#employee-name').fill('Lê Minh An Mới')
    page.locator('#save').click()
    expect(page.locator('#message')).to_contain_text('Dữ liệu bị trùng')
    expect(page.locator('#editor')).to_be_visible()
    assert changes[1] == {'action': 'change', 'kind': 'update', 'expected_version': 7,
                          'employee_id': 'NV-101', 'name': 'Lê Minh An Mới', 'role': 'employee'}
    capture(page, 'thiet-bi-06-sua-nhan-vien-desktop')
    page.set_viewport_size({'width': 360, 'height': 740})
    capture(page, 'thiet-bi-06-sua-nhan-vien')
    page.locator('#cancel').click()
    expect(page.locator('#camera-preview')).to_be_hidden()
    delete_employee = page.locator('#roster').get_by_role('button', name='Ngừng hoạt động').first
    delete_employee.click()
    expect(page.locator('#message')).to_have_text(retry_message)
    expect(page.locator('#remove')).to_be_hidden()
    expect(delete_employee).to_be_enabled()
    delete_employee.click()
    expect(page.locator('#mode')).to_have_text('Xác thực lại')
    expect(page.locator('#camera-preview')).to_be_visible()
    expect(alignment).to_be_visible()
    expect(page.locator('#password-login')).to_be_hidden()
    expect(page.locator('#remove')).to_be_hidden()
    board['face_ready'] = True
    page.locator('#verify').click()
    expect(page.locator('#remove')).to_be_enabled()
    capture(page, 'thiet-bi-07-xac-nhan-ngung-hoat-dong')
    page.locator('#remove').click()
    expect(page.locator('#roster')).not_to_contain_text('Lê Minh An')
    board.update(mode='attendance', idle_seconds_left=0, message='Phiên đã hết hạn.')
    expect(page.locator('#start')).to_be_enabled()
    expect(page.locator('#message')).to_have_text('Phiên đã hết hạn.')
    assert page.locator('#roster').inner_text() == ''

    board.update(mode='authenticating', message='')
    page.goto(origin + '/?debug=0')
    expect(page.locator('#verify')).to_be_visible()
    expect(page.locator('#password-login')).to_be_hidden()
    page.goto(origin + '/?debug=1')
    expect(page.locator('#password-login')).to_be_visible()
    expect(page.locator('#manager-password')).to_be_enabled()
    board['mode'] = 'reauthenticating'
    expect(page.locator('#mode')).to_have_text('Xác thực lại')
    expect(page.locator('#password-login')).to_be_visible()
    board['mode'] = 'attendance'
    expect(page.locator('#start')).to_be_enabled()
    expect(page.locator('#password-login')).to_be_hidden()
    board.update(recognition_status='matched', recognition_name='Lê Minh An', event_status='saved')
    page.goto(origin + '/')
    page.wait_for_function("document.querySelector('#camera-preview').naturalWidth === 320")
    expect(page.locator('#camera-preview')).to_have_attribute('src', re.compile(r'^blob:' + re.escape(origin) + '/'))
    expect(page.locator('#attendance-result')).to_contain_text('Lê Minh An')
    expect(page.locator('#check-in')).to_be_hidden()
    watch_check_in_animations(page)
    board.update(check_in='review-local', pending_events=1, wifi=True, syncing_events=True)
    expect(page.locator('#check-in')).to_be_visible()
    expect(page.locator('#check-in-name')).to_have_text('Lê Minh An')
    expect(page.locator('#attendance-sync')).to_have_text('Đang đồng bộ · 1 lượt chờ')
    expect(page.locator('#sync-track')).to_be_visible()
    page.wait_for_function('window.checkInAnimations === 1')
    capture(page, 'local-attendance-confirmation')
    board.update(syncing_events=False, pending_events=0, event_synced=True)
    expect(page.locator('#sync-track')).to_be_hidden()
    expect(page.locator('#attendance-sync')).to_have_text('Đã đồng bộ lượt này.')
    expect(page.locator('#check-in')).to_be_hidden(timeout=4000)
    expect(page.locator('#attendance-result')).to_contain_text('Lê Minh An')
    assert page.evaluate('window.checkInAnimations') == 1
    board.update(check_in='review-local-second', check_in_name='Lê Minh An',
                 recognition_status='unavailable', recognition_name='')
    page.wait_for_function('window.checkInAnimations === 2')
    expect(page.locator('#check-in-name')).to_have_text('Lê Minh An')
    assert not errors, errors
    page.close()


def camera_workflow(browser):
    page = browser.new_page(viewport={'width': 320, 'height': 640}, locale='vi-VN')
    origin = 'http://camera.review'
    frame = ARTIFACTS / 'camera-frame.png'
    sample = Image.new('RGB', (320, 240), '#294d45')
    draw = ImageDraw.Draw(sample)
    draw.ellipse((132, 46, 188, 108), fill='#9ed6c4')
    draw.rounded_rectangle((108, 120, 212, 181), radius=25, fill='#9ed6c4')
    sample.save(frame)
    device = {'wifi': True, 'clock_ready': False, 'pending_events': 0, 'mode': 'attendance', 'local_ip': '192.0.2.10'}
    quality = {'accepted': True, 'status': 'accepted'}
    result = {'source': 'edge', 'status': 'matched', 'name': 'Lê Minh An', 'id': 'NV-101',
              'event_status': 'clock_unready', 'event_id': ''}
    status = {'age': .1, 'face_age': .1, 'device': device, 'face': {'quality': quality}, 'recognition': result}

    def respond(route):
        path = urlparse(route.request.url).path
        if path == '/':
            return route.fulfill(path=ROOT / 'host/viewer/index.html', content_type='text/html')
        if path == '/stream':
            return route.fulfill(path=frame, content_type='image/png')
        return route.fulfill(json=status)

    page.route(origin + '/**', respond)
    page.goto(origin)
    expect(page.locator('#recognition')).to_have_text('Lê Minh An')
    expect(page.locator('#device')).to_have_text('Chưa có giờ chính xác để lưu.')
    capture(page, 'camera-09-cho-dong-bo-gio')
    device.update(clock_ready=True, pending_events=1)
    result.update(event_status='saved', event_id='review-1')
    expect(page.locator('#device')).to_have_text('Đã lưu tại thiết bị · 1 lượt chờ đồng bộ')
    expect(page.locator('#sync-track')).to_be_hidden()
    watch_check_in_animations(page)
    device.update(syncing_events=True)
    status.update(check_in='review-1', check_in_name='Lê Minh An', face_age=3)
    expect(page.locator('#check-in')).to_be_visible()
    expect(page.locator('#check-in-name')).to_have_text('Lê Minh An')
    expect(page.locator('#device')).to_have_text('Đang đồng bộ · 1 lượt chờ')
    expect(page.locator('#sync-track')).to_be_visible()
    page.wait_for_function('window.checkInAnimations === 1')
    capture(page, 'camera-01-nhan-dien')
    # Deliver the next saved ID while the first confirmation is still showing.
    status['check_in'] = 'review-2'
    result['event_id'] = 'review-2'
    page.wait_for_function('window.checkInAnimations === 2')
    device.update(last_ack_id='review-2', pending_events=0, syncing_events=False)
    expect(page.locator('#device')).to_have_text('Đã đồng bộ lượt này.')
    expect(page.locator('#sync-track')).to_be_hidden()
    capture(page, 'camera-02-da-dong-bo')
    status.pop('check_in')
    status['face_age'] = .1
    expect(page.locator('#check-in')).to_be_hidden(timeout=4000)
    result.update(event_status='none', event_id='')
    device.update(last_ack_id='another-event', local_ip='192.0.2.11')
    expect(page.locator('#manage')).to_have_attribute('href', 'http://192.0.2.11/?from=camera')
    expect(page.locator('#device')).to_have_text('Đã đồng bộ lượt này.')
    result.update(status='unknown', event_status='saved', event_id='review-2')
    device.update(wifi=False, pending_events=2)
    expect(page.locator('#recognition')).to_have_text('Không xác định')
    expect(page.locator('#device')).to_have_text('Mất mạng · 2 lượt chờ')
    capture(page, 'camera-03-mat-mang')
    result.update(event_status='storage_error', event_id='')
    expect(page.locator('#device')).to_have_text('Không lưu được lượt nhận diện.')
    capture(page, 'camera-04-loi-luu')
    result.update(event_status='queue_full')
    device.update(pending_events=20)
    expect(page.locator('#device')).to_have_text('Hàng đợi đã đầy. Chưa lưu lượt nhận diện mới.')
    capture(page, 'camera-07-hang-doi-day')
    result.update(event_status='none')
    device.update(wifi=True, local_ip='192.0.2.12')
    expect(page.locator('#manage')).to_have_attribute('href', 'http://192.0.2.12/?from=camera')
    expect(page.locator('#device')).to_have_text('Hàng đợi đã đầy. Chưa lưu lượt nhận diện mới.')
    quality.update(accepted=False, status='multiple_faces')
    expect(page.locator('#quality')).to_have_text('Mỗi lần chỉ một người đứng trước camera.')
    capture(page, 'camera-05-nhieu-khuon-mat')
    quality.update(accepted=True, status='accepted')
    result.update(event_status='saved', event_id='review-3')
    device.update(wifi=True, last_sync_error='id_conflict')
    expect(page.locator('#device')).to_have_text('Máy chủ từ chối đồng bộ. Bản ghi vẫn được giữ trên thiết bị.')
    device.update(last_sync_error='tls')
    expect(page.locator('#device')).to_have_text('Kết nối an toàn gặp lỗi. Các lượt chờ đồng bộ vẫn được giữ.')
    capture(page, 'camera-08-loi-ket-noi-an-toan')
    device.update(last_sync_error='dns')
    expect(page.locator('#device')).to_have_text('Chưa đồng bộ được. Thiết bị sẽ gửi lại.')
    result.update(event_status='none', event_id='')
    device.update(mode='manager', last_sync_error='none')
    page.reload()
    expect(page.locator('#recognition')).to_have_text('Đã tạm dừng điểm danh')
    expect(page.locator('#quality')).to_contain_text('Thoát về điểm danh')
    expect(page.locator('#preview-feedback')).to_be_hidden()
    status['manager_demo'] = True
    page.reload()
    expect(page.locator('#manage')).to_have_attribute('href', 'http://192.0.2.12/?from=camera')
    result.update(event_status='manager_mode_paused')
    device.update(mode='attendance', local_ip='192.0.2.13')
    expect(page.locator('#manage')).to_have_attribute('href', '/manager-preview')
    status.pop('manager_demo')
    expect(page.locator('#manage')).to_have_attribute('href', 'http://192.0.2.13/?from=camera')
    expect(page.locator('#recognition')).to_have_text('Camera điểm danh')
    expect(page.locator('#preview-feedback')).to_be_hidden()
    status['device'] = None
    expect(page.locator('#recognition')).to_have_text('Đã tạm dừng điểm danh')
    status['device'] = device
    result.update(event_status='saved', event_id='review-4')
    expect(page.locator('#recognition')).to_have_text('Không xác định')
    expect(page.locator('#device')).to_have_text('Đã lưu tại thiết bị · 20 lượt chờ đồng bộ')
    status['age'] = 3
    expect(page.locator('#device')).to_be_hidden()
    expect(page.locator('#connection')).to_be_visible()
    capture(page, 'camera-06-mat-camera')
    page.close()
    frame.unlink()


def return_workflow(browser):
    page = browser.new_page(viewport={'width': 360, 'height': 740})
    page.clock.install()
    viewer = 'http://127.0.0.1:8765'
    edge = 'http://192.0.2.10'
    page.context.add_cookies([{'name': 'edge_manager', 'value': 'owner', 'url': edge,
                               'httpOnly': True, 'sameSite': 'Strict'}])
    board = {'mode': 'manager'}
    fail_exit = True
    navigation_cookies = []

    def respond(route):
        path = urlparse(route.request.url).path
        cookie = route.request.all_headers().get('cookie', '')
        if path == '/':
            navigation_cookies.append(cookie)
            return route.fulfill(path=ROOT / 'esp32s3-firmware/main/local_manager.html', content_type='text/html')
        if cookie != 'edge_manager=owner':
            return route.fulfill(status=403, json={})
        if path == '/status':
            return route.fulfill(json=board)
        if path == '/preview':
            return route.fulfill(status=503)
        assert route.request.post_data_json == {'action': 'exit'}
        if fail_exit:
            return route.fulfill(status=409, json={})
        board.update(mode='attendance', message='Đã trở lại chế độ điểm danh.')
        return route.fulfill(json=board)

    page.route(edge + '/**', respond)
    page.route(viewer + '/', lambda route: route.fulfill(
        content_type='text/html; charset=utf-8',
        body=f'<a referrerpolicy="origin" href="{edge}/?from=camera">Quản lý</a>'))
    page.goto(viewer)
    page.get_by_role('link', name='Quản lý').click()
    expect(page.locator('#exit')).to_be_enabled()
    assert navigation_cookies == ['']

    stranger = browser.new_page()
    stranger.route(edge + '/**', respond)
    stranger.goto(edge)
    expect(stranger.locator('#message')).to_contain_text('Hãy dùng trình duyệt đã mở chế độ Quản lý')
    expect(stranger.locator('#exit')).to_be_hidden()
    stranger.close()

    page.locator('#exit').click()
    expect(page.locator('#message')).to_contain_text('Chưa thể thực hiện')
    expect(page).to_have_url(edge + '/?from=camera')
    fail_exit = False
    page.locator('#exit').click()
    expect(page).to_have_url(viewer + '/')

    board['mode'] = 'manager'
    page.goto(edge)
    page.locator('#exit').click()
    expect(page.locator('#start')).to_be_enabled()
    expect(page).to_have_url(edge + '/')
    notice = page.locator('#message')
    expect(notice).to_have_text('Đã trở lại chế độ điểm danh.')
    expect(notice).to_be_visible()
    expect(notice).to_have_css('position', 'fixed')
    page.clock.fast_forward(4400)
    expect(notice).to_be_visible()
    page.clock.fast_forward(700)
    expect(notice).to_be_hidden()
    with page.expect_response(edge + '/status'):
        page.clock.fast_forward(1100)
    expect(notice).to_be_hidden()
    page.close()


def usb_single_page_workflow(browser):
    page = browser.new_page()
    viewer = 'http://127.0.0.1:8765'
    mode = 'attendance'
    offline = False
    acknowledged = False
    photo = BytesIO()
    Image.new('RGB', (320, 240), '#294d45').save(photo, 'JPEG')
    html = (ROOT / 'esp32s3-firmware/main/local_manager.html').read_text().replace(
        '<script>', "<script>window.managerControlPrefix='/control'; window.managerUsbStreamUrl='/stream';", 1)

    def control(route):
        nonlocal mode
        path = urlparse(route.request.url).path
        if path == '/':
            return route.fulfill(body=html, content_type='text/html')
        if path == '/stream':
            return route.fulfill(body=photo.getvalue(), content_type='image/jpeg')
        assert path in ('/control/status', '/control/manager')
        assert route.request.headers['x-local-control'] == '1'
        if path == '/control/manager':
            mode = {'start': 'authenticating', 'exit': 'attendance'}[route.request.post_data_json['action']]
        status = {'mode': mode}
        if offline:
            status.update(wifi=False, control_available=False, pending_events=1,
                          recognition_status='matched', recognition_name='Lê Minh An',
                          check_in='offline-saved', check_in_name='Lê Minh An', event_status='saved')
        elif acknowledged:
            status.update(wifi=True, pending_events=0, event_synced=True)
        return route.fulfill(json=status)

    page.route(viewer + '/**', control)
    page.goto(viewer + '/')
    expect(page).to_have_url(viewer + '/')
    page.wait_for_function("document.querySelector('#camera-preview').naturalWidth === 320")
    frame = page.locator('#camera-preview')
    expect(frame).to_have_attribute('src', '/stream')
    offline = True
    expect(page.locator('#check-in')).to_be_visible()
    expect(page.locator('#check-in-name')).to_have_text('Lê Minh An')
    expect(page.locator('#sync-label')).to_have_text('Mất mạng · 1 lượt chờ')
    expect(page.locator('#sync-track')).to_be_hidden()
    expect(page.locator('#start')).to_be_disabled()
    expect(frame).to_be_visible()
    offline = False
    acknowledged = True
    expect(page.locator('#sync-label')).to_have_text('Đã đồng bộ lượt này.')
    expect(page.locator('#start')).to_be_enabled()
    page.locator('#start').click()
    expect(page.locator('#mode')).to_have_text('Xác thực quản lý')
    expect(frame).to_have_attribute('src', '/stream')
    page.locator('#exit').click()
    expect(page.locator('#start')).to_be_enabled()
    expect(page).to_have_url(viewer + '/')
    expect(frame).to_have_attribute('src', '/stream')
    page.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        executable = os.environ.get('CHROMIUM_EXECUTABLE')
        browser = playwright.chromium.launch(executable_path=executable, args=['--no-proxy-server'])
        local_workflow(browser)
        camera_workflow(browser)
        return_workflow(browser)
        usb_single_page_workflow(browser)
        browser.close()
    print('PASS: local controls, camera feedback, and single-page USB launch.')
