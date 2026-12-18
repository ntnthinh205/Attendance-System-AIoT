from datetime import timedelta
import calendar
from django.test import SimpleTestCase, Client
from .fixtures import TODAY


class FrontendPreviewTests(SimpleTestCase):
    def setUp(self):
        self.client.post('/login/', {'username': 'manager', 'password': 'demo-attendance'})

    def test_all_pages_render_and_use_local_assets(self):
        routes = ['/manager/', '/manager/attendance/', '/manager/corrections/', '/manager/corrections/1/',
            '/manager/detections/', '/me/attendance/', '/me/corrections/', '/me/corrections/new/', '/password/change/']
        for route in routes:
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Bản xem thử')
                self.assertContains(response, '/static/frontend/app.css')
                self.assertNotContains(response, '—')
                self.assertNotContains(response, '–')

    def test_employee_has_no_manager_data(self):
        manager_page = self.client.get('/manager/attendance/')
        self.assertNotContains(manager_page, 'aria-label="Cá nhân"')
        self.client.post('/login/', {'username': 'employee', 'password': 'demo-attendance'})
        for route in ['/manager/', '/manager/attendance/', '/manager/corrections/', '/manager/detections/',
                '/manager/attendance/export.csv', '/manager/corrections/1/', '/manager/detections/1/image/']:
            self.assertEqual(self.client.get(route).status_code, 403, route)
        response = self.client.get('/me/attendance/', {'employee_id': 'NV001'})
        self.assertContains(response, 'Điểm danh của tôi')
        self.assertNotContains(response, 'Xem điểm danh Lê Hoàng Nam')

    def test_missing_identity_redirects_and_post_uses_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.get('/me/attendance/').status_code, 302)
        self.assertEqual(client.post('/login/', {'username': 'manager', 'password': 'demo-attendance'}).status_code, 403)
        self.assertEqual(self.client.get('/logout/').status_code, 405)

    def test_login_cannot_redirect_to_external_host(self):
        response = self.client.post('/login/?next=https://example.org/', {'username': 'manager', 'password': 'demo-attendance'})
        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_invalid_range_does_not_show_unfiltered_data(self):
        response = self.client.get('/manager/attendance/', {'from': '2026-10-20', 'to': '2026-10-01'})
        self.assertContains(response, 'Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.')
        self.assertEqual(len(response.context['page_obj']), 0)
        self.assertEqual(self.client.get('/manager/attendance/export.csv', {'from': 'wrong'}).status_code, 400)

    def test_filter_and_pagination_preserve_query(self):
        response = self.client.get('/manager/attendance/', {'from': '2026-01-01', 'to': TODAY.isoformat(), 'page': 2})
        self.assertEqual(response.context['page_obj'].number, 2)
        self.assertContains(response, 'from=2026-01-01')

    def test_correction_validation_create_and_duplicate(self):
        self.client.post('/login/', {'username': 'employee', 'password': 'demo-attendance'})
        day = (TODAY - timedelta(days=8)).isoformat()
        data = {'work_date': day, 'proposed_in': '08:20', 'proposed_out': '17:45', 'reason': 'Dữ liệu thử.'}
        bad = self.client.post('/me/corrections/new/', dict(data, proposed_out='07:00'))
        self.assertContains(bad, 'Giờ ra phải bằng hoặc sau giờ vào.')
        response = self.client.post('/me/corrections/new/', data)
        self.assertRedirects(response, '/me/corrections/')
        duplicate = self.client.post('/me/corrections/new/', data)
        self.assertContains(duplicate, 'Bạn đã có yêu cầu đang chờ cho ngày này.')

    def test_approve_updates_only_preview_and_prevents_double_decision(self):
        response = self.client.get('/manager/corrections/1/')
        self.assertContains(response, 'Ảnh điểm danh trong ngày')
        self.assertTrue(response.context['detections'])
        version = response.context['row']['version']
        data = {'action': 'approve', 'approved_in': '08:20', 'approved_out': '17:45', 'decision_reason': 'Đã đối chiếu mẫu.', 'expected_version': version}
        self.assertEqual(self.client.post('/manager/corrections/1/decision/', data).status_code, 302)
        result = self.client.get('/manager/corrections/1/')
        self.assertContains(result, 'Đã duyệt')
        self.assertEqual(result.context['row']['check_in'], '08:20:00')
        self.assertEqual(self.client.post('/manager/corrections/1/decision/', data).status_code, 409)

    def test_reject_does_not_change_attendance(self):
        before = self.client.get('/manager/corrections/1/').context['row']['check_in']
        response = self.client.post('/manager/corrections/1/decision/', {'action': 'reject', 'decision_reason': 'Chưa đủ thông tin.'})
        self.assertEqual(response.status_code, 302)
        after = self.client.get('/manager/corrections/1/').context['row']['check_in']
        self.assertEqual(before, after)

    def test_direct_edit_and_stale_version(self):
        day = TODAY.isoformat()
        url = f'/manager/attendance/NV002/{day}/'
        row = self.client.get(url).context['row']
        data = {'effective_in': '08:00', 'effective_out': '17:50', 'reason': '<script>alert(1)</script>', 'expected_version': row['version']}
        self.assertEqual(self.client.post(url + 'edit/', data).status_code, 302)
        response = self.client.get(url)
        self.assertContains(response, 'Chi tiết lượt vào / ra trong ngày')
        self.assertContains(response, '&lt;script&gt;')
        self.assertEqual(response.context['row']['check_in'], '08:00:00')
        self.assertEqual(self.client.post(url + 'edit/', data).status_code, 409)

    def test_unknown_and_empty_and_csv(self):
        response = self.client.get('/manager/detections/', {'result': 'Unknown'})
        self.assertTrue(all(item['result'] == 'Unknown' for item in response.context['page_obj']))
        response = self.client.get('/manager/detections/', {'result': 'Unknown', 'employee_id': 'NV002'})
        self.assertContains(response, 'Bộ lọc Không xác định không kết hợp')
        response = self.client.get('/manager/attendance/', {'from': '2025-01-01', 'to': '2025-01-01'})
        self.assertContains(response, 'Chưa có dữ liệu phù hợp')
        response = self.client.get('/manager/attendance/export.csv', {'employee_id': 'NV002', 'from': TODAY.isoformat(), 'to': TODAY.isoformat()})
        self.assertEqual(response.status_code, 200)
        csv_text = response.content.decode()
        self.assertTrue(csv_text.startswith('Employee ID,Name,Date,Check-in,Check-out,Status'))
        self.assertIn('NV002', csv_text)
        self.assertNotIn('NV003', csv_text)

    def test_password_mismatch_is_inline_and_preview_never_claims_saved(self):
        response = self.client.post('/password/change/', {'old_password': 'example', 'new_password1': 'example-long-123', 'new_password2': 'different-long-123'})
        self.assertContains(response, 'Mật khẩu xác nhận chưa khớp.')
        response = self.client.post('/password/change/', {'old_password': 'example', 'new_password1': 'example-long-123', 'new_password2': 'example-long-123'})
        self.assertContains(response, 'Bản xem thử không thay đổi mật khẩu')

    def test_login_invalid_credentials_show_error_without_starting_session(self):
        self.client.post('/logout/')
        response = self.client.post('/login/', {'username': 'manager', 'password': 'wrong'})
        self.assertContains(response, 'Tên đăng nhập hoặc mật khẩu mẫu không đúng.')
        self.assertEqual(self.client.get('/manager/').status_code, 302)

    def test_personal_calendar_hours_pending_approved_and_scope(self):
        self.client.post('/login/', {'username': 'employee', 'password': 'demo-attendance'})
        response = self.client.get('/me/attendance/', {'employee_id': 'NV001'})
        self.assertTemplateUsed(response, 'frontend/calendar.html')
        cells = [cell for week in response.context['weeks'] for cell in week if cell['in_month']]
        self.assertEqual(len(cells), calendar.monthrange(TODAY.year, TODAY.month)[1])
        self.assertTrue(all(not c['row'] or c['row']['employee']['id'] == 'NV002' for c in cells))
        for cell in cells:
            if cell['row'] and cell['row']['check_in']:
                self.assertEqual(cell['start'], cell['row']['check_in'][:5])
        recent = [c for c in cells if c['date'] == TODAY - timedelta(days=1)]
        if recent:
            self.assertEqual(recent[0]['state'], 'pending')
        approved = [c for c in cells if c['date'] == TODAY - timedelta(days=4)]
        if approved:
            self.assertEqual(approved[0]['state'], 'approved')
            self.assertEqual((approved[0]['start'], approved[0]['end']), ('08:20', '17:45'))

    def test_calendar_month_validation_boundaries_and_leap_year(self):
        from datetime import date
        from unittest.mock import patch
        for invalid in ['wrong', '2026-13', '2026-1', '2025-12', '9999-12']:
            self.assertEqual(self.client.get('/me/attendance/', {'month': invalid}).status_code, 400)
        with patch('frontend.preview.TODAY', date(2028, 3, 10)):
            response = self.client.get('/me/attendance/', {'month': '2028-02'})
            cells = [cell for week in response.context['weeks'] for cell in week if cell['in_month']]
            self.assertEqual(len(cells), 29)
            self.assertEqual(response.context['previous_month'], '2028-01')
            self.assertEqual(response.context['next_month'], '2028-03')
        first = self.client.get('/me/attendance/', {'month': '2026-01'})
        self.assertEqual(first.context['previous_month'], '')

    def test_calendar_pending_priority_rejected_neutral_and_future_empty(self):
        self.client.post('/login/', {'username': 'employee', 'password': 'demo-attendance'})
        day = TODAY.isoformat()
        session = self.client.session
        base = {'employee_id': 'NV002', 'work_date': day, 'created_at': day, 'proposed_in': '08:00:00', 'proposed_out': '17:40:00', 'approved_in': '08:00:00', 'approved_out': '17:40:00'}
        session['corrections'] = [dict(base, id=100, status='Approved'), dict(base, id=101, status='Pending')]
        session.save()
        response = self.client.get('/me/attendance/')
        cell = next(c for week in response.context['weeks'] for c in week if c['date'] == TODAY)
        self.assertEqual(cell['state'], 'pending')
        session = self.client.session
        session['corrections'] = [dict(base, id=102, status='Rejected')]
        session.save()
        response = self.client.get('/me/attendance/')
        cells = [c for week in response.context['weeks'] for c in week if c['in_month']]
        self.assertEqual(next(c for c in cells if c['date'] == TODAY)['state'], 'rejected')
        self.assertTrue(all(c['state'] == 'future' and not c['start'] for c in cells if c['date'] > TODAY))
