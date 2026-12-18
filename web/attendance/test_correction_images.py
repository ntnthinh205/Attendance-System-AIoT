"""Regression tests for attendance capture images on the correction detail page."""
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
from .models import Employee, EmployeeActivity, Event, LocalAdmin
from .selectors import LOCAL_TZ
from .services import submit_correction


class CorrectionDetailImageTests(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.media = Path(temporary.name) / 'private'
        override = override_settings(PRIVATE_MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

        today = timezone.localdate(timezone=LOCAL_TZ)
        self.day = today - timedelta(days=today.weekday() + 7)
        self.start = datetime.combine(self.day, time(8, 30), LOCAL_TZ)
        self.end = datetime.combine(self.day, time(17, 30), LOCAL_TZ)
        self.manager = self._make_employee('manager', role='manager')
        self.worker = self._make_employee('worker')
        self.other = self._make_employee('other')

        buf = BytesIO()
        Image.new('RGB', (160, 120), (40, 90, 130)).save(buf, 'JPEG')
        self.jpeg = buf.getvalue()
        self.jpeg_hash = hashlib.sha256(self.jpeg).hexdigest()
        self.client.force_login(self.manager.manager_account.user)

    def _make_employee(self, employee_id, role='employee'):
        user = get_user_model().objects.create_user(employee_id)
        employee = Employee.objects.create(employee_id=employee_id, name=employee_id.title(), role=role,
                                           user=user if role == 'employee' else None)
        if role == 'manager':
            LocalAdmin.objects.create(user=user, legacy_employee=employee)
        EmployeeActivity.objects.create(employee=employee, valid_from=self.start - timedelta(days=30))
        return employee

    def _make_detection(self, event_id, employee, detected_at, expires_at=None, with_image=True):
        key = ''
        image_hash = ''
        image_expires_at = None
        image_deleted_at = None
        if with_image:
            image_hash = self.jpeg_hash
            image_expires_at = expires_at or (timezone.now() + timedelta(days=29))
            key = f'images/{detection_digest(event_id)}.jpg'
            store_image(self.media, key, self.jpeg)
        return Event.objects.create(
            event_id=event_id,
            device_id='test-edge',
            employee_id=employee.employee_id,
            employee_name=employee.name,
            result='recognized',
            source='edge',
            similarity=0.93,
            gallery_revision='a' * 64,
            detected_at=detected_at,
            payload='{}',
            identity=employee,
            schema_version=2 if with_image else 1,
            content_hash='b' * 64 if with_image else '',
            image_hash=image_hash,
            image_key=key,
            image_expires_at=image_expires_at,
            image_deleted_at=image_deleted_at,
        )

    def test_correction_detail_shows_requester_day_images_only_and_enforces_manager_auth(self):
        self._make_detection('worker-in', self.worker, self.start)
        self._make_detection('worker-out', self.worker, self.end)
        self._make_detection('other-in', self.other, self.start)
        prev_day = self.day - timedelta(days=1)
        prev_time = datetime.combine(prev_day, time(9, 0), LOCAL_TZ)
        self._make_detection('worker-prev', self.worker, prev_time)

        proposal = submit_correction(self.worker, self.day, self.start, self.end, 'Check capture photos')
        response = self.client.get(f'/manager/corrections/{proposal.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ảnh điểm danh trong ngày')
        self.assertContains(response, '<img src="/manager/detections/worker-in/image/"')
        self.assertContains(response, '<img src="/manager/detections/worker-out/image/"')
        self.assertContains(response, '08:30:00')
        self.assertContains(response, '17:30:00')
        self.assertNotContains(response, 'other-in')
        self.assertNotContains(response, 'worker-prev')

        img_response = self.client.get('/manager/detections/worker-in/image/')
        self.assertEqual(img_response.status_code, 200)
        self.assertEqual(img_response['Content-Type'], 'image/jpeg')

        employee_client = Client()
        employee_client.force_login(self.worker.user)
        self.assertEqual(employee_client.get(f'/manager/corrections/{proposal.pk}/').status_code, 403)
        self.assertEqual(employee_client.get('/manager/detections/worker-in/image/').status_code, 403)

    def test_correction_detail_handles_expired_missing_and_empty_detections(self):
        self._make_detection('worker-live', self.worker, self.start)
        self._make_detection(
            'worker-expired',
            self.worker,
            self.end,
            expires_at=timezone.now() - timedelta(seconds=5),
        )
        self._make_detection(
            'worker-noimg',
            self.worker,
            datetime.combine(self.day, time(12, 0), LOCAL_TZ),
            with_image=False,
        )

        proposal = submit_correction(self.worker, self.day, self.start, self.end, 'Verify edge cases')
        response = self.client.get(f'/manager/corrections/{proposal.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<img src="/manager/detections/worker-live/image/"')
        self.assertNotContains(response, '<img src="/manager/detections/worker-expired/image/"')
        self.assertContains(response, 'Ảnh đã hết hạn lưu trữ 30 ngày.')
        self.assertContains(response, 'Không có ảnh đính kèm.')

        prev_day = self.day - timedelta(days=1)
        prev_start = datetime.combine(prev_day, time(8, 30), LOCAL_TZ)
        prev_end = datetime.combine(prev_day, time(17, 30), LOCAL_TZ)
        empty_proposal = submit_correction(self.other, prev_day, prev_start, prev_end, 'No scan captured')
        empty_response = self.client.get(f'/manager/corrections/{empty_proposal.pk}/')
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(empty_response, 'Chưa có ảnh điểm danh')

    def test_correction_detail_highlights_requested_turn_and_lists_other_same_day_turns(self):
        self._make_detection('t1-in', self.worker, datetime.combine(self.day, time(8, 30), LOCAL_TZ))
        self._make_detection('t1-out', self.worker, datetime.combine(self.day, time(12, 0), LOCAL_TZ))
        self._make_detection('t2-in', self.worker, datetime.combine(self.day, time(13, 15), LOCAL_TZ))
        self._make_detection('t2-out', self.worker, datetime.combine(self.day, time(14, 45), LOCAL_TZ))

        proposal = submit_correction(
            self.worker,
            self.day,
            datetime.combine(self.day, time(13, 0), LOCAL_TZ),
            datetime.combine(self.day, time(15, 0), LOCAL_TZ),
            'Adjust afternoon turn',
        )
        response = self.client.get(f'/manager/corrections/{proposal.pk}/')
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn('Lượt liên quan đề nghị', body)
        self.assertIn('Lượt khác cùng ngày', body)
        self.assertLess(body.index('Lượt 2'), body.index('Lượt 1'))
