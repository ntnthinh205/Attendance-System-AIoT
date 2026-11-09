"""One-time identity migration/bootstrap; operational CRUD belongs to local Manager Mode."""
from datetime import datetime
import re

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone

from host.gallery.database import FaceDatabase
from host.gallery.snapshot import gallery

from .models import Employee, EmployeeActivity, FaceTemplate


def lock_roster():
    # Serialize changes even when the roster is empty and there is no row to lock.
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s)', [731946025])


@transaction.atomic
def import_face_gallery(path):
    source = FaceDatabase(path)
    gallery(source)  # Enforce the same 50-person/model/vector/size contract as the board.
    prepared = []
    for person in source.data['people']:
        if re.fullmatch(r'[A-Za-z0-9_-]{1,63}', person['id']) is None:
            raise ValueError('Employee ID must contain 1–63 ASCII letters, digits, underscores or hyphens')
        if not 1 <= len(person['name']) <= 80 or any(ord(c) < 32 for c in person['name']):
            raise ValueError('Employee name must contain 1–80 characters and no control characters')
        samples = []
        for sample in person['samples']:
            created = datetime.fromisoformat(sample['created_at'])
            if not timezone.is_aware(created) or created > timezone.now():
                raise ValueError('Face sample timestamps must be timezone-aware and not in the future')
            samples.append((sample['embedding'], created))
        prepared.append((person, samples))
    lock_roster()
    if Employee.objects.exists():
        # Never turn this deployment command into an alternate personnel editing path.
        if Employee.objects.count() != len(prepared):
            raise ValueError('Roster already initialized; operational changes require local Manager Mode')
        for person, samples in prepared:
            employee = Employee.objects.filter(employee_id=person['id'], name=person['name']).first()
            if employee is None or list(employee.templates.order_by('version').values_list('embedding', 'created_at')) != samples:
                raise ValueError('Canonical roster differs from the legacy file; refusing to overwrite it')
        return {'employees': len(prepared), 'templates': sum(len(s) for _, s in prepared), 'imported': False}
    count = 0
    for person, samples in prepared:
        employee = Employee.objects.create(employee_id=person['id'], name=person['name'])
        EmployeeActivity.objects.create(employee=employee, valid_from=min(created for _, created in samples))
        for version, (vector, created) in enumerate(samples, 1):
            FaceTemplate.objects.create(employee=employee, embedding=vector, version=version,
                                        is_active=version == len(samples), created_at=created)
            count += 1
    return {'employees': len(prepared), 'templates': count, 'imported': True}


@transaction.atomic
def bootstrap_manager(employee_id, username):
    lock_roster()
    employee = Employee.objects.select_for_update().get(employee_id=employee_id, is_active=True)
    user = get_user_model().objects.select_for_update().get(username=username, is_active=True)
    if employee.role == Employee.Role.MANAGER and employee.user_id == user.pk:
        return employee
    if Employee.objects.filter(role=Employee.Role.MANAGER).exists():
        raise ValueError('Initial Manager already configured; operational role changes require local Manager Mode')
    if employee.user_id not in (None, user.pk) or Employee.objects.filter(user=user).exclude(pk=employee.pk).exists():
        raise ValueError('Account or Employee is already linked to another identity')
    employee.user = user
    employee.role = Employee.Role.MANAGER
    employee.version += 1
    employee.save(update_fields=['user', 'role', 'version'])
    return employee
