import secrets
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from attendance.identity import bootstrap_local_admin


class Command(BaseCommand):
    help = 'Provision the local non-staff Manager account before its first face is enrolled.'

    def add_arguments(self, parser):
        parser.add_argument('--generate-password', action='store_true',
                            help='Generate and display a one-time random password after a successful commit')

    def handle(self, **options):
        password = secrets.token_urlsafe(24) if options['generate_password'] else None
        try:
            if password is None:
                password = getpass('New local admin password: ')
                if not password or password != getpass('Confirm password: '):
                    raise CommandError('Passwords are empty or do not match')
            employee = bootstrap_local_admin(password)
        except (ValueError, ValidationError) as exc:
            raise CommandError(str(exc)) from exc
        except IntegrityError as exc:
            raise CommandError('Admin account or identity conflicts; provisioning was rolled back') from exc
        finally:
            if not options['generate_password']:
                password = None
        self.stdout.write(f'Local Manager created: {employee.employee_id} / admin')
        if options['generate_password']:
            self.stdout.write(f'One-time password (save it now): {password}')
            password = None
        self.stdout.write('This account is non-staff and must enroll its face in Local Manager Mode.')
