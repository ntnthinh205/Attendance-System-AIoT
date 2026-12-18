from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('attendance', '0006_device_manager_workflow')]

    operations = [
        migrations.AddField(
            model_name='devicemanagersession',
            name='password_failures',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='devicemanagersession',
            name='password_locked_until',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='devicemanagersession',
            name='challenge_origin',
            field=models.CharField(blank=True, max_length=128),
        ),
        migrations.AddField(
            model_name='devicemanagersession',
            name='password_grant_hash',
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name='devicemanagersession',
            name='password_grant_expires',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
