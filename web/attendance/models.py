from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from host.gallery.model import LEGACY_MODEL, MODEL_PATTERN


class Employee(models.Model):
    class Role(models.TextChoices):
        EMPLOYEE = 'employee', 'Employee'
        MANAGER = 'manager', 'Manager'

    employee_id = models.CharField(max_length=63, unique=True)
    name = models.CharField(max_length=80)
    role = models.CharField(max_length=8, choices=Role.choices, default=Role.EMPLOYEE)
    recognition_enabled = models.BooleanField(default=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                               on_delete=models.PROTECT, related_name='employee')
    is_active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(role__in=['employee', 'manager']),
                                               name='employee_role_valid')]


class EmployeeActivity(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name='activity')
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(valid_to__isnull=True) |
                                   models.Q(valid_to__gt=models.F('valid_from')), name='activity_time_valid'),
            models.UniqueConstraint(fields=['employee'], condition=models.Q(valid_to__isnull=True),
                                    name='employee_one_open_activity'),
        ]
        indexes = [models.Index(fields=['employee', 'valid_from'], name='employee_active_from')]


class FaceTemplate(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name='templates')
    model = models.CharField(max_length=32, default=LEGACY_MODEL)
    dimensions = models.PositiveSmallIntegerField(default=512)
    embedding = ArrayField(models.FloatField(), size=512)
    version = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'version'], name='template_version_unique'),
            models.UniqueConstraint(fields=['employee'], condition=models.Q(is_active=True),
                                    name='employee_one_active_template'),
            models.CheckConstraint(condition=models.Q(model__regex=MODEL_PATTERN, dimensions=512, embedding__len=512),
                                   name='template_model_dimensions'),
        ]


class GallerySnapshot(models.Model):
    revision = models.CharField(max_length=64, primary_key=True)
    binary = models.BinaryField()
    members = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class LocalAdmin(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    legacy_employee = models.OneToOneField(Employee, null=True, blank=True, on_delete=models.PROTECT,
                                           related_name='manager_account')

    class Meta:
        db_table = 'attendance_manager'


class DeviceManagerSession(models.Model):
    device_id = models.CharField(max_length=63, primary_key=True)
    manager = models.ForeignKey(Employee, null=True, on_delete=models.PROTECT)
    admin = models.ForeignKey(LocalAdmin, null=True, on_delete=models.PROTECT)
    token_hash = models.CharField(max_length=64, blank=True)
    auth_model = models.CharField(max_length=32, db_default=LEGACY_MODEL)
    expires_at = models.DateTimeField()
    challenge_hash = models.CharField(max_length=64, blank=True)
    challenge_expires_at = models.DateTimeField()
    purpose = models.CharField(max_length=6, blank=True)
    target_id = models.CharField(max_length=63, blank=True)
    target_version = models.PositiveIntegerField(default=0)
    delete_proof_hash = models.CharField(max_length=64, blank=True)
    password_failures = models.PositiveSmallIntegerField(default=0)
    password_locked_until = models.DateTimeField(null=True, blank=True)
    challenge_origin = models.CharField(max_length=128, blank=True)
    password_grant_hash = models.CharField(max_length=64, blank=True)
    password_grant_expires = models.DateTimeField(null=True, blank=True)


class ManagerOperation(models.Model):
    operation_id = models.CharField(max_length=96, primary_key=True)
    device_id = models.CharField(max_length=63)
    manager = models.ForeignKey(Employee, null=True, on_delete=models.PROTECT)
    admin = models.ForeignKey(LocalAdmin, null=True, on_delete=models.PROTECT)
    content_hash = models.CharField(max_length=64)
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class Event(models.Model):
    event_id = models.CharField(max_length=128, primary_key=True)
    device_id = models.CharField(max_length=128)
    employee_id = models.CharField(max_length=128, blank=True)
    result = models.CharField(max_length=10, default='recognized',
                              choices=[('recognized', 'Đã nhận diện'), ('unknown', 'Unknown')])
    employee_name = models.CharField(max_length=80, blank=True)
    source = models.CharField(max_length=6)
    event_type = models.CharField(max_length=9, null=True, blank=True,
                                 choices=[('check_in', 'Vào'), ('check_out', 'Ra')])
    similarity = models.FloatField()
    gallery_revision = models.CharField(max_length=128)
    detected_at = models.DateTimeField(null=True)
    received_at = models.DateTimeField(auto_now_add=True)
    # Preserve the canonical original JSON so retry comparisons include all firmware fields.
    payload = models.TextField()
    identity = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name='detections')
    schema_version = models.PositiveSmallIntegerField(default=1, db_default=1)
    content_hash = models.CharField(max_length=64, blank=True, default='', db_default='')
    image_hash = models.CharField(max_length=64, blank=True, default='', db_default='')
    image_key = models.CharField(max_length=160, blank=True, default='', db_default='')
    image_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    image_deleted_at = models.DateTimeField(null=True, blank=True)
    attendance_exclusion = models.CharField(max_length=32, blank=True, default='', db_default='')

    class Meta:
        db_table = 'hybrid_events'
        ordering = ['-received_at', 'event_id']
        indexes = [models.Index(fields=['employee_id', 'detected_at'], name='event_employee_time'),
                   models.Index(fields=['-received_at'], name='event_received_time')]
        constraints = [
            models.CheckConstraint(condition=(models.Q(result='recognized') & ~models.Q(employee_id='')) |
                                   models.Q(result='unknown', employee_id=''), name='event_identity_valid'),
            models.CheckConstraint(condition=models.Q(source__in=['edge', 'server']), name='event_source_valid'),
            models.CheckConstraint(condition=models.Q(event_type__isnull=True) |
                                   models.Q(event_type__in=['check_in', 'check_out']), name='event_type_valid'),
            models.CheckConstraint(condition=models.Q(similarity__gte=-1, similarity__lte=1), name='event_score_valid'),
            models.CheckConstraint(condition=models.Q(schema_version=1) | (
                models.Q(schema_version=2, source='edge', detected_at__isnull=False, image_expires_at__isnull=False,
                         content_hash__regex=r'^[a-f0-9]{64}$', image_hash__regex=r'^[a-f0-9]{64}$') &
                (models.Q(result='recognized', identity__isnull=False) | models.Q(result='unknown', identity__isnull=True)) &
                ((~models.Q(image_key='') & models.Q(image_deleted_at__isnull=True)) |
                 models.Q(image_key='', image_deleted_at__isnull=False))), name='complete_detection_contract'),
        ]


class Attendance(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name='attendance')
    work_date = models.DateField()
    calculated_in = models.DateTimeField(null=True, blank=True)
    calculated_out = models.DateTimeField(null=True, blank=True)
    effective_in = models.DateTimeField(null=True, blank=True)
    effective_out = models.DateTimeField(null=True, blank=True)
    detection_count = models.PositiveIntegerField(default=0)
    is_corrected = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'work_date'], name='employee_work_date_unique'),
            models.CheckConstraint(condition=models.Q(calculated_in__isnull=True, calculated_out__isnull=True) |
                                   models.Q(calculated_in__isnull=False, calculated_out__isnull=False,
                                            calculated_in__lte=models.F('calculated_out')), name='calculated_times_valid'),
            models.CheckConstraint(condition=models.Q(effective_in__isnull=True, effective_out__isnull=True) |
                                   models.Q(effective_in__isnull=False, effective_out__isnull=False,
                                            effective_in__lte=models.F('effective_out')), name='effective_times_valid'),
        ]


class Correction(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Chờ duyệt'
        APPROVED = 'approved', 'Đã duyệt'
        REJECTED = 'rejected', 'Từ chối'

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name='corrections')
    work_date = models.DateField()
    proposed_in = models.DateTimeField()
    proposed_out = models.DateTimeField()
    reason = models.TextField(max_length=2000)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    manager = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.PROTECT,
                                related_name='decisions')
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, max_length=2000)
    approved_in = models.DateTimeField(null=True, blank=True)
    approved_out = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'work_date'], condition=models.Q(status='pending'),
                                    name='employee_pending_correction'),
            models.CheckConstraint(condition=models.Q(proposed_in__lte=models.F('proposed_out')),
                                   name='correction_proposed_times'),
            models.CheckConstraint(condition=models.Q(status__in=['pending', 'approved', 'rejected']),
                                   name='correction_status_valid'),
            models.CheckConstraint(condition=models.Q(status='pending', manager__isnull=True, decided_at__isnull=True) |
                                   models.Q(status__in=['approved', 'rejected'], manager__isnull=False, decided_at__isnull=False),
                                   name='correction_decision_valid'),
            models.CheckConstraint(condition=~models.Q(status='approved') |
                                   models.Q(approved_in__isnull=False, approved_out__isnull=False,
                                            approved_in__lte=models.F('approved_out')), name='correction_approved_times'),
        ]


class AuditHistory(models.Model):
    attendance = models.ForeignKey(Attendance, on_delete=models.PROTECT, related_name='audit')
    manager = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name='edits')
    old_value = models.JSONField()
    new_value = models.JSONField()
    edited_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=19)
    reason = models.TextField(max_length=2000)
    correction = models.ForeignKey(Correction, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(source__in=['direct_edit', 'correction_approval']),
                                               name='audit_source_valid')]
