from django.db import models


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
        ]
