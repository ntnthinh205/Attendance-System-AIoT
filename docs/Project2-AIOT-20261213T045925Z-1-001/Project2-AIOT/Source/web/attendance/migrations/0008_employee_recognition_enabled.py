from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('attendance', '0007_manager_password_auth')]

    operations = [
        migrations.AddField(
            model_name='employee',
            name='recognition_enabled',
            field=models.BooleanField(default=True),
        ),
    ]
