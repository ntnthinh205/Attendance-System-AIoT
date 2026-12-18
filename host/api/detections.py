"""Strict image+metadata ingest; immutable retry identity and atomic daily aggregation."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException
import psycopg
from psycopg.rows import dict_row

from host.media import detection_digest, detection_lock, image_path, store_image, validate_jpeg

LOCAL_TZ = ZoneInfo('Asia/Ho_Chi_Minh')
logger = logging.getLogger(__name__)


def journal_receipt(media_root, metadata):
    """Keep validated, bounded metadata through a database outage."""
    directory = Path(media_root)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    entry = json.dumps({'received_at': datetime.now(timezone.utc).isoformat(), **metadata},
                       separators=(',', ':'), allow_nan=False).encode() + b'\n'
    descriptor = os.open(directory / 'edge-receipts.jsonl',
                         os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        if os.write(descriptor, entry) != len(entry):
            raise OSError('Incomplete edge receipt write')
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def set_ingest_deadlines(connection):
    connection.execute("SET LOCAL statement_timeout = '5s'")
    if connection.info.server_version >= 170000:
        connection.execute("SET LOCAL transaction_timeout = '8s'")


def detection_ack(detection_id, exclusion):
    ack = {'detection_id': detection_id, 'status': 'committed'}
    if exclusion:
        ack['attendance_exclusion'] = exclusion
    return ack


def store_detection(metadata, image, database_url, media_root, device_id):
    if not device_id:
        raise HTTPException(503, 'Configure EDGE_DEVICE_ID before accepting image detections')
    if metadata.device_id != device_id:
        raise HTTPException(403, 'Device ID does not match the authenticated device')
    try:
        image_hash = validate_jpeg(image)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc
    capture = metadata.detected_at.astimezone(timezone.utc)
    if capture > datetime.now(timezone.utc):
        raise HTTPException(400, 'Capture time is in the future')
    canonical = metadata.model_dump(mode='json')
    canonical['detected_at'] = capture.isoformat()
    payload = json.dumps(canonical, sort_keys=True, separators=(',', ':'), allow_nan=False)
    content_hash = hashlib.sha256((payload + '\n' + image_hash).encode()).hexdigest()
    key = 'images/' + detection_digest(metadata.detection_id) + '.jpg'
    expires = capture + timedelta(days=30)
    try:
        journal_receipt(media_root, canonical)
        with psycopg.connect(database_url, connect_timeout=3, row_factory=dict_row) as connection:
            set_ingest_deadlines(connection)
            connection.execute('SELECT pg_advisory_xact_lock(%s)', [detection_lock(metadata.detection_id)])
            existing = connection.execute('SELECT content_hash, attendance_exclusion FROM hybrid_events WHERE event_id=%s',
                                          [metadata.detection_id]).fetchone()
            if existing is not None:
                if existing['content_hash'] != content_hash:
                    raise HTTPException(409, 'Detection ID already exists with different content')
                return detection_ack(metadata.detection_id, existing['attendance_exclusion']), False
            snapshot = connection.execute('SELECT members FROM attendance_gallerysnapshot WHERE revision=%s',
                                          [metadata.gallery_revision]).fetchone()
            if snapshot is None:
                raise HTTPException(400, 'Unknown gallery revision')
            employee, name, exclusion = None, '', ''
            result, employee_id = metadata.result.lower(), metadata.employee_id or ''
            if metadata.result == 'Recognized':
                employee = connection.execute('SELECT id, is_active FROM attendance_employee WHERE employee_id=%s FOR UPDATE',
                                              [metadata.employee_id]).fetchone()
                member = snapshot['members'].get(metadata.employee_id)
                if member is None:
                    raise HTTPException(400, 'Employee is not a member of this gallery')
                active = employee and connection.execute('''SELECT 1 FROM attendance_employeeactivity
                    WHERE employee_id=%s AND valid_from<=%s
                      AND (valid_to>%s OR (valid_to IS NULL AND %s))''',
                                            (employee['id'], capture, capture, employee['is_active'])).fetchone()
                if active is None:
                    exclusion = 'inactive_employee'
                if employee:
                    name = member['name']
                else:
                    result, employee_id = 'unknown', ''
            now = datetime.now(timezone.utc)
            if expires > now:
                store_image(media_root, key, image)
                deleted_at = None
            else:
                image_path(media_root, key).unlink(missing_ok=True)
                key, deleted_at = '', now
            connection.execute('''INSERT INTO hybrid_events
                (event_id,device_id,employee_id,employee_name,result,source,similarity,gallery_revision,
                 detected_at,received_at,payload,identity_id,schema_version,content_hash,image_hash,
                 image_key,image_expires_at,image_deleted_at,attendance_exclusion)
                VALUES (%s,%s,%s,%s,%s,'edge',%s,%s,%s,CURRENT_TIMESTAMP,%s,%s,2,%s,%s,%s,%s,%s,%s)''',
                (metadata.detection_id, device_id, employee_id, name, result,
                 metadata.score, metadata.gallery_revision, capture, payload, employee['id'] if employee else None,
                 content_hash, image_hash, key, expires, deleted_at, exclusion))
            if employee and not exclusion:
                work_date = capture.astimezone(LOCAL_TZ).date()
                connection.execute('''INSERT INTO attendance_attendance
                    (employee_id,work_date,calculated_in,calculated_out,effective_in,effective_out,
                     detection_count,is_corrected,version) VALUES (%s,%s,%s,%s,%s,%s,1,FALSE,1)
                    ON CONFLICT (employee_id,work_date) DO UPDATE SET
                      calculated_in=LEAST(attendance_attendance.calculated_in,EXCLUDED.calculated_in),
                      calculated_out=GREATEST(attendance_attendance.calculated_out,EXCLUDED.calculated_out),
                      effective_in=CASE WHEN attendance_attendance.is_corrected THEN attendance_attendance.effective_in
                        ELSE LEAST(attendance_attendance.calculated_in,EXCLUDED.calculated_in) END,
                      effective_out=CASE WHEN attendance_attendance.is_corrected THEN attendance_attendance.effective_out
                        ELSE GREATEST(attendance_attendance.calculated_out,EXCLUDED.calculated_out) END,
                      detection_count=attendance_attendance.detection_count+1,
                      version=attendance_attendance.version+1''',
                                   (employee['id'], work_date, capture, capture, capture, capture))
            connection.execute("SELECT pg_notify('attendance_image_deadlines','')")
        # An uncertain commit keeps its image: retry resolves it; orphan cleanup is separately locked.
    except HTTPException as exc:
        logger.warning('Detection %s with gallery %s rejected: HTTP %s (%s)',
                       metadata.detection_id, metadata.gallery_revision, exc.status_code, exc.detail)
        raise
    except (psycopg.errors.QueryCanceled, psycopg.errors.TransactionTimeout, psycopg.errors.ConnectionTimeout) as exc:
        logger.warning('Detection %s exceeded the database deadline', metadata.detection_id)
        raise HTTPException(504, 'Detection save timed out; retain the queued event') from exc
    except (psycopg.Error, OSError) as exc:
        logger.error('Detection %s storage failure: %s', metadata.detection_id, type(exc).__name__)
        raise HTTPException(503, 'Detection storage unavailable; retain the queued event') from exc
    logger.info('Detection %s committed with image metadata', metadata.detection_id)
    return detection_ack(metadata.detection_id, exclusion), True
