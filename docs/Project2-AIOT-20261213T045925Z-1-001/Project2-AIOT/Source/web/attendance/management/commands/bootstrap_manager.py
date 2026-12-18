from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError
from getpass import getpass

from attendance.identity import bootstrap_manager
from attendance.models import Employee


class Command(BaseCommand):
    help = 'Explicitly link the first enrolled Manager to an existing or newly provisioned web account.'

    def add_arguments(self, parser):
        parser.add_argument('--employee-id', required=True)
        parser.add_argument('--username', required=True)
        parser.add_argument('--create-user', action='store_true', help='Create a new dedicated non-staff account; prompts for password without echo')

    def handle(self, **options):
        password = None
        if options['create_user']:
            try:
                password = getpass('New Manager account password: ')
                if not password or password != getpass('Confirm password: '):
                    raise CommandError('Passwords are empty or do not match')
            except (EOFError, KeyboardInterrupt) as exc:
                raise CommandError('Account provisioning cancelled') from exc
        try:
            bootstrap_manager(options['employee_id'], options['username'], password=password)
        except (ValueError, ValidationError, Employee.DoesNotExist, get_user_model().DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc
        except IntegrityError as exc:
            raise CommandError('Account or identity link conflicts; provisioning was rolled back') from exc
        finally:
            password = None
        self.stdout.write('Initial Manager linked. New account created without staff privileges.' if options['create_user'] else
                          'Initial Manager linked; existing password and account flags preserved.')
