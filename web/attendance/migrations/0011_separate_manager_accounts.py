from django.db import migrations, models
import django.db.models.deletion


def separate_manager_accounts(apps, schema_editor):
    Employee = apps.get_model('attendance', 'Employee')
    Manager = apps.get_model('attendance', 'LocalAdmin')
    for identity in Employee.objects.filter(role='manager', user_id__isnull=False).iterator():
        account, _ = Manager.objects.get_or_create(user_id=identity.user_id)
        if account.legacy_employee_id not in (None, identity.pk):
            raise ValueError('Manager account is linked to a different historical identity')
        account.legacy_employee_id = identity.pk
        account.save(update_fields=['legacy_employee'])
        identity.user_id = None
        identity.save(update_fields=['user'])


class Migration(migrations.Migration):
    dependencies = [('attendance', '0010_local_admin_and_sync')]

    operations = [
        migrations.AlterModelTable(name='localadmin', table='attendance_manager'),
        migrations.AddField(
            model_name='localadmin',
            name='legacy_employee',
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                       related_name='manager_account', to='attendance.employee'),
        ),
        migrations.RunPython(separate_manager_accounts),
    ]
