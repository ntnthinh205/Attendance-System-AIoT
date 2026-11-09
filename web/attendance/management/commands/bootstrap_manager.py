from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from attendance.identity import bootstrap_manager
from attendance.models import Employee


class Command(BaseCommand):
    help = 'Explicitly link the first Manager identity to an existing active web account during deployment.'

    def add_arguments(self, parser):
        parser.add_argument('--employee-id', required=True)
        parser.add_argument('--username', required=True)

    def handle(self, **options):
        try:
            bootstrap_manager(options['employee_id'], options['username'])
        except (ValueError, Employee.DoesNotExist, get_user_model().DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write('Initial Manager linked; existing password and account flags preserved.')
