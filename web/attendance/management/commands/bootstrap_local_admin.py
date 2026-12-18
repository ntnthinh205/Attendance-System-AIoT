import secrets
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from attendance.identity import bootstrap_local_admin


class Command(BaseCommand):
    help = 'Provision an independent local admin account.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='admin')
        parser.add_argument('--generate-password', action='store_true',
                            help='Generate and display a one-time random password after a successful commit')

    def handle(self, **options):
        password = secrets.token_urlsafe(24) if options['generate_password'] else None
        try:
            if password is None:
                password = getpass('New local admin password: ')
                if not password or password != getpass('Confirm password: '):
                    raise CommandError('Passwords are empty or do not match')
            admin = bootstrap_local_admin(password, options['username'])
        except (ValueError, ValidationError) as exc:
            raise CommandError(str(exc)) from exc
        except IntegrityError as exc:
            raise CommandError('Admin account conflicts; provisioning was rolled back') from exc
        finally:
            if not options['generate_password']:
                password = None
        self.stdout.write(f'Local Manager created: {admin.user.username}')
        if options['generate_password']:
            self.stdout.write(f'One-time password (save it now): {password}')
            password = None
