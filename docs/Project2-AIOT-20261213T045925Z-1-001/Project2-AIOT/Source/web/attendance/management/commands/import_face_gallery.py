from django.core.management.base import BaseCommand, CommandError

from host.paths import FACES_PATH
from attendance.identity import import_face_gallery


class Command(BaseCommand):
    help = 'One-time import of existing face identities/templates; never edits initialized personnel.'

    def add_arguments(self, parser):
        parser.add_argument('--path', default=str(FACES_PATH))

    def handle(self, **options):
        try:
            result = import_face_gallery(options['path'])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Employees: {result['employees']}; templates: {result['templates']}; imported: {result['imported']}")
