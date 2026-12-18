from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('attendance', '0005_complete_detection_contract')]

    operations = [
        migrations.CreateModel(name='DeviceManagerSession', fields=[
            ('device_id', models.CharField(max_length=63, primary_key=True, serialize=False)),
            ('token_hash', models.CharField(blank=True, max_length=64)),
            ('expires_at', models.DateTimeField()),
            ('challenge_hash', models.CharField(blank=True, max_length=64)),
            ('challenge_expires_at', models.DateTimeField()),
            ('purpose', models.CharField(blank=True, max_length=6)),
            ('target_id', models.CharField(blank=True, max_length=63)),
            ('target_version', models.PositiveIntegerField(default=0)),
            ('delete_proof_hash', models.CharField(blank=True, max_length=64)),
            ('manager', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                         to='attendance.employee')),
        ]),
        migrations.CreateModel(name='ManagerOperation', fields=[
            ('operation_id', models.CharField(max_length=96, primary_key=True, serialize=False)),
            ('device_id', models.CharField(max_length=63)),
            ('content_hash', models.CharField(max_length=64)),
            ('result', models.JSONField()),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('manager', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                         to='attendance.employee')),
        ]),
    ]
