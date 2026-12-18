from datetime import timedelta
import json
from pathlib import Path
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from host.gallery.database import FaceDatabase
from .identity import bootstrap_local_admin, bootstrap_manager, import_face_gallery
from .models import Employee, EmployeeActivity, Event, FaceTemplate


class IdentityTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'faces.json'
        self.database = FaceDatabase(self.path)
        self.face = dict(model='MBF_S8_V1', faces=1, dimensions=512, embedding=[1.] + [0.] * 511)
        self.person = self.database.enroll('Synthetic Identity', self.face)

    def test_import_preserves_file_and_archives_samples_and_is_idempotent(self):
        self.database.enroll('Synthetic Identity', self.face)
        before = self.path.read_bytes()
        result = import_face_gallery(self.path)
        self.assertEqual(result, {'employees': 1, 'templates': 2, 'imported': True})
        employee = Employee.objects.get()
        self.assertEqual(employee.employee_id, self.person['id'])
        self.assertEqual(employee.role, 'employee')
        self.assertIsNone(employee.user_id)
        self.assertEqual(list(employee.templates.order_by('version').values_list('is_active', flat=True)), [False, True])
        self.assertEqual(employee.activity.get().valid_from, employee.templates.get(version=1).created_at)
        self.assertFalse(import_face_gallery(self.path)['imported'])
        self.assertEqual(self.path.read_bytes(), before)

    def test_bad_source_rolls_back_and_canonical_data_cannot_be_overwritten(self):
        data = json.loads(self.path.read_text())
        data['people'][0]['samples'][0]['created_at'] = '2026-01-01T00:00:00'
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            import_face_gallery(self.path)
        self.assertEqual(Employee.objects.count(), 0)
        self.path.write_text(json.dumps(self.database.data))
        import_face_gallery(self.path)
        Employee.objects.update(name='Changed through canonical workflow')
        with self.assertRaisesRegex(ValueError, 'refusing to overwrite'):
            import_face_gallery(self.path)
        self.assertEqual(Employee.objects.get().name, 'Changed through canonical workflow')

    def test_manager_bootstrap_requires_explicit_identity_and_preserves_account(self):
        import_face_gallery(self.path)
        user = get_user_model().objects.create_user('synthetic-manager', password='temporary-test-secret', is_staff=False)
        original_password = user.password
        self.assertEqual(Employee.objects.filter(role='manager').count(), 0)
        manager = bootstrap_manager(self.person['id'], user.username)
        self.assertEqual(manager.role, 'manager')
        self.assertIsNone(manager.user_id)
        self.assertEqual(manager.manager_account.user_id, user.pk)
        self.assertEqual(bootstrap_manager(self.person['id'], user.username).pk, manager.pk)
        user.refresh_from_db()
        self.assertEqual(user.password, original_password)
        self.assertFalse(user.is_staff)
        other = Employee.objects.create(employee_id='other', name='Other')
        with self.assertRaisesRegex(ValueError, 'already configured'):
            bootstrap_manager(other.employee_id, user.username)

    def test_template_shape_activity_and_history_constraints(self):
        import_face_gallery(self.path)
        employee = Employee.objects.get()
        template = employee.templates.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            FaceTemplate.objects.create(employee=employee, version=2, embedding=[1.], created_at=timezone.now())
        with self.assertRaises(IntegrityError), transaction.atomic():
            FaceTemplate.objects.create(employee=employee, version=2, embedding=template.embedding, created_at=timezone.now())
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmployeeActivity.objects.create(employee=employee, valid_from=timezone.now(),
                                            valid_to=timezone.now() - timedelta(days=1))
        Event.objects.create(event_id='historical', employee_id=employee.employee_id, identity=employee,
                             device_id='test', result='recognized', source='edge', similarity=.9,
                             gallery_revision='a' * 64, payload='{}')
        with self.assertRaises(ProtectedError):
            employee.delete()
        self.assertEqual(Event.objects.count(), 1)

    def test_new_manager_account_has_no_staff_privilege_and_existing_accounts_are_preserved(self):
        import_face_gallery(self.path)
        manager=bootstrap_manager(self.person['id'],'boss',password='Synthetic-bootstrap-secret-739215!')
        self.assertEqual(manager.role,'manager')
        self.assertTrue(manager.manager_account.user.check_password('Synthetic-bootstrap-secret-739215!'))
        self.assertFalse(manager.manager_account.user.is_staff)
        self.assertFalse(manager.manager_account.user.is_superuser)
        original=manager.manager_account.user.password
        with self.assertRaises(ValueError):
            bootstrap_manager(self.person['id'],'boss',password='Different-bootstrap-secret-81235!')
        manager.manager_account.user.refresh_from_db()
        self.assertEqual(manager.manager_account.user.password,original)

    def test_invalid_bootstrap_password_creates_no_orphan_account_or_manager(self):
        import_face_gallery(self.path)
        with self.assertRaises(ValidationError):
            bootstrap_manager(self.person['id'],'boss',password='123')
        self.assertFalse(get_user_model().objects.filter(username='boss').exists())
        self.assertFalse(Employee.objects.filter(role='manager').exists())

    def test_local_admin_bootstrap_has_no_face_or_staff_privilege_and_refuses_replacement(self):
        import_face_gallery(self.path)
        password='Synthetic-local-admin-secret-203941!'
        admin=bootstrap_local_admin(password)
        self.assertTrue(admin.user.check_password(password))
        self.assertFalse(admin.user.is_staff)
        self.assertFalse(admin.user.is_superuser)
        self.assertFalse(Employee.objects.filter(user=admin.user).exists())
        with self.assertRaisesRegex(ValueError,'Employee account'):
            bootstrap_manager(self.person['id'], admin.user.username)
        with self.assertRaisesRegex(ValueError,'already exists'):
            bootstrap_local_admin('Another-local-admin-secret-834190!')
