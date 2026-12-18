from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('attendance', '0004_attendance_gallerysnapshot_event_content_hash_and_more')]

    operations = [migrations.AddConstraint(
        model_name='event',
        constraint=models.CheckConstraint(condition=models.Q(schema_version=1) | (
            models.Q(schema_version=2, source='edge', detected_at__isnull=False, image_expires_at__isnull=False,
                     content_hash__regex=r'^[a-f0-9]{64}$', image_hash__regex=r'^[a-f0-9]{64}$') &
            (models.Q(result='recognized', identity__isnull=False) | models.Q(result='unknown', identity__isnull=True)) &
            ((~models.Q(image_key='') & models.Q(image_deleted_at__isnull=True)) |
             models.Q(image_key='', image_deleted_at__isnull=False))), name='complete_detection_contract'),
    )]
