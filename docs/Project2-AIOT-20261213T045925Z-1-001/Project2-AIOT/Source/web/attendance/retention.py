"""Delete private JPEGs at capture-based deadlines while retaining original detection data."""
from datetime import timedelta
import logging
from pathlib import Path
import re

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from host.media import detection_lock, image_path
from .models import Event

logger = logging.getLogger(__name__)


def expire_images(now=None):
    now = now or timezone.now()
    deleted = 0
    candidates = Event.objects.exclude(image_key='').filter(image_expires_at__lte=now).values_list('event_id', flat=True)
    for detection_id in candidates.iterator():
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_xact_lock(%s)', [detection_lock(detection_id)])
                event = Event.objects.select_for_update().get(pk=detection_id)
                if not event.image_key or event.image_expires_at > now:
                    continue
                image_path(settings.PRIVATE_MEDIA_ROOT, event.image_key).unlink(missing_ok=True)
                event.image_key, event.image_deleted_at = '', now
                event.save(update_fields=['image_key', 'image_deleted_at'])
                deleted += 1
        except (OSError, ValueError):
            logger.error('Image expiry failed for detection %s; retained for retry', detection_id)
    return deleted


def cleanup_orphans(now=None):
    now = now or timezone.now()
    folder = Path(settings.PRIVATE_MEDIA_ROOT).resolve() / 'images'
    if not folder.exists():
        return 0
    deleted = 0
    for path in folder.iterdir():
        match = re.fullmatch(r'([a-f0-9]{64})\.jpg|\.upload-([a-f0-9]{64})-[A-Za-z0-9_-]+', path.name)
        if match is None or path.is_symlink() or not path.is_file():
            continue
        digest = match.group(1) or match.group(2)
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_xact_lock(%s)',
                                   [int.from_bytes(bytes.fromhex(digest)[:8], 'big', signed=True)])
                if path.stat().st_mtime > (now - timedelta(hours=24)).timestamp():
                    continue
                if match.group(1) and Event.objects.filter(image_key='images/' + path.name).exists():
                    continue
                path.unlink()
                deleted += 1
        except OSError:
            logger.error('Private orphan cleanup failed; retained for retry')
    return deleted
