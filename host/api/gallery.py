"""Publish one complete, versioned Employee/Face Data snapshot from PostgreSQL."""
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from host.gallery.snapshot import canonical_snapshot
from host.gallery.model import LEGACY_MODEL


def roster_generation(database_url):
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        connection.execute("SET LOCAL statement_timeout = '1s'")
        return str(connection.execute('SELECT generation FROM attendance_roster_generation').fetchone()[0])


def publish_gallery(database_url, threshold=.5, margin=.05, *, model=LEGACY_MODEL):
    with psycopg.connect(database_url, connect_timeout=5, row_factory=dict_row) as connection:
        connection.execute("SET LOCAL statement_timeout = '5s'")
        connection.execute('SELECT pg_advisory_xact_lock(%s)', [731946025])
        return publish_locked_gallery(connection, threshold, margin, model=model)


def publish_locked_gallery(connection, threshold, margin, *, model=LEGACY_MODEL):
    """Caller holds the roster advisory lock; publish in the Employee transaction."""
    people = connection.execute('''SELECT e.employee_id, e.name, e.role, e.version,
            t.version AS template_version, t.embedding
            FROM attendance_employee e LEFT JOIN attendance_facetemplate t
                ON t.employee_id=e.id AND t.is_active AND t.model=%s
            WHERE e.is_active AND e.recognition_enabled ORDER BY e.employee_id''', [model]).fetchall()
    if any(person['embedding'] is None for person in people):
        raise ValueError('An active Employee has no template; refusing a partial snapshot')
    if model != LEGACY_MODEL and not any(person['role'] == 'manager' for person in people):
        raise ValueError('Custom attendance requires a Manager face')
    binary, members, revision = canonical_snapshot(people, threshold, margin, model=model)
    connection.execute('''INSERT INTO attendance_gallerysnapshot (revision,"binary",members,created_at)
            VALUES (%s,%s,%s,CURRENT_TIMESTAMP) ON CONFLICT (revision) DO NOTHING''',
                       (revision, binary, Jsonb(members)))
    return binary, revision
