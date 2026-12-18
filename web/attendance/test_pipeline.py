"""Synthetic JPEG -> real isolated PostgreSQL -> authorized live website contracts."""
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, datetime, time, timedelta
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import tempfile
from time import monotonic, sleep
from unittest.mock import patch
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import connection, IntegrityError
from django.test import Client, TransactionTestCase, override_settings
from django.utils import timezone
from django.utils.html import escape
from fastapi.testclient import TestClient
import httpx
from PIL import Image
from psycopg.conninfo import make_conninfo
import psycopg

from host.api.app import create_app
from .identity import bootstrap_local_admin
from host.dev_tls import generate
from host.media import image_path
from .models import (Attendance, AuditHistory, Correction, DeviceManagerSession, Employee,
                     EmployeeActivity, Event, FaceTemplate, GallerySnapshot, LocalAdmin, ManagerOperation)
from .retention import expire_images
from .selectors import LOCAL_TZ
from .services import AttendanceConflict, decide_correction, direct_edit, submit_correction


def vector(index):
    values = [0.] * 512
    values[index] = 1.
    return values


class PipelineTests(TransactionTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.media = self.root / 'private'
        settings = override_settings(PRIVATE_MEDIA_ROOT=self.media)
        settings.enable()
        self.addCleanup(settings.disable)
        today = timezone.localdate(timezone=LOCAL_TZ)
        self.day = today - timedelta(days=today.weekday() + 7)
        self.start = datetime.combine(self.day, time(8, 30), LOCAL_TZ)
        self.end = datetime.combine(self.day, time(17, 30), LOCAL_TZ)
        self.manager = self.person('manager', 0, role='manager')
        self.worker = self.person('worker', 1)
        self.other = self.person('other', 2)
        params = connection.settings_dict
        self.dsn = make_conninfo(dbname=params['NAME'], user=params['USER'], password=params['PASSWORD'],
                                host=params['HOST'], port=params['PORT'] or '5432', **params['OPTIONS'])
        self.api = TestClient(create_app(self.root / 'unused.json', self.dsn, 'synthetic-device-secret',
                                        device_id='test-edge', media_root=self.media))
        self.api.__enter__()
        self.addCleanup(self.api.__exit__, None, None, None)
        self.headers = {'Authorization': 'Bearer synthetic-device-secret'}
        response = self.api.get('/v2/gallery', headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.revision = response.content[8:72].decode()
        self.assertTrue(GallerySnapshot.objects.filter(pk=self.revision).exists())
        image = BytesIO()
        Image.new('RGB', (320, 240), (80, 120, 160)).save(image, 'JPEG')
        self.jpeg = image.getvalue()
        self.client.force_login(self.manager.manager_account.user)
        self.filters = {'from': self.day.isoformat(), 'to': self.day.isoformat(), 'employee_id':'worker'}

    def person(self, identity, index, role='employee'):
        user = get_user_model().objects.create_user(identity)
        employee = Employee.objects.create(employee_id=identity, name=identity.title(), role=role,
                                           user=user if role == 'employee' else None)
        if role == 'manager':
            LocalAdmin.objects.create(user=user, legacy_employee=employee)
        active_from = self.start - timedelta(days=60)
        EmployeeActivity.objects.create(employee=employee, valid_from=active_from)
        FaceTemplate.objects.create(employee=employee, version=1, embedding=vector(index), created_at=active_from)
        return employee

    def metadata(self, **changes):
        payload = dict(detection_id='test-detection', device_id='test-edge', detected_at=self.start.isoformat(),
                       employee_id='worker', result='Recognized', score_type='similarity', score=.93,
                       gallery_revision=self.revision)
        payload.update(changes)
        return payload

    def send(self, metadata=None, image=None, headers=None):
        return self.api.post('/api/edge/detections', headers=self.headers if headers is None else headers,
                             data={'metadata': json.dumps(metadata or self.metadata(), separators=(',', ':'))},
                             files={'image': ('capture.jpg', self.jpeg if image is None else image, 'image/jpeg')})

    def post_manager(self, endpoint, data):
        return self.api.post('/v2/manager/' + endpoint, json=data, headers=self.headers)

    def login_manager(self):
        response = self.post_manager('challenge', {'device_id':'test-edge', 'purpose':'login'})
        self.assertEqual(response.status_code, 200, response.text)
        assertion = dict(device_id='test-edge', challenge=response.json()['challenge'], employee_id='manager',
                         employee_version=1, template_version=1, gallery_revision=self.revision)
        response = self.post_manager('authenticate', assertion)
        self.assertEqual(response.status_code, 200, response.text)
        return {'device_id':'test-edge', 'session_token':response.json()['session_token']}

    def manager_password_attempt(self, challenge, password, *, username='admin', origin='http://testclient'):
        return self.api.post('/v2/manager/password-authenticate', headers={'Origin':origin}, json={
            'device_id':'test-edge','challenge':challenge,'username':username,'password':password})

    def test_manager_account_login_uses_local_challenge_https_grant_and_device_session(self):
        password='Manager-password-test-940218!'
        bootstrap_local_admin(password)
        self.manager.manager_account.user.set_password(password)
        self.manager.manager_account.user.save(update_fields=['password'])
        challenge_response=self.post_manager('challenge', {'device_id':'test-edge','purpose':'login'})
        self.assertEqual(challenge_response.json()['expires_in'],120)
        challenge=challenge_response.json()['challenge']
        preflight=self.api.options('/v2/manager/password-authenticate', params={'device_id':'test-edge'}, headers={
            'Origin':'http://testclient','Access-Control-Request-Method':'POST',
            'Access-Control-Request-Headers':'content-type'})
        self.assertEqual(preflight.status_code,204)
        self.assertEqual(preflight.headers['Access-Control-Allow-Origin'],'http://testclient')
        self.assertEqual(self.manager_password_attempt(challenge,password,origin='http://attacker.invalid').status_code,403)
        self.assertEqual(self.manager_password_attempt(challenge,'wrong-password').status_code,401)
        authenticated=self.manager_password_attempt(challenge,password)
        self.assertEqual(authenticated.status_code,200,authenticated.text)
        self.assertEqual(set(authenticated.json()), {'grant','expires_in'})
        self.assertEqual(authenticated.json()['expires_in'],30)
        grant=authenticated.json()['grant']
        redeemed=self.post_manager('password-redeem', {'device_id':'test-edge','grant':grant})
        self.assertEqual(redeemed.status_code,200,redeemed.text)
        self.assertEqual(redeemed.json()['expires_in'],600)
        credentials={'device_id':'test-edge','session_token':redeemed.json()['session_token']}
        roster = self.post_manager('employees', credentials)
        self.assertEqual(roster.status_code, 200)
        self.assertEqual([employee['employee_id'] for employee in roster.json()['employees']], ['other', 'worker'])
        self.assertIsNone(self.manager.user_id)
        self.assertEqual(self.post_manager('password-redeem',{'device_id':'test-edge','grant':grant}).status_code,401)

    def test_legacy_manager_logs_in_from_manager_table_and_is_protected_from_employee_crud(self):
        password = 'Legacy-manager-secret-843791!'
        manager = self.manager.manager_account.user
        manager.set_password(password)
        manager.save(update_fields=['password'])
        challenge = self.post_manager('challenge', {'device_id': 'test-edge', 'purpose': 'login'}).json()['challenge']
        approved = self.manager_password_attempt(challenge, password, username=manager.username)
        self.assertEqual(approved.status_code, 200, approved.text)
        login = self.post_manager('password-redeem', {'device_id': 'test-edge', 'grant': approved.json()['grant']})
        credentials = dict(device_id='test-edge', session_token=login.json()['session_token'])
        direct_change = dict(credentials, operation_id='change-manager', action='update',
                             employee_id='manager', expected_version=1, name='Changed', role='employee')
        self.assertEqual(self.post_manager('change', direct_change).status_code, 409)
        self.assertEqual(self.post_manager('change', dict(direct_change, employee_id='worker',
                                                          role='manager')).status_code, 422)
        self.assertEqual(self.post_manager('challenge', dict(credentials, purpose='delete',
                         target_id='manager', target_version=1)).status_code, 409)
        self.assertEqual(Client().post('/login/', {'username': manager.username, 'password': password}).status_code, 302)

    def test_loopback_admin_password_challenge_is_bound_to_viewer_port(self):
        password = 'Loopback-admin-test-secret-724917!'
        bootstrap_local_admin(password)
        response = self.post_manager('challenge', {'device_id': 'test-edge', 'purpose': 'login',
                                                    'viewer_port': 8765})
        challenge = response.json()['challenge']
        origin = 'http://127.0.0.1:8765'
        cors = self.api.options('/v2/manager/password-authenticate', params={'device_id': 'test-edge'},
                               headers={'Origin': origin, 'Access-Control-Request-Method': 'POST'})
        self.assertEqual(cors.status_code, 204)
        self.assertEqual(cors.headers['Access-Control-Allow-Origin'], origin)
        for other in ('http://127.0.0.1:8766', 'http://testclient'):
            self.assertEqual(self.manager_password_attempt(challenge, password, origin=other).status_code, 403)
        self.assertEqual(self.manager_password_attempt(challenge, password, origin=origin).status_code, 200)

    def test_manager_password_login_locks_after_five_invalid_attempts(self):
        password='Manager-password-test-940218!'
        bootstrap_local_admin(password)
        challenge=self.post_manager('challenge', {'device_id':'test-edge','purpose':'login'}).json()['challenge']
        for attempt in range(4):
            response=self.manager_password_attempt(challenge,'wrong-password')
            self.assertEqual(response.status_code,401, f'attempt {attempt + 1}: {response.text}')
        response=self.manager_password_attempt(challenge,'wrong-password')
        self.assertEqual(response.status_code,429,response.text)
        challenge=self.post_manager('challenge', {'device_id':'test-edge','purpose':'login'}).json()['challenge']
        self.assertEqual(self.manager_password_attempt(challenge,password).status_code,429)

    def test_local_admin_deletion_reauthenticates_the_same_account_and_preserves_history(self):
        password = 'Manager-bootstrap-test-secret-734821!'
        admin = bootstrap_local_admin(password)
        bootstrap_local_admin(password, 'backup-admin')
        challenge = self.post_manager('challenge', {'device_id':'test-edge','purpose':'login'}).json()['challenge']
        grant = self.manager_password_attempt(challenge, password).json()['grant']
        login = self.post_manager('password-redeem', {'device_id':'test-edge','grant':grant})
        self.assertEqual(login.status_code, 200, login.text)
        credentials = {'device_id':'test-edge','session_token':login.json()['session_token']}
        self.assertFalse(Employee.objects.filter(user=admin.user).exists())
        roster = self.post_manager('employees', credentials).json()['employees']
        self.assertNotIn(admin.user.username, [person['username'] for person in roster])
        challenge = self.post_manager('challenge', dict(credentials, purpose='delete',
            target_id='worker', target_version=1)).json()['challenge']
        self.assertEqual(self.manager_password_attempt(challenge, password, username='backup-admin').status_code, 401)
        grant = self.manager_password_attempt(challenge, password).json()['grant']
        no_session = self.post_manager('password-redeem', {'device_id':'test-edge', 'grant':grant})
        self.assertEqual(no_session.status_code, 401, no_session.text)
        redeemed = self.post_manager('password-redeem', dict(credentials, grant=grant))
        self.assertEqual(redeemed.status_code, 200, redeemed.text)
        delete = dict(credentials, operation_id='admin-deletion', action='delete', employee_id='worker',
                      expected_version=1, confirmed=True, delete_proof=redeemed.json()['delete_proof'])
        response = self.post_manager('change', delete)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.post_manager('change', delete).json(), response.json())
        operation = ManagerOperation.objects.get(operation_id='admin-deletion')
        self.assertEqual(operation.admin_id, admin.pk)
        self.assertIsNone(operation.manager_id)

    def test_direct_roster_change_advances_generation_and_stale_detection_is_history_only(self):
        def generation():
            response = self.api.get('/v2/gallery/generation', headers=self.headers)
            self.assertEqual(response.status_code, 200, response.text)
            return int(response.text)

        before = generation()
        with psycopg.connect(self.dsn, autocommit=True) as listener:
            listener.execute('LISTEN attendance_roster_changed')
            Employee.objects.filter(pk=self.worker.pk).update(name='Updated')
            change = next(listener.notifies(timeout=1, stop_after=1), None)
        self.assertIsNotNone(change)
        self.assertEqual(int(change.payload), generation())
        self.assertGreater(generation(), before)
        before = generation()
        with psycopg.connect(self.dsn) as writer:
            writer.execute('UPDATE attendance_employee SET is_active=FALSE WHERE id=%s', [self.worker.pk])
        self.assertGreater(generation(), before)
        gallery = self.api.get('/v2/gallery', headers=self.headers)
        self.assertEqual(gallery.status_code, 200, gallery.text)
        self.assertNotIn('worker', GallerySnapshot.objects.get(pk=gallery.content[8:72].decode()).members)
        stale = self.metadata(detected_at=timezone.now().isoformat())
        response = self.send(stale)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()['attendance_exclusion'], 'inactive_employee')
        self.assertEqual(self.send(stale).json(), response.json())
        self.assertTrue(Event.objects.filter(pk=stale['detection_id'], attendance_exclusion='inactive_employee').exists())
        self.assertFalse(Attendance.objects.exists())
        self.assertEqual(self.send(self.metadata(detection_id='before-deactivation')).status_code, 201)
        self.assertEqual(Attendance.objects.get().detection_count, 1)

    def test_committed_sql_delete_notifies_edge_and_rebuilds_gallery(self):
        employee = Employee.objects.create(employee_id='temporary', name='Temporary')
        FaceTemplate.objects.create(employee=employee, version=1, embedding=vector(3),
                                    created_at=timezone.now())
        def gallery_members():
            response = self.api.get('/v2/gallery', headers=self.headers)
            self.assertEqual(response.status_code, 200, response.text)
            return GallerySnapshot.objects.get(pk=response.content[8:72].decode()).members

        self.assertIn(employee.employee_id, gallery_members())
        generation_url = '/v2/gallery/generation'
        before = int(self.api.get(generation_url, headers=self.headers).text)
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            with psycopg.connect(self.dsn) as writer:
                writer.execute('DELETE FROM attendance_employee WHERE id=%s', [self.worker.pk])
        self.assertEqual(int(self.api.get(generation_url, headers=self.headers).text), before)

        with psycopg.connect(self.dsn, autocommit=True) as listener:
            listener.execute('LISTEN attendance_roster_changed')
            with psycopg.connect(self.dsn) as writer:
                writer.execute('DELETE FROM attendance_facetemplate WHERE employee_id=%s', [employee.pk])
                writer.execute('DELETE FROM attendance_employee WHERE id=%s', [employee.pk])
            changes = list(listener.notifies(timeout=2, stop_after=2))
        self.assertEqual([int(change.payload) for change in changes], [before + 1, before + 2])
        self.assertEqual(int(self.api.get(generation_url, headers=self.headers).text), before + 2)
        self.assertNotIn(employee.employee_id, gallery_members())

    def test_complete_jpeg_commit_private_image_attendance_and_csv(self):
        response = self.send()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json(), {'detection_id':'test-detection','status':'committed'})
        event = Event.objects.get()
        self.assertEqual(event.schema_version, 2)
        self.assertEqual(event.identity_id, self.worker.pk)
        self.assertEqual(event.detected_at, self.start)
        self.assertEqual(image_path(self.media, event.image_key).read_bytes(), self.jpeg)
        self.assertEqual(event.image_hash, hashlib.sha256(self.jpeg).hexdigest())
        response = self.client.get('/manager/detections/', self.filters)
        self.assertContains(response, 'test-detection')
        self.assertContains(response, '/manager/detections/test-detection/image/')
        image = self.client.get('/manager/detections/test-detection/image/')
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.content, self.jpeg)
        self.assertIn('no-store', image['Cache-Control'])
        row, = self.client.get('/manager/attendance/', self.filters).context['page_obj']
        self.assertEqual((row['check_in'],row['check_out'],row['count']), ('08:30:00','08:30:00',1))
        rows = list(csv.reader(StringIO(self.client.get('/manager/attendance/export.csv', self.filters).content.decode())))
        self.assertEqual(rows[1][3:5], [row['check_in'],row['check_out']])
        self.assertEqual(rows[1][5], '; '.join(row['statuses']))

    def test_export_matches_filtered_effective_attendance(self):
        self.assertEqual(self.send().status_code, 201)
        for changes in [
            {'detection_id': 'checkout', 'detected_at': self.end.isoformat()},
            {'detection_id': 'next-day', 'detected_at': (self.start + timedelta(days=1)).isoformat()},
            {'detection_id': 'other-employee', 'employee_id': 'other'},
        ]:
            self.assertEqual(self.send(self.metadata(**changes)).status_code, 201)
        self.worker.name = 'Nguyễn Hà'
        self.worker.save(update_fields=['name'])
        record = Attendance.objects.get(employee=self.worker, work_date=self.day)
        direct_edit(self.manager, self.worker, self.day, self.start + timedelta(minutes=1),
                    self.end - timedelta(minutes=1), 'Hiệu chỉnh đã xác minh', record.version)

        page = self.client.get('/manager/attendance/', self.filters)
        self.assertContains(page, 'Nguyễn Hà')
        self.assertContains(page, 'Đi muộn')
        self.assertContains(page, 'Về sớm ước tính')
        self.assertContains(page, 'Đã hiệu chỉnh')
        url = '/manager/attendance/export.csv?' + urlencode(self.filters)
        self.assertContains(page, f'href="{escape(url)}"')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        rows = list(csv.reader(StringIO(response.content.decode('utf-8'))))
        self.assertEqual(rows, [
            ['Employee ID', 'Name', 'Date', 'Check-in', 'Check-out', 'Status'],
            ['worker', 'Nguyễn Hà', self.day.isoformat(), '08:31:00', '17:29:00', 'Đi muộn; Về sớm ước tính'],
        ])

    def test_export_link_keeps_default_date_range_across_month_change(self):
        last_day = (self.day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        filters = {'from': last_day.replace(day=1).isoformat(), 'to': last_day.isoformat(), 'employee_id': ''}
        url = '/manager/attendance/export.csv?' + urlencode(filters)
        with patch('attendance.forms.timezone.localdate', return_value=last_day):
            page = self.client.get('/manager/attendance/')
        self.assertContains(page, f'href="{escape(url)}"')
        with patch('attendance.forms.timezone.localdate', return_value=last_day + timedelta(days=1)):
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Disposition'],
                         f'attachment; filename="attendance-{filters["from"]}-{filters["to"]}.csv"')

    def test_concurrent_retry_and_content_conflicts_never_double_count(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(lambda _: self.send(), range(4)))
        self.assertEqual(sorted(response.status_code for response in responses), [200,200,200,201])
        self.assertEqual(Event.objects.count(), 1)
        self.assertEqual(Attendance.objects.get().detection_count, 1)
        original = Event.objects.get().content_hash
        self.assertEqual(self.send(self.metadata(score=.8)).status_code, 409)
        self.assertEqual(Event.objects.get().content_hash, original)
        self.assertEqual(Attendance.objects.get().detection_count, 1)

    def test_lost_ack_and_one_hundred_retries_preserve_one_event_and_jpeg(self):
        # Treat the first committed response as lost in transit.
        self.assertEqual(self.send().status_code, 201)
        for attempt in range(100):
            with self.subTest(attempt=attempt):
                result = self.send()
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json(), {'detection_id': 'test-detection', 'status': 'committed'})
        original_image = BytesIO()
        Image.new('RGB', (320, 240), (32, 64, 96)).save(original_image, 'JPEG')
        self.assertEqual(self.send(image=original_image.getvalue()).status_code, 409)
        invalid = self.send(self.metadata(detection_id='invalid', detected_at='invalid'))
        self.assertEqual(invalid.status_code, 400)
        self.assertNotIn('detection_id', invalid.json())
        event = Event.objects.get()
        path = image_path(self.media, event.image_key)
        self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertEqual(path.read_bytes(), self.jpeg)
        self.assertEqual(Attendance.objects.get().detection_count, 1)

    def test_out_of_order_utc_dates_and_late_events_preserve_corrections(self):
        first = datetime.combine(self.day, time(0,30), LOCAL_TZ)
        self.assertEqual(self.send(self.metadata(detected_at=self.end.isoformat())).status_code, 201)
        self.assertEqual(self.send(self.metadata(detection_id='earlier', detected_at=first.isoformat())).status_code, 201)
        record = Attendance.objects.get()
        self.assertEqual((record.work_date,record.calculated_in,record.calculated_out), (self.day,first,self.end))
        direct_edit(self.manager,self.worker,self.day,self.start,self.end,'Verified work hours',record.version)
        earlier = datetime.combine(self.day,time(0,1),LOCAL_TZ)
        self.assertEqual(self.send(self.metadata(detection_id='late',detected_at=earlier.isoformat())).status_code, 201)
        record.refresh_from_db()
        self.assertEqual(record.calculated_in, earlier)
        self.assertEqual(record.effective_in,self.start)
        self.assertTrue(record.is_corrected)
        self.assertEqual(record.detection_count,3)
        self.assertEqual(AuditHistory.objects.count(),1)
        self.assertEqual(Event.objects.count(),3)

    def test_attendance_uses_capture_day_and_shift_boundaries(self):
        sunday = self.day - timedelta(days=1)
        tuesday = self.day + timedelta(days=1)
        wednesday = self.day + timedelta(days=2)
        thursday = self.day + timedelta(days=3)
        saturday = self.day + timedelta(days=5)
        captures = [
            ('after-midnight', self.day, time(0, 1)),
            ('before-midnight', sunday, time(23, 59)),
            ('shift-end', tuesday, time(17, 30)),
            ('shift-start', tuesday, time(8, 30)),
            ('single', wednesday, time(9, 1)),
        ]
        for event_id, day, hour in captures:
            timestamp = datetime.combine(day, hour, LOCAL_TZ).astimezone(UTC)
            self.assertEqual(self.send(self.metadata(detection_id=event_id, detected_at=timestamp.isoformat())).status_code,
                             201)
        unknown = self.metadata(detection_id='unknown-later', employee_id=None, result='Unknown',
                                detected_at=datetime.combine(wednesday, time(18), LOCAL_TZ).isoformat())
        self.assertEqual(self.send(unknown).status_code, 201)
        self.assertEqual(Attendance.objects.count(), 4)

        filters = dict(self.filters, **{'from': sunday.isoformat(), 'to': saturday.isoformat()})
        with patch('attendance.selectors.timezone.now', return_value=datetime.combine(saturday, time(18), LOCAL_TZ)):
            page = self.client.get('/manager/attendance/', filters)
        self.assertContains(page, 'Giờ ra ước tính')
        self.assertContains(page, 'Một lần ghi nhận')
        rows = {row['date']: row for row in page.context['page_obj']}
        self.assertEqual((rows[sunday]['check_in'], rows[sunday]['check_out']), ('23:59:00', '23:59:00'))
        self.assertEqual((rows[self.day]['check_in'], rows[self.day]['check_out']), ('00:01:00', '00:01:00'))
        self.assertEqual((rows[tuesday]['check_in'], rows[tuesday]['check_out']), ('08:30:00', '17:30:00'))
        self.assertEqual(rows[tuesday]['statuses'], ['Đúng giờ'])
        self.assertEqual((rows[wednesday]['check_in'], rows[wednesday]['check_out']), ('09:01:00', '09:01:00'))
        self.assertTrue(rows[wednesday]['single'])
        self.assertEqual(rows[wednesday]['statuses'], ['Đi muộn', 'Về sớm ước tính'])
        self.assertEqual(rows[thursday]['statuses'], ['Vắng mặt'])
        self.assertEqual(rows[saturday]['statuses'], ['Không phải ngày làm việc'])

        with patch('attendance.selectors.timezone.now', return_value=datetime.combine(thursday, time(17, 29), LOCAL_TZ)):
            thursday_page = self.client.get('/manager/attendance/', dict(filters, **{'to': thursday.isoformat()}))
        thursday_row = next(row for row in thursday_page.context['page_obj'] if row['date'] == thursday)
        self.assertEqual(thursday_row['statuses'], ['Chưa ghi nhận'])

    def test_unknown_device_auth_invalid_metadata_and_bad_images(self):
        self.assertEqual(self.send(headers={}).status_code,401)
        self.assertEqual(self.send(self.metadata(device_id='other-edge')).status_code,403)
        self.assertEqual(self.send(self.metadata(gallery_revision='0'*64)).status_code,400)
        self.assertEqual(self.send(self.metadata(detected_at=(timezone.now()+timedelta(days=1)).isoformat())).status_code,400)
        self.assertEqual(self.send(self.metadata(employee_id=None)).status_code,400)
        self.assertEqual(self.send(image=b'not a JPEG').status_code,415)
        self.assertEqual(self.send(image=b'x'*32769).status_code,413)
        large=self.metadata(detection_id='x'*96,employee_id='y'*63,device_id='z'*63)
        large['extra']='x'*512
        self.assertEqual(self.send(large).status_code,400)
        self.assertEqual(Event.objects.count(),0)
        response=self.send(self.metadata(employee_id=None,result='Unknown'))
        self.assertEqual(response.status_code,201,response.text)
        self.assertIsNone(Event.objects.get().identity_id)
        self.assertFalse(Attendance.objects.exists())
        self.assertContains(self.client.get('/manager/detections/', {'from':self.day.isoformat(),'to':self.day.isoformat()}),'Không xác định')

    def test_disk_and_database_failures_never_acknowledge_or_aggregate(self):
        with patch('host.api.detections.psycopg.connect',side_effect=psycopg.OperationalError('synthetic outage')):
            response=self.send()
        self.assertEqual(response.status_code,503)
        self.assertNotIn('detection_id',response.json())
        journal = self.media / 'edge-receipts.jsonl'
        entry = json.loads(journal.read_text())
        self.assertEqual(entry['detection_id'], 'test-detection')
        self.assertEqual(set(entry), {'received_at', *self.metadata()})
        self.assertEqual(journal.stat().st_mode & 0o777, 0o600)
        with psycopg.connect(self.dsn) as blocker:
            blocker.execute('SELECT id FROM attendance_employee WHERE id=%s FOR UPDATE', [self.worker.pk])
            started = monotonic()
            timed_out = self.send()
            self.assertLess(monotonic() - started, 8)
        self.assertEqual(timed_out.status_code, 504)
        self.assertEqual(timed_out.json()['error']['code'], 'storage_timeout')
        with patch('host.api.detections.store_image',side_effect=OSError('synthetic disk failure')):
            self.assertEqual(self.send().status_code,503)
        self.assertFalse(Event.objects.exists())
        self.assertFalse(Attendance.objects.exists())
        self.assertEqual(self.send().status_code,201)

    def test_employee_self_scope_staff_flag_and_private_image_permissions(self):
        self.assertEqual(self.send().status_code,201)
        worker_client=Client()
        worker_client.force_login(self.worker.user)
        own=worker_client.get('/me/attendance/', {'from':self.day.isoformat(),'to':self.day.isoformat()})
        self.assertContains(own,'Worker')
        self.assertNotContains(own,'Other')
        self.assertEqual(worker_client.get('/me/attendance/',dict(self.filters,employee_id='other')).status_code,403)
        for path in ['/manager/detections/','/manager/attendance/export.csv','/manager/detections/test-detection/image/']:
            self.assertEqual(worker_client.get(path).status_code,403)
        unlinked=get_user_model().objects.create_user('staff-only',is_staff=True,is_superuser=True)
        worker_client.force_login(unlinked)
        self.assertEqual(worker_client.get('/manager/').status_code,403)
        anonymous=Client(enforce_csrf_checks=True)
        self.assertEqual(anonymous.get('/manager/detections/test-detection/image/').status_code,302)
        self.assertEqual(anonymous.post('/login/',{'username':'manager','password':'unknown'}).status_code,403)

    def test_image_expiry_keeps_metadata_and_late_upload_does_not_extend_retention(self):
        self.assertEqual(self.send().status_code,201)
        event=Event.objects.get()
        original_hash=event.content_hash
        path=image_path(self.media,event.image_key)
        Event.objects.update(image_expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.client.get('/manager/detections/test-detection/image/').status_code,410)
        self.assertEqual(expire_images(),1)
        event.refresh_from_db()
        self.assertFalse(path.exists())
        self.assertEqual(event.image_key,'')
        self.assertIsNotNone(event.image_deleted_at)
        self.assertEqual(event.content_hash,original_hash)
        self.assertTrue(Attendance.objects.exists())
        self.assertEqual(self.send().status_code,200)
        self.assertFalse(path.exists())
        old=self.start-timedelta(days=31)
        response=self.send(self.metadata(detection_id='expired-upload',detected_at=old.isoformat()))
        self.assertEqual(response.status_code,201,response.text)
        expired=Event.objects.get(pk='expired-upload')
        self.assertEqual(expired.image_expires_at,old+timedelta(days=30))
        self.assertEqual(expired.image_key,'')

    def test_retention_watch_drops_jpeg_at_capture_deadline_after_upload_notification(self):
        self.assertEqual(self.send().status_code, 201)
        retained = Event.objects.get()
        retained_path = image_path(self.media, retained.image_key)
        old_mtime = (timezone.now() - timedelta(days=2)).timestamp()
        os.utime(retained_path, (old_mtime, old_mtime))
        orphan_path = retained_path.with_name('a' * 64 + '.jpg')
        orphan_path.write_bytes(self.jpeg)
        os.utime(orphan_path, (old_mtime, old_mtime))

        listener_name = 'attendance-retention-test'
        worker_env = dict(os.environ, DATABASE_URL=make_conninfo(self.dsn, application_name=listener_name),
                          DJANGO_SECRET_KEY='synthetic-retention-test', PRIVATE_MEDIA_ROOT=str(self.media))
        worker = subprocess.Popen([sys.executable, 'manage.py', 'expire_images', '--watch',
                                   '--settings=config.settings'], cwd=Path(__file__).resolve().parents[1],
                                  env=worker_env, stderr=subprocess.PIPE)
        try:
            ready_by = monotonic() + 10
            while monotonic() < ready_by and worker.poll() is None:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1 FROM pg_stat_activity WHERE application_name=%s AND state='idle' "
                                   "AND query='LISTEN attendance_image_deadlines'", [listener_name])
                    if cursor.fetchone():
                        break
                sleep(.05)
            else:
                self.fail('Retention watcher did not start listening')

            deadline = timezone.now() + timedelta(seconds=5)
            capture = deadline - timedelta(days=30)
            metadata = self.metadata(detection_id='near-expiry', detected_at=capture.isoformat())
            self.assertEqual(self.send(metadata).status_code, 201)
            expiring = Event.objects.get(pk='near-expiry')
            self.assertEqual(expiring.image_expires_at, deadline)
            expiring_path = image_path(self.media, expiring.image_key)
            image_url = '/manager/detections/near-expiry/image/'
            self.assertEqual(self.client.get(image_url).content, self.jpeg)

            deleted_by = monotonic() + 12
            while monotonic() < deleted_by and worker.poll() is None:
                updated = Event.objects.get(pk='near-expiry')
                if updated.image_deleted_at is not None:
                    break
                sleep(.05)
            else:
                self.fail('Retention watcher did not delete the image after the upload notification')
            self.assertGreaterEqual(updated.image_deleted_at, deadline)
            self.assertEqual(updated.image_key, '')
            self.assertEqual(updated.content_hash, expiring.content_hash)
            self.assertEqual(updated.detected_at, capture)
            self.assertFalse(expiring_path.exists())
            self.assertFalse(orphan_path.exists())
            self.assertEqual(retained_path.read_bytes(), self.jpeg)
            self.assertEqual(self.client.get(image_url).status_code, 410)
            self.assertEqual(self.send(metadata).status_code, 200)
            self.assertFalse(expiring_path.exists())
        finally:
            worker.terminate()
            worker.communicate(timeout=5)

    def start_https(self, module, tls, *arguments):
        environment = dict(os.environ, DATABASE_URL=self.dsn, DJANGO_SECRET_KEY='synthetic-https-test',
                           DJANGO_SETTINGS_MODULE='config.settings', DJANGO_ALLOWED_HOSTS='127.0.0.1',
                           DJANGO_DEBUG='0', PRIVATE_MEDIA_ROOT=str(self.media), EDGE_DEVICE_ID='test-edge',
                           TLS_CERT_FILE=str(tls / 'server.crt'), TLS_KEY_FILE=str(tls / 'server.key'))
        with tempfile.TemporaryFile() as log:
            worker = subprocess.Popen([sys.executable, '-m', module, '--host', '127.0.0.1', '--port', '0', *arguments],
                                      cwd=Path(__file__).resolve().parents[2], env=environment, stderr=log)
            self.addCleanup(worker.wait, timeout=5)
            self.addCleanup(worker.terminate)
            ready_by = monotonic() + 10
            while monotonic() < ready_by and worker.poll() is None:
                match = re.search(rb'Uvicorn running on https://127\.0\.0\.1:(\d+)', os.pread(log.fileno(), 8192, 0))
                if match:
                    return int(match[1])
                sleep(.05)
        self.fail(f'{module} did not start a loopback HTTPS listener')

    def test_https_password_change_verifies_current_password_and_keeps_only_current_session(self):
        tls = generate(self.root / 'tls', ['127.0.0.1'])
        trust = ssl.create_default_context(cafile=str(tls / 'ca.crt'))
        config = self.root / 'device.json'
        config.write_text(json.dumps({'api_token': 'synthetic-device-secret', 'device_id': 'test-edge'}))
        api_port = self.start_https('host.api', tls, '--config', str(config), '--database', str(self.root / 'unused.json'))
        web_port = self.start_https('host.web', tls)
        origin = f'https://127.0.0.1:{web_port}'
        for port in (api_port, web_port):
            with socket.create_connection(('127.0.0.1', port), timeout=3) as raw:
                with self.assertRaises(ssl.SSLCertVerificationError):
                    ssl.create_default_context().wrap_socket(raw, server_hostname='127.0.0.1')
            with socket.create_connection(('127.0.0.1', port), timeout=3) as raw:
                with self.assertRaises(ssl.SSLCertVerificationError):
                    trust.wrap_socket(raw, server_hostname='wrong-host.invalid')
        with httpx.Client(base_url=f'https://127.0.0.1:{api_port}', verify=trust, trust_env=False) as api:
            self.assertEqual(api.get('/health').json()['storage'], 'postgresql')
            self.assertEqual(api.get('/v2/gallery').status_code, 401)
            self.assertEqual(api.get('/v2/gallery', headers=self.headers).status_code, 200)

        old_password = 'Synthetic-before-change-897123!'
        new_password = 'Synthetic-after-change-571293!'
        user = self.worker.user
        user.set_password(old_password)
        user.save(update_fields=['password'])

        with (httpx.Client(base_url=origin, verify=trust, trust_env=False) as employee,
              httpx.Client(base_url=origin, verify=trust, trust_env=False) as prior_session):
            for session in (employee, prior_session):
                login = session.get('/login/')
                self.assertEqual(login.status_code, 200)
                self.assertIn('secure', login.headers['set-cookie'].lower())
                response = session.post('/login/', data={
                    'username': user.username, 'password': old_password,
                    'csrfmiddlewaretoken': session.cookies['csrftoken'],
                }, headers={'Origin': origin})
                self.assertEqual(response.status_code, 302)
                self.assertTrue(next(cookie.secure for cookie in session.cookies.jar if cookie.name == 'sessionid'))

            path = '/password/change/'
            self.assertEqual(employee.get(path).status_code, 200)
            form = {'old_password': old_password, 'new_password1': new_password, 'new_password2': new_password,
                    'csrfmiddlewaretoken': employee.cookies['csrftoken']}
            wrong_password = employee.post(path, data=dict(form, old_password='incorrect'), headers={'Origin': origin})
            self.assertEqual(wrong_password.status_code, 200)
            user.refresh_from_db()
            self.assertTrue(user.check_password(old_password))
            self.assertEqual(employee.post(path, data=form, headers={'Origin': origin}).status_code, 303)
            self.assertEqual(employee.get('/me/attendance/').status_code, 200)
            self.assertEqual(employee.get('/manager/attendance/').status_code, 403)
            self.assertEqual(prior_session.get('/me/attendance/').status_code, 302)
        user.refresh_from_db()
        self.assertNotEqual(user.password, new_password)
        self.assertTrue(user.check_password(new_password))
        self.assertFalse(user.check_password(old_password))

    def test_correction_approval_rejection_and_audit_rollback_are_atomic(self):
        self.assertEqual(self.send().status_code,201)
        record=Attendance.objects.get()
        correction=submit_correction(self.worker,self.day,self.start,self.end,'Missed final observation')
        with self.assertRaises(AttendanceConflict):
            submit_correction(self.worker,self.day,self.start,self.end,'Duplicate')
        with self.assertRaises(PermissionDenied):
            decide_correction(self.other,correction.pk,'approve',record.version)
        with patch('attendance.services.AuditHistory.objects.create',side_effect=IntegrityError('synthetic audit failure')):
            with self.assertRaises(IntegrityError):
                decide_correction(self.manager,correction.pk,'approve',record.version)
        correction.refresh_from_db(); record.refresh_from_db()
        self.assertEqual(correction.status,'pending')
        self.assertFalse(record.is_corrected)
        self.assertFalse(AuditHistory.objects.exists())
        decide_correction(self.manager,correction.pk,'approve',record.version)
        correction.refresh_from_db(); record.refresh_from_db()
        self.assertEqual(correction.status,'approved')
        self.assertEqual(record.effective_out,self.end)
        self.assertEqual(AuditHistory.objects.get().correction_id,correction.pk)
        with self.assertRaises(AttendanceConflict):
            decide_correction(self.manager,correction.pk,'reject',None,reason='Too late')
        next_day=self.day+timedelta(days=1)
        proposal=submit_correction(self.worker,next_day,self.start+timedelta(days=1),self.end+timedelta(days=1),'Missing day')
        decide_correction(self.manager,proposal.pk,'reject',None,reason='Insufficient evidence')
        self.assertFalse(Attendance.objects.filter(work_date=next_day).exists())
        self.assertEqual(AuditHistory.objects.count(),1)

    def test_manager_challenges_expiry_and_current_domain_authority(self):
        credentials=self.login_manager()
        response=self.post_manager('employees',credentials)
        self.assertEqual(response.status_code,200)
        self.assertEqual(len(response.json()['employees']),2)
        self.assertNotIn('embedding',response.text)
        DeviceManagerSession.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.post_manager('employees',credentials).status_code,401)
        credentials=self.login_manager()
        Employee.objects.filter(pk=self.manager.pk).update(role='employee')
        self.assertEqual(self.post_manager('employees',credentials).status_code,403)
        self.assertEqual(self.post_manager('challenge',{'device_id':'wrong-device','purpose':'login'}).status_code,403)

    def test_twenty_manager_actions_keep_complete_audit_and_original_detections(self):
        for offset in range(5):
            with self.subTest(day=offset):
                delta = timedelta(days=offset)
                day, start, end = self.day + delta, self.start + delta, self.end + delta
                event_id = f'audit-sample-{offset}'
                self.assertEqual(self.send(self.metadata(detection_id=event_id, detected_at=start.isoformat())).status_code, 201)
                event = Event.objects.values().get(pk=event_id)
                attendance = Attendance.objects.get(work_date=day)
                proposal = submit_correction(self.worker, day, start, end, 'Synthetic approved times')
                approve = {'action': 'approve', 'expected_version': attendance.version}
                path = f'/manager/corrections/{proposal.pk}/decision/'

                with patch('attendance.services.AuditHistory.objects.create',
                           side_effect=IntegrityError('synthetic audit failure')):
                    with self.assertRaises(IntegrityError):
                        self.client.post(path, approve)
                proposal.refresh_from_db()
                attendance.refresh_from_db()
                self.assertEqual(proposal.status, Correction.Status.PENDING)
                self.assertEqual(attendance.effective_out, start)
                self.assertFalse(attendance.audit.exists())

                self.assertEqual(self.client.post(path, approve).status_code, 303)
                approval = attendance.audit.get()
                self.assertEqual((approval.source, approval.correction_id),
                                 ('correction_approval', proposal.pk))
                self.assertEqual(datetime.fromisoformat(approval.old_value['effective_out']), start)
                self.assertEqual(datetime.fromisoformat(approval.new_value['effective_out']), end)
                self.assertEqual(approval.reason, proposal.reason)

                attendance.refresh_from_db()
                revised_end = end + timedelta(minutes=15)
                edit_reason = 'Synthetic direct edit'
                response = self.client.post(f'/manager/attendance/worker/{day.isoformat()}/edit/', {
                    'effective_in': start.strftime('%H:%M:%S'), 'effective_out': revised_end.strftime('%H:%M:%S'),
                    'expected_version': attendance.version, 'reason': edit_reason,
                })
                self.assertEqual(response.status_code, 303)
                edit = attendance.audit.get(source='direct_edit')
                self.assertEqual(datetime.fromisoformat(edit.old_value['effective_out']), end)
                self.assertEqual(datetime.fromisoformat(edit.new_value['effective_out']), revised_end)
                self.assertEqual(edit.reason, edit_reason)
                for audit in (approval, edit):
                    self.assertEqual(audit.manager_id, self.manager.pk)
                    self.assertTrue(timezone.is_aware(audit.edited_at))

                rejected = submit_correction(self.worker, day, start, end, 'Synthetic rejected times')
                response = self.client.post(f'/manager/corrections/{rejected.pk}/decision/', {
                    'action': 'reject', 'decision_reason': 'Insufficient evidence',
                })
                self.assertEqual(response.status_code, 303)
                rejected.refresh_from_db()
                self.assertEqual(rejected.status, Correction.Status.REJECTED)
                attendance.refresh_from_db()
                self.assertEqual(attendance.effective_out, revised_end)
                self.assertEqual(attendance.audit.count(), 2)

                self.assertEqual(self.send(self.metadata(detection_id=event_id + '-late',
                    detected_at=(revised_end + timedelta(minutes=15)).isoformat())).status_code, 201)
                attendance.refresh_from_db()
                self.assertGreater(attendance.calculated_out, revised_end)
                self.assertEqual(attendance.effective_out, revised_end)
                self.assertEqual(Event.objects.values().get(pk=event_id), event)
        self.assertEqual(AuditHistory.objects.count(), 10)

    def test_custom_model_requires_a_complete_gallery_and_fresh_manager_face(self):
        model = 'custom_' + 'a' * 24
        legacy_session = self.login_manager()
        app = create_app(self.root / 'unused.json', self.dsn, 'synthetic-device-secret',
                         device_id='test-edge', media_root=self.media, model=model)
        with TestClient(app) as custom:
            self.assertEqual(custom.get('/v2/gallery', headers=self.headers).status_code, 503)
            self.assertEqual(custom.post('/v2/manager/employees', json=legacy_session,
                                         headers=self.headers).status_code, 401)
            self.assertEqual(custom.post('/v2/manager/password-redeem',
                                         json={'device_id': 'test-edge', 'grant': 'a' * 43},
                                         headers=self.headers).status_code, 401)
            for employee, index in ((self.manager, 4), (self.worker, 5), (self.other, 6)):
                employee.templates.filter(is_active=True).update(is_active=False)
                FaceTemplate.objects.create(employee=employee, version=2, model=model, embedding=vector(index),
                                            created_at=timezone.now())
            self.assertEqual(FaceTemplate.objects.filter(model='MBF_S8_V1', is_active=False).count(), 3)
            gallery = custom.get('/v2/gallery', headers=self.headers)
            self.assertEqual(gallery.status_code, 200)
            self.assertTrue(gallery.content.endswith(model.encode() + b'\0'))
            challenge = custom.post('/v2/manager/challenge', headers=self.headers,
                                    json={'device_id': 'test-edge', 'purpose': 'login'}).json()['challenge']
            assertion = dict(device_id='test-edge', challenge=challenge, employee_id='manager',
                             employee_version=1, template_version=2)
            response = custom.post('/v2/manager/authenticate', headers=self.headers,
                                   json=dict(assertion, gallery_revision=self.revision))
            self.assertEqual(response.status_code, 403)
            response = custom.post('/v2/manager/authenticate', headers=self.headers,
                                   json=dict(assertion, gallery_revision=gallery.content[8:72].decode()))
            self.assertEqual(response.status_code, 200, response.text)
            credentials = dict(device_id='test-edge', session_token=response.json()['session_token'])
            self.assertEqual(custom.post('/v2/manager/employees', headers=self.headers,
                                         json=credentials).status_code, 200)

    def test_manager_create_update_duplicate_face_and_retry_transactions(self):
        credentials=self.login_manager()
        change=dict(credentials,operation_id='create-one',action='create',employee_id='new-worker',expected_version=0,
                    name='New Worker',role='employee',model='MBF_S8_V1',embedding=vector(3),username='new-worker',
                    password='Synthetic-secure-value-839164!')
        self.assertEqual(self.post_manager('change',dict(change,name='😀'*80)).status_code,422)
        self.assertFalse(Employee.objects.filter(employee_id='new-worker').exists())
        response=self.post_manager('change',change)
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()
        self.assertEqual(result['status'],'committed')
        self.assertFalse(result['cache_applied'])
        self.assertTrue(GallerySnapshot.objects.filter(pk=result['gallery_revision']).exists())
        created=Employee.objects.get(employee_id='new-worker')
        self.assertTrue(created.user.check_password(change['password']))
        self.assertFalse(created.user.is_staff)
        self.assertEqual(self.post_manager('change',change).json(),result)
        self.assertEqual(ManagerOperation.objects.count(),1)
        self.assertEqual(self.post_manager('change',dict(change,name='Changed')).status_code,409)
        duplicate = self.post_manager('change', dict(change, operation_id='create-duplicate',
                                                    employee_id='unused-id', embedding=vector(4)))
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()['code'], 'duplicate_username')
        self.assertFalse(Employee.objects.filter(employee_id='unused-id').exists())
        duplicate = self.post_manager('change', dict(change, operation_id='duplicate-face',
                                                    employee_id='unused-id', username='unused-user', embedding=vector(1)))
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()['code'], 'duplicate_face')
        update=dict(credentials,operation_id='update-one',action='update',employee_id='new-worker',expected_version=1,
                    name='Updated Worker',role='employee')
        template = created.templates.values().get()
        self.assertEqual(self.post_manager('change',dict(update,session_token='x'*43)).status_code,401)
        self.assertEqual(self.post_manager('change',dict(update,embedding=vector(4))).status_code,422)
        self.assertEqual(self.post_manager('change',dict(update,model='MBF_S8_V1',embedding=vector(4))).status_code,409)
        response = self.post_manager('change', update)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(self.post_manager('change', update).json(), result)
        self.assertFalse(result['cache_applied'])
        member = GallerySnapshot.objects.get(pk=result['gallery_revision']).members['new-worker']
        self.assertEqual(member, {'name': 'Updated Worker', 'role': 'employee', 'version': 2,
                                  'template_version': template['version']})
        created.refresh_from_db()
        self.assertEqual((created.version,created.name,created.role),(2,'Updated Worker','employee'))
        self.assertEqual(created.templates.values().get(), template)
        self.assertEqual(self.post_manager('change',dict(update,operation_id='stale')).status_code,409)

    def test_confirmed_delete_preserves_history_without_a_second_authentication(self):
        self.assertEqual(self.send().status_code, 201)
        credentials = self.login_manager()
        deletion = dict(credentials, operation_id='one-confirmation', action='delete', employee_id='worker',
                        expected_version=1, confirmed=True)
        self.assertEqual(self.post_manager('change', dict(deletion, session_token='x'*43)).status_code, 401)
        self.assertEqual(self.post_manager('change', dict(deletion, confirmed=False)).status_code, 422)
        self.assertEqual(self.post_manager('change', dict(deletion, expected_version=2)).status_code, 409)
        response = self.post_manager('change', deletion)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.post_manager('change', deletion).json(), response.json())
        self.worker.refresh_from_db()
        self.assertFalse(self.worker.is_active)
        self.assertEqual(Event.objects.filter(identity=self.worker).count(), 1)
        self.assertEqual(Attendance.objects.filter(employee=self.worker).count(), 1)

    def test_legacy_delete_proof_remains_compatible(self):
        self.assertEqual(self.send().status_code,201)
        credentials=self.login_manager()
        deletion=dict(credentials,operation_id='delete-one',action='delete',employee_id='worker',expected_version=1,
                      confirmed=True,delete_proof='x'*43)
        self.assertEqual(self.post_manager('change',dict(deletion,confirmed=False)).status_code,422)
        self.assertEqual(self.post_manager('change',deletion).status_code,401)
        challenge=self.post_manager('challenge',dict(credentials,purpose='delete',target_id='worker',target_version=1))
        assertion=dict(credentials,challenge=challenge.json()['challenge'],employee_id='manager',employee_version=1,
                       template_version=1,gallery_revision=self.revision)
        self.assertEqual(self.post_manager('authenticate',dict(assertion,employee_id='worker')).status_code,403)
        authenticated=self.post_manager('authenticate',assertion)
        self.assertEqual(authenticated.status_code,200,authenticated.text)
        self.assertEqual(self.post_manager('authenticate',assertion).status_code,401)
        deletion['delete_proof']=authenticated.json()['delete_proof']
        response=self.post_manager('change',deletion)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.post_manager('change',deletion).json(),response.json())
        self.worker.refresh_from_db(); self.worker.user.refresh_from_db()
        self.assertFalse(self.worker.is_active)
        self.assertFalse(self.worker.user.is_active)
        self.assertFalse(self.worker.templates.filter(is_active=True).exists())
        self.assertIsNotNone(self.worker.activity.get().valid_to)
        self.assertEqual(Event.objects.count(),1)
        self.assertEqual(Attendance.objects.count(),1)
        self.assertEqual(self.send().status_code,200)

    def test_employee_request_and_manager_decision_through_real_html_forms(self):
        self.assertEqual(self.send().status_code,201)
        employee_client=Client()
        employee_client.force_login(self.worker.user)
        self.assertEqual(employee_client.get('/me/corrections/new/').status_code,200)
        response=employee_client.post('/me/corrections/new/',{
            'work_date':self.day.isoformat(),'proposed_in':'08:30:00','proposed_out':'17:30:00',
            'reason':'Forgot the final camera observation','employee_id':'other'})
        self.assertEqual(response.status_code,303)
        proposal=Correction.objects.get()
        self.assertEqual(proposal.employee_id,self.worker.pk)
        self.assertContains(employee_client.get('/me/corrections/'),'Forgot the final camera observation')
        self.assertEqual(employee_client.get(f'/manager/corrections/{proposal.pk}/').status_code,403)
        detail=self.client.get(f'/manager/corrections/{proposal.pk}/')
        self.assertContains(detail,'Forgot the final camera observation')
        version=Attendance.objects.get().version
        response=self.client.post(f'/manager/corrections/{proposal.pk}/decision/',{
            'action':'approve','approved_in':'08:30:00','approved_out':'17:30:00',
            'decision_reason':'Verified work hours','expected_version':version})
        self.assertEqual(response.status_code,303)
        self.assertEqual(AuditHistory.objects.get().source,'correction_approval')
        self.assertContains(self.client.get(f'/manager/attendance/worker/{self.day.isoformat()}/'),'Verified work hours')
        response=self.client.post(f'/manager/attendance/worker/{self.day.isoformat()}/edit/',{
            'effective_in':'08:45:00','effective_out':'17:30:00','reason':'Manager verified arrival',
            'expected_version':Attendance.objects.get().version})
        self.assertEqual(response.status_code,303)
        self.assertEqual(AuditHistory.objects.count(),2)
        self.assertContains(employee_client.get('/me/attendance/',self.filters),'08:45:00')
        self.assertEqual(Event.objects.get().detected_at,self.start)

    def test_failed_retention_keeps_image_metadata_for_retry(self):
        self.assertEqual(self.send().status_code,201)
        Event.objects.update(image_expires_at=timezone.now()-timedelta(seconds=1))
        with patch('attendance.retention.Path.unlink',side_effect=PermissionError('synthetic denial')):
            self.assertEqual(expire_images(),0)
        event=Event.objects.get()
        self.assertTrue(event.image_key)
        self.assertIsNone(event.image_deleted_at)
        self.assertEqual(expire_images(),1)

    def test_incomplete_canonical_gallery_is_rejected_without_publishing_partial_snapshot(self):
        FaceTemplate.objects.filter(employee=self.other).update(is_active=False)
        self.assertEqual(self.api.get('/v2/gallery',headers=self.headers).status_code,503)
        self.assertEqual(GallerySnapshot.objects.count(),1)

    def test_correction_detail_displays_requester_detection_images_and_respects_scope_and_retention(self):
        self.assertEqual(self.send(self.metadata(detection_id='worker-in', detected_at=self.start.isoformat())).status_code, 201)
        self.assertEqual(self.send(self.metadata(detection_id='worker-out', detected_at=self.end.isoformat())).status_code, 201)
        self.assertEqual(self.send(self.metadata(detection_id='other-in', employee_id='other', detected_at=self.start.isoformat())).status_code, 201)
        prev_day = self.day - timedelta(days=1)
        prev_time = datetime.combine(prev_day, time(9, 0), LOCAL_TZ)
        self.assertEqual(self.send(self.metadata(detection_id='worker-prev', detected_at=prev_time.isoformat())).status_code, 201)

        proposal = submit_correction(self.worker, self.day, self.start, self.end, 'Check capture photos')
        response = self.client.get(f'/manager/corrections/{proposal.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ảnh điểm danh trong ngày')
        self.assertContains(response, '<img src="/manager/detections/worker-in/image/"')
        self.assertContains(response, '<img src="/manager/detections/worker-out/image/"')
        self.assertNotContains(response, 'other-in')
        self.assertNotContains(response, 'worker-prev')
        self.assertEqual(self.client.get('/manager/detections/worker-in/image/').status_code, 200)

        employee_client = Client()
        employee_client.force_login(self.worker.user)
        self.assertEqual(employee_client.get(f'/manager/corrections/{proposal.pk}/').status_code, 403)
        self.assertEqual(employee_client.get('/manager/detections/worker-in/image/').status_code, 403)

        Event.objects.filter(pk='worker-out').update(image_expires_at=timezone.now() - timedelta(seconds=1))
        refreshed = self.client.get(f'/manager/corrections/{proposal.pk}/')
        self.assertContains(refreshed, '<img src="/manager/detections/worker-in/image/"')
        self.assertNotContains(refreshed, '<img src="/manager/detections/worker-out/image/"')
        self.assertContains(refreshed, 'Ảnh đã hết hạn lưu trữ 30 ngày.')

        empty_proposal = submit_correction(self.other, prev_day, prev_time, prev_time + timedelta(hours=8), 'No scan captured')
        empty_response = self.client.get(f'/manager/corrections/{empty_proposal.pk}/')
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(empty_response, 'Chưa có ảnh điểm danh')
