import os
import logging
import time

from django.core.management.base import BaseCommand
from django.db.models import Min
from django.db import DatabaseError, close_old_connections
from django.utils import timezone
import psycopg

from attendance.models import Event
from attendance.retention import cleanup_orphans, expire_images


class Command(BaseCommand):
    help = 'Delete expired private JPEGs; --watch waits for capture-based deadlines and new uploads.'

    def add_arguments(self, parser):
        parser.add_argument('--watch', action='store_true')

    def handle(self, **options):
        if not options['watch']:
            self.stdout.write(f'Expired images deleted: {expire_images()}; orphans deleted: {cleanup_orphans()}')
            return
        while True:
            try:
                close_old_connections()
                with psycopg.connect(os.environ['DATABASE_URL'], autocommit=True) as listener:
                    listener.execute('LISTEN attendance_image_deadlines')
                    while True:
                        expire_images()
                        cleanup_orphans()
                        next_expiry = Event.objects.exclude(image_key='').aggregate(deadline=Min('image_expires_at'))['deadline']
                        remaining = (next_expiry - timezone.now()).total_seconds() if next_expiry else 60.
                        # Past-due rows mean a deletion failed: retry without a busy loop or false success.
                        delay = min(60., remaining) if remaining > 0 else 5.
                        for _ in listener.notifies(timeout=delay, stop_after=1):
                            break
            except (psycopg.Error, DatabaseError):
                logging.getLogger(__name__).error('Retention database connection failed; reconnecting')
                time.sleep(5)
