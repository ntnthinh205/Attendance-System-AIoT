"""One-time identity migration/bootstrap; operational CRUD belongs to local Manager Mode."""
from datetime import datetime
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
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
def bootstrap_manager(employee_id, username, *, password=None):
    lock_roster()
    employee = Employee.objects.select_for_update().get(employee_id=employee_id, is_active=True)
    User = get_user_model()
    if password is None:
        user = User.objects.select_for_update().get(username=username, is_active=True)
    else:
        if Employee.objects.filter(role=Employee.Role.MANAGER).exists():
            raise ValueError('Initial Manager already configured; refusing to create another bootstrap account')
        if employee.user_id is not None or User.objects.filter(username=username).exists():
            raise ValueError('Account or identity already exists; use an explicit existing-account link without --create-user')
        if re.fullmatch(r'[A-Za-z0-9@.+_-]{1,150}', username) is None:
            raise ValueError('Username must contain 1–150 ASCII letters, digits or @.+_-')
        user = User(username=username, is_active=True, is_staff=False, is_superuser=False)
        validate_password(password, user=user)
        user.set_password(password)
        user.save()
    if employee.role == Employee.Role.MANAGER and employee.user_id == user.pk:
        return employee
    if Employee.objects.filter(role=Employee.Role.MANAGER).exists():
        raise ValueError('Initial Manager already configured; operational role changes require local Manager Mode')
    if employee.user_id not in (None, user.pk) or Employee.objects.filter(user=user).exclude(pk=employee.pk).exists():
        raise ValueError('Account or Employee is already linked to another identity')
    if not employee.templates.filter(is_active=True).exists():
        raise ValueError('Initial Manager requires an already enrolled active face template')
    employee.user = user
    employee.role = Employee.Role.MANAGER
    employee.version += 1
    employee.save(update_fields=['user', 'role', 'version'])
    return employee


@transaction.atomic
def bootstrap_local_admin(password):
    """Provision the one break-glass local Manager account before face enrollment."""
    lock_roster()
    username, employee_id, name = 'admin', 'initial-manager', 'Administrator'
    User = get_user_model()
    if User.objects.filter(username=username).exists():
        raise ValueError('The admin username already exists; refusing to replace the account')
    if Employee.objects.filter(employee_id=employee_id).exists():
        raise ValueError('The initial-manager employee ID already exists; refusing to replace it')
    if Employee.objects.filter(is_active=True, recognition_enabled=False).exists():
        raise ValueError('An un-enrolled Manager account already exists')
    if not isinstance(password, str) or not password:
        raise ValueError('Password is required')
    user = User(username=username, is_active=True, is_staff=False, is_superuser=False)
    validate_password(password, user=user)
    user.set_password(password)
    user.save()
    now = timezone.now()
    employee = Employee.objects.create(employee_id=employee_id, name=name, role=Employee.Role.MANAGER,
                                       user=user, recognition_enabled=False)
    EmployeeActivity.objects.create(employee=employee, valid_from=now)
    return employee
