"""Run against the local preview: PREVIEW_URL=... python scripts/check_frontend.py."""
import os
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get('PREVIEW_URL', 'http://127.0.0.1:8000')
ARTIFACTS = Path('.test-artifacts')
ARTIFACTS.mkdir(exist_ok=True)

with sync_playwright() as playwright:
    options = {'headless': True}
    if os.environ.get('CHROMIUM_EXECUTABLE'):
        options['executable_path'] = os.environ['CHROMIUM_EXECUTABLE']
    browser = playwright.chromium.launch(**options)
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, locale='vi-VN')
    page = context.new_page()
    errors = []
    asset_errors = []
    page.on("response", lambda response: asset_errors.append(response.url) if "/static/" in response.url and response.status >= 400 else None)
    page.on('pageerror', lambda error: errors.append(str(error)))

    page.goto(BASE + '/login/')
    page.screenshot(path=str(ARTIFACTS / 'login.png'), full_page=True, animations='disabled')
    page.get_by_label('Tên đăng nhập').fill('manager')
    page.locator('#id_password').fill('demo-attendance')
    page.get_by_role('button', name='Mở cổng điểm danh').click()
    page.wait_for_url('**/manager/')
    page.screenshot(path=str(ARTIFACTS / 'dashboard-light.png'), full_page=True, animations='disabled')

    for route in ['/manager/attendance/', '/manager/corrections/', '/manager/corrections/1/',
                  '/manager/detections/', '/me/attendance/', '/me/corrections/',
                  '/me/corrections/new/', '/password/change/']:
        response = page.goto(BASE + route)
        assert response.status == 200, (route, response.status)
        assert not page.evaluate('document.documentElement.scrollWidth > innerWidth'), route
    print('PASS: desktop routes render without viewport overflow.')

    page.goto(BASE + '/me/corrections/new/')
    sample_date = page.locator('#id_work_date').get_attribute('max')
    target = (date.fromisoformat(sample_date) - timedelta(days=8)).isoformat()
    page.get_by_label('Ngày cần hiệu chỉnh').fill(target)
    page.get_by_label('Giờ vào đề xuất').fill('08:20:00')
    page.get_by_label('Giờ ra đề xuất').fill('17:45:00')
    page.get_by_label('Lý do hiệu chỉnh').fill('Thử nghiệm giao diện: cần đối chiếu giờ thực tế.')
    page.get_by_role('button', name='Gửi đề nghị').click()
    page.wait_for_url('**/me/corrections/')
    expect(page.get_by_text('Thử nghiệm giao diện: cần đối chiếu giờ thực tế.')).to_be_visible()
    print('PASS: create correction and show pending result.')

    page.goto(BASE + '/manager/corrections/1/')
    page.locator('#id_action').select_option('reject')
    page.get_by_label('Lý do quyết định').fill('Cần bổ sung dữ liệu đối chiếu trong bản xem thử.')
    page.get_by_role('button', name='Lưu quyết định').click()
    expect(page.get_by_text('Cần bổ sung dữ liệu đối chiếu trong bản xem thử.')).to_be_visible()
    print('PASS: manager decision renders persisted preview state.')

    page.goto(BASE + f'/manager/attendance/NV002/{sample_date}/')
    page.get_by_label('Giờ vào có hiệu lực').fill('08:10:00')
    page.get_by_label('Giờ ra có hiệu lực').fill('17:50:00')
    page.get_by_label('Lý do chỉnh sửa').fill('Thử chỉnh sửa trực tiếp trong bản xem thử.')
    page.get_by_role('button', name='Lưu hiệu chỉnh').click()
    expect(page.get_by_text('Thử chỉnh sửa trực tiếp trong bản xem thử.')).to_be_visible()
    page.screenshot(path=str(ARTIFACTS / 'attendance-detail.png'), full_page=True, animations='disabled')

    page.goto(BASE + '/manager/attendance/')
    with page.expect_download() as download:
        page.get_by_role('link', name='Xuất CSV').click()
    assert download.value.suggested_filename.endswith('.csv')
    print('PASS: direct edit, audit and CSV download.')

    page.goto(BASE + '/manager/detections/')
    page.locator('[data-image-url]').first.click()
    expect(page.get_by_role('dialog')).to_be_visible()
    expect(page.get_by_text('Dữ liệu mẫu không kèm ảnh khuôn mặt. Chưa có ảnh để hiển thị.')).to_be_visible()
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).not_to_be_visible()

    for mode in ['dark', 'light']:
        page.evaluate('(theme) => { localStorage.setItem("attendance-theme", theme); document.documentElement.dataset.theme=theme; }', mode)
        page.goto(BASE + '/manager/')
        page.screenshot(path=str(ARTIFACTS / f'dashboard-{mode}.png'), full_page=True, animations='disabled')
    print('PASS: image error dialog and both themes.')

    page.set_viewport_size({'width': 390, 'height': 844})
    for route in ['/manager/', '/manager/attendance/', '/manager/corrections/',
                  '/manager/detections/', '/me/corrections/new/', '/password/change/']:
        page.goto(BASE + route)
        assert not page.evaluate('document.documentElement.scrollWidth > innerWidth'), route
    page.goto(BASE + '/manager/')
    page.screenshot(path=str(ARTIFACTS / 'dashboard-mobile.png'), full_page=True, animations='disabled')
    page.get_by_role('button', name='Mở điều hướng').click()
    expect(page.locator('.sidebar')).to_be_in_viewport()
    expect(page.locator('.main-shell')).to_have_attribute('inert', '')
    page.keyboard.press('Escape')
    expect(page.get_by_role('button', name='Mở điều hướng')).to_be_focused()
    print('PASS: mobile routes, drawer and keyboard focus.')

    page.goto(BASE + '/login/')
    page.get_by_label('Tên đăng nhập').fill('employee')
    page.locator('#id_password').fill('demo-attendance')
    page.get_by_role('button', name='Mở cổng điểm danh').click()
    page.wait_for_url('**/me/attendance/')
    expect(page.locator('.attendance-calendar')).to_be_visible()
    assert page.locator('.attendance-calendar thead th').count() == 7
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    page.get_by_role('link', name='Tháng này', exact=True).click()
    page.wait_for_url('**/me/attendance/')
    assert page.goto(BASE + '/manager/').status == 403
    print('PASS: employee role and forbidden state.')
    assert not errors, errors
    assert not asset_errors, asset_errors
    browser.close()

# Native form flow must also work with JavaScript disabled.
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(**options)
    context = browser.new_context(java_script_enabled=False, viewport={'width': 1280, 'height': 800})
    page = context.new_page()
    page.goto(BASE + '/login/')
    page.get_by_label('Tên đăng nhập').fill('manager')
    page.locator('#id_password').fill('demo-attendance')
    page.get_by_role('button', name='Mở cổng điểm danh').click()
    page.wait_for_url('**/manager/')
    page.goto(BASE + '/me/corrections/new/')
    page.get_by_label('Ngày cần hiệu chỉnh').fill(target)
    page.get_by_label('Giờ vào đề xuất').fill('08:20:00')
    page.get_by_label('Giờ ra đề xuất').fill('17:45:00')
    page.get_by_label('Lý do hiệu chỉnh').fill('Thử biểu mẫu khi JavaScript bị tắt.')
    page.get_by_role('button', name='Gửi đề nghị').click()
    page.wait_for_url('**/me/corrections/')
    expect(page.get_by_text('Thử biểu mẫu khi JavaScript bị tắt.')).to_be_visible()
    browser.close()
    print('PASS: no-JavaScript native form flow; no browser JavaScript errors.')
