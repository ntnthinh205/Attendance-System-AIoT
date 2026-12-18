from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone as dt_timezone
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TransactionTestCase
from django.utils import timezone
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from host.gallery.database import FaceDatabase
from host.api.app import create_app

from .models import Employee, Event
from .models import LocalAdmin
from .selectors import LOCAL_TZ, observation_labels


class EspPostgresWebTests(TransactionTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.face_path = Path(temp.name) / 'faces.json'
        vector = [1.] + [0.] * 511
        face = {'model': 'MBF_S8_V1', 'faces': 1, 'dimensions': 512, 'embedding': vector}
        person = FaceDatabase(self.face_path).enroll('ESP Test Person', face)
        params = connection.settings_dict
        dsn = make_conninfo(dbname=params['NAME'], user=params['USER'], password=params['PASSWORD'],
                            host=params['HOST'], port=params['PORT'] or '5432', **params['OPTIONS'])
        self.api = TestClient(create_app(self.face_path, dsn, 'integration-test-token', media_root=self.face_path.parent / 'private'))
        self.api.__enter__()
        self.addCleanup(self.api.__exit__, None, None, None)
        self.headers = {'Authorization': 'Bearer integration-test-token'}
        today = timezone.localdate()
        self.capture = datetime(today.year, today.month, today.day, 0, 30, tzinfo=dt_timezone.utc)
        # Use the previous day if tests happen to run before today's 07:30 local time.
        if self.capture > timezone.now():
            from datetime import timedelta
            self.capture -= timedelta(days=1)
        self.event = {'event_id': 'esp-test-boot-1', 'device_id': 'esp-test',
                      'employee_id': person['id'], 'gallery_revision': 'a' * 64,
                      'source': 'edge', 'similarity': .91, 'timestamp': int(self.capture.timestamp()),
                      'time_quality': 'system_clock', 'uptime_ms': 12345}
        manager = get_user_model().objects.create_user('integration-manager', password='test-password-123', is_staff=True)
        identity = Employee.objects.create(employee_id='legacy-test-manager', name='Legacy Test Manager', role='manager')
        LocalAdmin.objects.create(user=manager, legacy_employee=identity)
        self.client.force_login(manager)

    def send(self, event=None):
        return self.api.post('/v1/events', json=event or self.event, headers=self.headers)

    def test_esp_event_is_committed_and_visible_on_web(self):
        response = self.send()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'ack': self.event['event_id']})
        event = Event.objects.get()
        self.assertEqual(event.detected_at, self.capture)
        self.assertEqual(event.employee_name, 'ESP Test Person')
        self.assertEqual(json.loads(event.payload), self.event)
        response = self.client.get('/manager/detections/', {'from': '2026-01-01', 'to': timezone.localdate().isoformat()})
        self.assertContains(response, self.event['event_id'])
        self.assertContains(response, 'ESP Test Person')
        self.assertContains(response, '07:30:00')
        self.assertNotContains(response, 'Đổi vai xem thử')

    def test_concurrent_retry_is_one_row_and_conflict_does_not_overwrite(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(lambda _: self.send(), range(4)))
        self.assertEqual([response.status_code for response in responses], [200] * 4)
        self.assertEqual(Event.objects.count(), 1)
        original = Event.objects.get().payload
        self.assertEqual(self.send(dict(self.event, similarity=.5)).status_code, 409)
        self.assertEqual(Event.objects.get().payload, original)

    def test_current_firmware_event_type_is_preserved_and_displayed(self):
        for event_type, label in [('check_in', 'Vào'), ('check_out', 'Ra')]:
            event = dict(self.event, event_id=event_type, event_type=event_type)
            self.assertEqual(self.send(event).status_code, 200)
            stored = Event.objects.get(pk=event_type)
            self.assertEqual(stored.event_type, event_type)
            self.assertEqual(json.loads(stored.payload), event)
            self.assertEqual(self.send(event).status_code, 200)
            self.assertEqual(self.send(dict(event, event_type='check_out' if event_type == 'check_in' else 'check_in')).status_code, 409)
            response = self.client.get('/manager/detections/', {'from': self.capture.date().isoformat(), 'to': self.capture.date().isoformat()})
            self.assertContains(response, f'<p>{label} · Tại thiết bị</p>')
        self.assertEqual(Event.objects.count(), 2)
        self.assertEqual(self.send(dict(self.event, event_type='invalid')).status_code, 422)
        self.assertEqual(Event.objects.count(), 2)

    def test_unsynced_events_visible_without_invented_attendance(self):
        self.assertEqual(self.send(dict(self.event, timestamp=None, time_quality='unsynced')).status_code, 200)
        self.assertIsNone(Event.objects.get().detected_at)
        response = self.client.get('/manager/detections/')
        self.assertContains(response, 'Chưa có giờ chụp')
        self.assertContains(response, self.event['event_id'])
        self.assertEqual(len(self.client.get('/manager/attendance/').context['page_obj']), 0)

    def test_legacy_times_survive_restart_without_inventing_complete_attendance(self):
        # Two UTC dates belong to one work date in UTC+07:00.
        first = datetime(2026, 10, 25, 17, 30, tzinfo=dt_timezone.utc)
        last = datetime(2026, 10, 26, 10, 30, tzinfo=dt_timezone.utc)
        self.assertEqual(self.send(dict(self.event, timestamp=int(last.timestamp()))).status_code, 200)
        self.assertEqual(self.send(dict(self.event, event_id='earlier', timestamp=int(first.timestamp()))).status_code, 200)
        self.assertEqual(self.send(dict(self.event, event_id='unsynced', timestamp=None, time_quality='unsynced')).status_code, 200)
        response = self.client.get('/manager/attendance/', {'from': '2026-10-26', 'to': '2026-10-26'})
        self.assertEqual(len(response.context['page_obj']), 0)
        self.assertEqual(Event.objects.get(pk='earlier').detected_at, first)
        self.assertEqual(Event.objects.get(pk=self.event['event_id']).detected_at, last)
        self.api.__exit__(None, None, None)
        self.api.__enter__()
        self.assertEqual(self.send(dict(self.event, timestamp=int(last.timestamp()))).status_code, 200)
        self.assertEqual(Event.objects.count(), 3)
        self.assertEqual(self.send(dict(self.event, event_id='after-restart')).status_code, 200)
        self.assertEqual(Event.objects.count(), 4)

    def test_database_failure_never_acknowledged_and_can_retry(self):
        with patch('host.api.storage.psycopg.connect', side_effect=psycopg.OperationalError('test outage')):
            response = self.send()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('ack', response.json())
        self.assertEqual(Event.objects.count(), 0)
        self.assertEqual(self.send().status_code, 200)

    def test_auth_permissions_csrf_logout_and_no_store(self):
        anonymous = Client(enforce_csrf_checks=True)
        self.assertEqual(anonymous.get('/manager/detections/').status_code, 302)
        self.assertEqual(anonymous.post('/login/', {'username': 'integration-manager', 'password': 'test-password-123'}).status_code, 403)
        employee = get_user_model().objects.create_user('employee', password='employee-test-password')
        anonymous.force_login(employee)
        self.assertEqual(anonymous.get('/manager/detections/').status_code, 403)
        self.assertEqual(self.api.post('/v1/events', json=self.event).status_code, 401)
        self.assertEqual(Event.objects.count(), 0)
        self.assertIn('no-store', self.client.get('/manager/detections/')['Cache-Control'])
        self.assertEqual(self.client.get('/logout/').status_code, 405)
        self.assertEqual(self.client.post('/logout/').status_code, 302)
        self.assertEqual(self.client.get('/manager/').status_code, 302)

    def test_invalid_timestamp_and_filters_do_not_write_or_show_unfiltered_data(self):
        self.assertEqual(self.send(dict(self.event, timestamp=253402300800)).status_code, 422)
        self.assertEqual(self.send(dict(self.event, timestamp=int(timezone.now().timestamp()) + 3600)).status_code, 400)
        self.assertEqual(Event.objects.count(), 0)
        self.assertEqual(self.send().status_code, 200)
        for params in [{'from': 'wrong'}, {'from': '2026-10-26', 'to': '2026-10-01'}]:
            response = self.client.get('/manager/detections/', params)
            self.assertEqual(response.status_code, 400)
            self.assertNotContains(response, self.event['event_id'], status_code=400)
        response = self.client.get('/manager/detections/', {'employee_id': 'other'})
        self.assertNotContains(response, self.event['event_id'])

    def test_unknown_history_and_identity_contract(self):
        unknown = dict(self.event, employee_id='', result='unknown')
        self.assertEqual(self.send(unknown).status_code, 200)
        self.assertEqual(self.send(unknown).status_code, 200)
        self.assertEqual(Event.objects.count(), 1)
        self.assertEqual(Event.objects.get().result, 'unknown')
        filters = {'from': self.capture.date().isoformat(), 'to': self.capture.date().isoformat()}
        self.assertContains(self.client.get('/manager/detections/', filters), 'Không xác định')
        self.assertEqual(len(self.client.get('/manager/attendance/', filters).context['page_obj']), 0)
        for invalid in [dict(unknown, employee_id='a'), dict(unknown, result='recognized')]:
            self.assertEqual(self.send(invalid).status_code, 400)
        self.assertEqual(self.send(dict(unknown, result='other')).status_code, 422)
        self.assertEqual(Event.objects.count(), 1)

    def test_legacy_events_stay_out_of_canonical_csv_and_formula_escaping(self):
        import csv
        import io
        self.assertEqual(self.send().status_code, 200)
        Event.objects.update(employee_name='=UNTRUSTED()')
        filters = {'from': self.capture.date().isoformat(), 'to': self.capture.date().isoformat()}
        response = self.client.get('/manager/attendance/export.csv', filters)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(rows[0], ['Employee ID', 'Name', 'Date', 'Check-in', 'Check-out', 'Status'])
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(self.client.get('/manager/attendance/', filters).context['page_obj']), 0)
        from .exports import attendance_csv
        for unsafe in ['+1', '-1', '@SUM(A1)', '\tname', '\rname', '\nname', '  =1']:
            with self.subTest(name=unsafe):
                exported = attendance_csv([{'employee': {'id':'test','name':unsafe}, 'date_iso':'2026-10-26',
                                            'check_in':'08:30:00','check_out':'17:30:00','statuses':['Đúng giờ']}],
                                           self.capture.date(),self.capture.date())
                escaped = list(csv.reader(io.StringIO(exported.content.decode())))[1][1]
                self.assertEqual(escaped, "'" + unsafe)
        self.assertEqual(self.client.get('/manager/attendance/export.csv', {'from': 'bad'}).status_code, 400)
        empty = self.client.get('/manager/attendance/export.csv', dict(filters, employee_id='missing'))
        self.assertEqual(len(list(csv.reader(io.StringIO(empty.content.decode())))), 1)
        self.client.force_login(get_user_model().objects.create_user('csv-employee'))
        self.assertEqual(self.client.get('/manager/attendance/export.csv', filters).status_code, 403)

    def test_observation_labels_boundaries_and_weekend(self):
        def at(day, hour, minute):
            return datetime(2026, 10, day, hour, minute, tzinfo=LOCAL_TZ)
        self.assertEqual(observation_labels(at(26, 8, 30), at(26, 17, 30), at(26, 18, 0)), ['Đúng giờ'])
        self.assertEqual(observation_labels(at(26, 8, 31), at(26, 17, 29), at(26, 18, 0)),
                         ['Đi muộn', 'Về sớm ước tính'])
        self.assertEqual(observation_labels(at(26, 8, 30), at(26, 8, 30), at(26, 12, 0)),
                         ['Về sớm ước tính', 'Tạm tính'])
        self.assertEqual(observation_labels(at(25, 9, 0), at(25, 10, 0), at(25, 18, 0)),
                         ['Không phải ngày làm việc'])
