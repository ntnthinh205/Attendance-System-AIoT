"""PostgreSQL transaction boundary: commit before ACK, exact-payload retries."""
from datetime import datetime, timezone
import json

from fastapi import HTTPException
import psycopg

from host.gallery.database import FaceDatabase
from .detections import journal_receipt, set_ingest_deadlines


def check_storage(database_url):
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        connection.execute('SELECT event_id, event_type, result FROM hybrid_events LIMIT 0')


def store_event(data, database_path, database_url, media_root=None, receipt=None):
    result = data.get('result', 'recognized')
    if (result == 'recognized') != bool(data['employee_id']):
        raise HTTPException(400, 'Recognized requires Employee ID; Unknown requires an empty Employee ID')
    # Preserve the exact received JSON types/extra fields for compatibility with queued events
    # including integer similarity values and fields queued by older firmware.
    try:
        payload=json.dumps(data, sort_keys=True, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, 'Event must contain finite JSON values') from exc
    detected_at = None
    if data.get('timestamp') is not None and data.get('time_quality') != 'unsynced':
        detected_at = datetime.fromtimestamp(data['timestamp'], timezone.utc)
        if detected_at > datetime.now(timezone.utc):
            raise HTTPException(400, 'Event timestamp is in the future')
    # Enrollment remains in faces.json; an unavailable gallery must not discard queued events.
    employee_name = ''
    try:
        employee_name = next((p['name'] for p in FaceDatabase(database_path).people()
                              if p['id'] == data['employee_id']), '')
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        if receipt is not None:
            journal_receipt(media_root, receipt)
        with psycopg.connect(database_url, connect_timeout=3) as connection:
            set_ingest_deadlines(connection)
            connection.execute('''INSERT INTO hybrid_events
                (event_id, device_id, employee_id, employee_name, result, source, event_type, similarity,
                 gallery_revision, detected_at, received_at, payload)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP,%s)
                ON CONFLICT (event_id) DO NOTHING''',
                (data['event_id'], data['device_id'], data['employee_id'], employee_name, result,
                 data['source'], data.get('event_type'), data['similarity'], data['gallery_revision'], detected_at, payload))
            existing=connection.execute('SELECT payload FROM hybrid_events WHERE event_id=%s', (data['event_id'],)).fetchone()
            if existing[0]!=payload:
                raise HTTPException(409,'Event ID conflict')
        # Leaving the connection context commits; never ACK before it succeeds.
    except (psycopg.errors.QueryCanceled, psycopg.errors.TransactionTimeout, psycopg.errors.ConnectionTimeout) as exc:
        raise HTTPException(504, 'Attendance save timed out; retain the queued event') from exc
    except (psycopg.Error, OSError) as exc:
        raise HTTPException(503,'Attendance storage unavailable') from exc
    return {'ack':data['event_id']}
