"""Regression tests for sequential In/Out turns inside Attendance Detail."""
from datetime import datetime, time, timedelta
import hashlib
from io import BytesIO
from pathlib import Path
import tempfile

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from host.media import detection_digest, store_image
from attendance.models import Attendance, Employee, EmployeeActivity, Event, LocalAdmin
from .selectors import LOCAL_TZ, canonical_attendance, employee_day_sessions


class AttendanceDetailSessionsTests(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.media = Path(temporary.name) / 'private'
        override = override_settings(PRIVATE_MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

        today = timezone.localdate(timezone=LOCAL_TZ)
        self.day = today - timedelta(days=today.weekday() + 7)
        self.manager = self._make_employee('manager', role='manager')
        self.worker = self._make_employee('worker')
        self.other = self._make_employee('other')

        buf = BytesIO()
        Image.new('RGB', (160, 120), (30, 110, 80)).save(buf, 'JPEG')
        self.jpeg = buf.getvalue()
        self.jpeg_hash = hashlib.sha256(self.jpeg).hexdigest()
        self.client.force_login(self.manager.manager_account.user)

    def _make_employee(self, employee_id, role='employee'):
        user = get_user_model().objects.create_user(employee_id)
        employee = Employee.objects.create(employee_id=employee_id, name=employee_id.title(), role=role,
                                           user=user if role == 'employee' else None)
        if role == 'manager':
            LocalAdmin.objects.create(user=user, legacy_employee=employee)
        EmployeeActivity.objects.create(
            employee=employee,
            valid_from=datetime.combine(self.day - timedelta(days=30), time.min, LOCAL_TZ),
        )
        return employee

    def _make_event(self, event_id, employee, clock_time, result='recognized'):
        detected_at = datetime.combine(self.day, clock_time, LOCAL_TZ)
        key = f'images/{detection_digest(event_id)}.jpg'
        store_image(self.media, key, self.jpeg)
        return Event.objects.create(
            event_id=event_id,
            device_id='test-edge',
            employee_id=employee.employee_id if employee else '',
            employee_name=employee.name if employee else '',
            result=result,
            source='edge',
            similarity=0.92 if result == 'recognized' else 0.35,
            gallery_revision='a' * 64,
            detected_at=detected_at,
            payload='{}',
            identity=employee,
            schema_version=2,
            content_hash='b' * 64,
            image_hash=self.jpeg_hash,
            image_key=key,
            image_expires_at=timezone.now() + timedelta(days=29),
        )

    def test_employee_day_sessions_pairs_turns_and_renders_inside_attendance_detail(self):
        self._make_event('w-1', self.worker, time(8, 30, 0))
        self._make_event('w-2', self.worker, time(12, 0, 0))
        self._make_event('w-3', self.worker, time(13, 15, 0))
        omitted = self._make_event('w-excluded', self.worker, time(10, 30, 0))
        omitted.attendance_exclusion = 'inactive_employee'
        omitted.save(update_fields=['attendance_exclusion'])
        self._make_event('u-1', None, time(10, 0, 0), result='unknown')
        self._make_event('o-1', self.other, time(9, 0, 0))

        rows = employee_day_sessions(self.worker, self.day)
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]['turn'], rows[0]['check_in'], rows[0]['check_out'], rows[0]['open']),
                         (1, '08:30:00', '12:00:00', False))
        self.assertEqual((rows[1]['turn'], rows[1]['check_in'], rows[1]['check_out'], rows[1]['open']),
                         (2, '13:15:00', '', True))

        url = f'/manager/attendance/worker/{self.day.isoformat()}/'
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Chi tiết lượt vào / ra trong ngày')
        self.assertContains(response, 'Lượt 1')
        self.assertContains(response, 'Lượt 2')
        self.assertContains(response, '08:30:00')
        self.assertContains(response, '12:00:00')
        self.assertContains(response, '13:15:00')
        self.assertContains(response, 'Chưa ra')
        self.assertContains(response, '/manager/detections/w-1/image/')
        self.assertContains(response, '/manager/detections/w-2/image/')
        self.assertContains(response, '/manager/detections/w-3/image/')
        self.assertNotContains(response, '09:00:00')

        employee_client = Client()
        employee_client.force_login(self.worker.user)
        self.assertEqual(employee_client.get(url).status_code, 403)

    def test_canonical_attendance_sums_completed_turn_durations_for_work_hours(self):
        # Turn 1: 08:30 -> 12:00 (3h30m = 12600s), Turn 2: 13:15 -> 15:00 (1h45m = 6300s), Turn 3: 15:30 (open)
        self._make_event('w-1', self.worker, time(8, 30, 0))
        self._make_event('w-2', self.worker, time(12, 0, 0))
        self._make_event('w-3', self.worker, time(13, 15, 0))
        self._make_event('w-4', self.worker, time(15, 0, 0))
        self._make_event('w-5', self.worker, time(15, 30, 0))
        self._make_event('u-1', None, time(10, 0, 0), result='unknown')
        Attendance.objects.create(
            employee=self.worker,
            work_date=self.day,
            calculated_in=datetime.combine(self.day, time(8, 30, 0), LOCAL_TZ),
            calculated_out=datetime.combine(self.day, time(15, 30, 0), LOCAL_TZ),
            effective_in=datetime.combine(self.day, time(8, 30, 0), LOCAL_TZ),
            effective_out=datetime.combine(self.day, time(15, 30, 0), LOCAL_TZ),
            detection_count=5,
        )

        rows = canonical_attendance(
            {'from_date': self.day, 'to_date': self.day, 'employee_id': 'worker'},
            self.manager,
            manager=True,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['work_seconds'], 12600 + 6300)
        self.assertEqual(rows[0]['work_hours'], '5g 15p')
        self.assertTrue(rows[0]['has_open_turn'])
        self.assertEqual(rows[0]['completed_turns'], 2)

        list_resp = self.client.get(
            '/manager/attendance/',
            {'from': self.day.isoformat(), 'to': self.day.isoformat(), 'employee_id': 'worker'},
        )
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'Số giờ làm')
        self.assertContains(list_resp, '5g 15p')
        self.assertContains(list_resp, 'Chưa tính lượt cuối')

        detail_resp = self.client.get(f'/manager/attendance/worker/{self.day.isoformat()}/')
        self.assertContains(detail_resp, '3g 30p')
        self.assertContains(detail_resp, '1g 45p')
        self.assertContains(detail_resp, '5g 15p')
