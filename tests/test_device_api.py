import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import uuid

from host.gallery.database import FaceDatabase
from host.gallery.snapshot import gallery, canonical_snapshot, HEADER, RECORD
from host.api.app import create_app
from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo


def face(index=0):
    v = [0.]*512
    v[index] = 1.
    return dict(model='MBF_S8_V1', faces=1, dimensions=512, embedding=v)


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db_path = self.root/'faces.json'
        self.db = FaceDatabase(self.db_path)
        self.db.enroll('An', face())
        self.db.data['people'][0]['id'] = 'person-a'
        self.db_path.write_text(json.dumps(self.db.data))

    def test_enrollment_validation_reports_safe_field_codes(self):
        client = TestClient(create_app(self.db_path, 'unused', 'test-token', device_id='test-edge'))
        headers = {'Authorization': 'Bearer test-token'}
        payload = dict(device_id='test-edge', session_token='s'*43, operation_id='create',
                       action='create', expected_version=0, employee_id='NV101', name='Nhân viên',
                       role='employee', model='MBF_S8_V1', embedding=face()['embedding'],
                       username='worker', password='Synthetic-only-193138')
        for fields, code in [
            ({'password': '12345678900'}, 'employee_password'),
            ({'password': 'WORKER-193138'}, 'employee_password'),
            ({'name': '   '}, 'employee_name'),
            ({'username': 'worker 1'}, 'employee_username'),
            ({'embedding': [0.25]*512}, 'employee_face'),
        ]:
            with self.subTest(code=code):
                response = client.post('/v2/manager/change', json=payload | fields, headers=headers)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()['code'], code)
                self.assertTrue(all('input' not in detail for detail in response.json()['details']))

    def test_binary_native_edge_matches_snapshot_and_rejects_corruption(self):
        for _ in range(6):
            self.db.enroll('An', face())
        binary, trimmed, revision = gallery(self.db)
        magic, rev, threshold, margin, count = HEADER.unpack_from(binary)
        self.assertEqual((magic, count), (b'MBF512V2', 1))
        self.assertEqual(len(binary), HEADER.size+RECORD.size)
        self.assertEqual(trimmed.recognize(face())['id'], 'person-a')
        self.assertEqual(rev.decode(), revision)
        self.assertAlmostEqual(threshold, .5)
        compiler = shutil.which('c++')
        self.assertIsNotNone(compiler)
        project = Path(__file__).resolve().parents[1] / 'esp32s3-firmware'
        executable = self.root/'match-check'
        subprocess.run([compiler, '-std=c++17', '-I'+str(project/'main'), str(project/'tests/hybrid_match_check.cpp'), '-o', str(executable)], check=True, capture_output=True)
        gallery_file = self.root/'gallery.bin'
        canonical, members, canonical_revision = canonical_snapshot([dict(employee_id='person-a', name='An',
            role='manager', version=7, template_version=3, embedding=face()['embedding'])])
        gallery_file.write_bytes(canonical)
        subprocess.run([str(executable), str(gallery_file)], check=True, capture_output=True)
        other, _, next_revision = gallery(self.db, threshold=.6)
        self.assertNotEqual(revision, next_revision)

    def test_limits_and_wrong_model_dimensions(self):
        self.db.data['people'][0]['samples'][0]['embedding'] = [1., 0.]
        with self.assertRaises(ValueError):
            gallery(self.db)
        for value in [float('nan'), 2]:
            with self.assertRaises(ValueError):
                gallery(FaceDatabase(self.root/'empty'), threshold=value)

    def test_latest_template_and_50_people_fit_budget_without_changing_archive(self):
        self.db.enroll('An', face(1))
        before = self.db_path.read_bytes()
        binary, active, _ = gallery(self.db)
        self.assertEqual(active.recognize(face())['status'], 'unknown')
        self.assertEqual(active.recognize(face(1))['id'], 'person-a')
        self.assertEqual(self.db_path.read_bytes(), before)
        self.assertEqual(len(self.db.data['people'][0]['samples']), 2)
        for i in range(1, 50):
            self.db.enroll(f'Person {i}', face(i + 1))
        binary, _, _ = gallery(self.db)
        self.assertLessEqual(len(binary), 128 * 1024)
        self.assertEqual(HEADER.unpack_from(binary)[-1], 50)
        self.db.enroll('Overflow', face(100))
        with self.assertRaises(ValueError):
            gallery(self.db)

    def test_server_never_performs_recognition_without_postgres(self):
        client = TestClient(create_app(self.db_path, 'postgresql://unused', 'test-token'))
        headers = {'Authorization': 'Bearer test-token'}
        self.assertEqual(client.post('/v1/recognize', json=face(), headers=headers).status_code, 410)
        self.assertEqual(client.post('/v1/recognize', json=face()).status_code, 401)
        self.assertEqual(client.get('/v1/gallery', headers=headers).content, gallery(self.db)[0])

    @unittest.skipUnless(os.environ.get('TEST_DATABASE_URL'), 'Set TEST_DATABASE_URL to a migrated PostgreSQL database')
    def test_http_matching_gallery_auth_and_idempotent_attendance(self):
        schema = 'hybrid_test_' + uuid.uuid4().hex
        database_url = os.environ['TEST_DATABASE_URL']
        with psycopg.connect(database_url) as connection:
            connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            connection.execute(sql.SQL('CREATE TABLE {}.hybrid_events (LIKE public.hybrid_events INCLUDING ALL)').format(sql.Identifier(schema)))
        def drop_schema():
            with psycopg.connect(database_url) as connection:
                connection.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(drop_schema)
        events = make_conninfo(database_url, options=f'-c search_path={schema},public')
        app = create_app(self.db_path, events, 'test-token', media_root=self.root / 'private')
        with TestClient(app) as client:
            headers={'Authorization':'Bearer test-token'}
            self.assertEqual(client.get('/health').json()['framework'],'FastAPI')
            self.assertEqual(client.get('/docs').status_code,200)
            self.assertIn('HTTPBearer',client.get('/openapi.json').json()['components']['securitySchemes'])
            self.assertEqual(client.get('/v1/gallery').status_code,401)
            self.assertEqual(client.get('/v1/gallery',headers={'Authorization':'Bearer wrong'}).status_code,401)
            response=client.get('/v1/gallery',headers=headers)
            self.assertEqual(response.content,gallery(self.db)[0])
            self.assertEqual(int(response.headers['content-length']),len(response.content))
            self.assertEqual(client.post('/v1/recognize',json=face(),headers=headers).status_code,410)
            match={'id':'person-a','gallery_revision':gallery(self.db)[2]}
            event=dict(event_id='device-boot-1',device_id='device',employee_id=match['id'],gallery_revision=match['gallery_revision'],source='edge',similarity=.9,timestamp=None,time_quality='unsynced')
            for _ in range(2):
                response=client.post('/v1/events',json=event,headers=headers)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json()['ack'],event['event_id'])
            with psycopg.connect(events) as connection:
                self.assertEqual(connection.execute('SELECT count(*) FROM hybrid_events').fetchone()[0],1)
                # Simulate a payload saved by the original server before the migration.
                legacy=dict(event,event_id='old-event',similarity=1)
                connection.execute('''INSERT INTO hybrid_events
                    (event_id,device_id,employee_id,employee_name,result,source,similarity,gallery_revision,received_at,payload)
                    VALUES (%s,%s,%s,'','recognized',%s,%s,%s,CURRENT_TIMESTAMP,%s)''',
                    (legacy['event_id'],legacy['device_id'],legacy['employee_id'],legacy['source'],legacy['similarity'],
                     legacy['gallery_revision'],json.dumps(legacy,sort_keys=True,allow_nan=False)))
                connection.commit()
            self.assertEqual(client.post('/v1/events',json=legacy,headers=headers).status_code,200)
            self.assertEqual(client.post('/v1/events',json=dict(event,employee_id='other'),headers=headers).status_code,409)
            self.db.enroll('Binh',face(1))
            self.assertEqual(client.get('/v1/gallery',headers=headers).content,gallery(self.db)[0])
            self.assertEqual(client.post('/v1/events',json=dict(event,similarity=True),headers=headers).status_code,422)
            self.assertEqual(client.post('/v1/events',content=json.dumps(dict(event,event_id='invalid-json-number',extra=float('nan'))),headers=dict(headers,**{'Content-Type':'application/json'})).status_code,400)
            self.assertEqual(client.post('/v1/events',content=b'x'*32769,headers=headers).status_code,413)
            self.db_path.write_text('{broken')
            self.assertEqual(client.get('/v1/gallery',headers=headers).status_code,503)
            self.assertEqual(client.post('/v1/recognize',json=face(),headers=headers).status_code,410)
