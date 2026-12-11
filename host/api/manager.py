"""Device-only Manager authority. Face matching stays on the authenticated Edge."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets

from django.contrib.auth.hashers import PBKDF2PasswordHasher
from fastapi import HTTPException
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from host.gallery.database import normalized
from host.gallery.model import LEGACY_MODEL
from .gallery import publish_locked_gallery

MANAGER_SESSION_IDLE_SECONDS = 600
CUSTOM_MANAGER_SESSION_IDLE_SECONDS = 180


class EnrollmentConflict(HTTPException):
    def __init__(self, code, message):
        super().__init__(409, message)
        self.code = code


def digest(value):
    return hashlib.sha256(value.encode('ascii')).hexdigest()


@contextmanager
def transaction(database_url, device_id, expected_device):
    if not expected_device:
        raise HTTPException(503, 'Edge identity is not configured')
    if device_id != expected_device:
        raise HTTPException(403, 'Device identity mismatch')
    try:
        with psycopg.connect(database_url, connect_timeout=5, row_factory=dict_row) as connection:
            connection.execute("SET LOCAL statement_timeout = '5s'")
            # All identity writers use the same lock, including initial provisioning.
            connection.execute('SELECT pg_advisory_xact_lock(%s)', [731946025])
            yield connection, datetime.now(timezone.utc)
    except psycopg.errors.UniqueViolation as exc:
        if exc.diag.constraint_name == 'auth_user_username_key':
            raise EnrollmentConflict('duplicate_username', 'Username already exists') from exc
        raise HTTPException(409, 'Employee ID, username or operation ID already exists') from exc
    except psycopg.Error as exc:
        raise HTTPException(503, 'Manager storage unavailable; no success can be confirmed') from exc


def session_row(connection, device_id):
    return connection.execute('SELECT * FROM attendance_devicemanagersession WHERE device_id=%s FOR UPDATE',
                              [device_id]).fetchone()


def authorize_session(connection, row, token, now, *, model=LEGACY_MODEL):
    if not row or row['auth_model'] != model or not token or not row['token_hash'] or row['expires_at'] <= now or not secrets.compare_digest(
            row['token_hash'], digest(token)):
        raise HTTPException(401, 'Manager session missing or expired; authenticate at the Edge')
    manager = connection.execute('''SELECT e.* FROM attendance_employee e
        JOIN auth_user u ON u.id=e.user_id
        WHERE e.id=%s AND e.is_active AND e.role='manager' AND u.is_active FOR UPDATE OF e''',
                                 [row['manager_id']]).fetchone()
    if not manager:
        raise HTTPException(403, 'Manager authority is no longer active')
    return manager


def touch(connection, device_id, now, *, model=LEGACY_MODEL):
    idle_seconds = MANAGER_SESSION_IDLE_SECONDS if model == LEGACY_MODEL else CUSTOM_MANAGER_SESSION_IDLE_SECONDS
    connection.execute('UPDATE attendance_devicemanagersession SET expires_at=%s WHERE device_id=%s',
                       [now + timedelta(seconds=idle_seconds), device_id])


def challenge(data, database_url, expected_device, challenge_origin, *, model=LEGACY_MODEL):
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        row = session_row(connection, data.device_id)
        if data.purpose == 'delete':
            authorize_session(connection, row, data.session_token, now, model=model)
            target = connection.execute('SELECT version FROM attendance_employee WHERE employee_id=%s AND is_active',
                                        [data.target_id]).fetchone()
            if not target or target['version'] != data.target_version:
                raise HTTPException(409, 'Deletion target changed; refresh before confirming')
            touch(connection, data.device_id, now, model=model)
        nonce = secrets.token_urlsafe(32)
        connection.execute('''INSERT INTO attendance_devicemanagersession
            (device_id, manager_id, token_hash, expires_at, challenge_hash, challenge_expires_at,
             purpose, target_id, target_version, delete_proof_hash, password_failures, password_locked_until,
             challenge_origin, password_grant_hash, password_grant_expires)
            VALUES (%s,NULL,'',%s,%s,%s,%s,%s,%s,'',0,NULL,%s,'',NULL)
            ON CONFLICT (device_id) DO UPDATE SET challenge_hash=EXCLUDED.challenge_hash,
            challenge_expires_at=EXCLUDED.challenge_expires_at, purpose=EXCLUDED.purpose,
            target_id=EXCLUDED.target_id, target_version=EXCLUDED.target_version, delete_proof_hash='',
            challenge_origin=EXCLUDED.challenge_origin,password_grant_hash='',password_grant_expires=NULL,
            token_hash=CASE WHEN EXCLUDED.purpose='login' THEN '' ELSE attendance_devicemanagersession.token_hash END,
            manager_id=CASE WHEN EXCLUDED.purpose='login' THEN NULL ELSE attendance_devicemanagersession.manager_id END''',
            [data.device_id, now, digest(nonce), now + timedelta(seconds=120), data.purpose,
             data.target_id or '', data.target_version or 0, challenge_origin])
    return {'challenge': nonce, 'expires_in': 120, 'purpose': data.purpose}


def authenticate(data, database_url, expected_device, *, model=LEGACY_MODEL):
    idle_seconds = MANAGER_SESSION_IDLE_SECONDS if model == LEGACY_MODEL else CUSTOM_MANAGER_SESSION_IDLE_SECONDS
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        row = session_row(connection, data.device_id)
        if not row or row['challenge_expires_at'] <= now or not row['challenge_hash'] or not secrets.compare_digest(
                row['challenge_hash'], digest(data.challenge)):
            raise HTTPException(401, 'Face challenge expired or already used')
        if row['purpose'] == 'delete':
            current = authorize_session(connection, row, data.session_token, now, model=model)
            if current['employee_id'] != data.employee_id:
                raise HTTPException(403, 'The same Manager must reauthenticate for deletion')
        elif row['purpose'] != 'login' or data.session_token is not None:
            raise HTTPException(401, 'Invalid authentication purpose')
        manager = connection.execute('''SELECT e.id, e.version, t.version AS template_version
            FROM attendance_employee e JOIN attendance_facetemplate t ON t.employee_id=e.id AND t.is_active
            JOIN auth_user u ON u.id=e.user_id
            WHERE e.employee_id=%s AND t.model=%s AND e.is_active AND e.role='manager' AND u.is_active FOR UPDATE OF e''',
                                     [data.employee_id, model]).fetchone()
        snapshot = connection.execute('SELECT members FROM attendance_gallerysnapshot WHERE revision=%s',
                                      [data.gallery_revision]).fetchone()
        member = snapshot['members'].get(data.employee_id) if snapshot else None
        if not manager or not member or member.get('model', LEGACY_MODEL) != model or member.get('role') != 'manager' or any(
                manager[key] != value or member.get(key) != value for key, value in
                (('version', data.employee_version), ('template_version', data.template_version))):
            raise HTTPException(403, 'Manager face authority changed; synchronize the gallery and retry')
        token = secrets.token_urlsafe(32)
        deleting = row['purpose'] == 'delete'
        connection.execute('''UPDATE attendance_devicemanagersession SET manager_id=%s,
            token_hash=%s, expires_at=%s, challenge_hash='', delete_proof_hash=%s, auth_model=%s WHERE device_id=%s''',
            [manager['id'], row['token_hash'] if deleting else digest(token),
             now + timedelta(seconds=idle_seconds),
             digest(token) if deleting else '', model, data.device_id])
    return {'delete_proof' if deleting else 'session_token': token,
            'expires_in': max(0, int((row['challenge_expires_at'] - now).total_seconds()))
                if deleting else idle_seconds,
            'manager_id': data.employee_id}


def password_origin_allowed(database_url, device_id, origin):
    """Allow browser password submission only from this device's live local page."""
    if not origin:
        return False
    try:
        with psycopg.connect(database_url, connect_timeout=5, row_factory=dict_row) as connection:
            row = connection.execute('''SELECT challenge_origin,challenge_expires_at,challenge_hash,purpose
                FROM attendance_devicemanagersession WHERE device_id=%s''', [device_id]).fetchone()
        return bool(row and row['challenge_origin'] == origin and row['challenge_hash'] and
                    row['challenge_expires_at'] > datetime.now(timezone.utc) and row['purpose'] in ('login', 'delete'))
    except psycopg.Error:
        return False


def authenticate_password(data, database_url, expected_device, origin):
    """Verify the Manager account over browser HTTPS and return a one-use Edge grant."""
    result = None
    status = None
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        row = session_row(connection, data.device_id)
        valid_challenge = bool(row and row['challenge_expires_at'] > now and row['challenge_hash'] and
                               secrets.compare_digest(row['challenge_hash'], digest(data.challenge)))
        if not valid_challenge or row['purpose'] not in ('login', 'delete'):
            status = 401
        elif origin != row['challenge_origin']:
            status = 403
        elif row['password_locked_until'] and row['password_locked_until'] > now:
            connection.execute('UPDATE attendance_devicemanagersession SET challenge_hash=\'\' WHERE device_id=%s',
                               [data.device_id])
            status = 429
        else:
            current = None
            if row['purpose'] == 'delete':
                current = authorize_session(connection, row, data.session_token, now)
            account = connection.execute('''SELECT e.id,e.employee_id,u.password
                FROM attendance_employee e JOIN auth_user u ON u.id=e.user_id
                WHERE u.username=%s AND u.is_active AND e.is_active AND e.role='manager' FOR UPDATE OF e''',
                                         [data.username]).fetchone()
            valid_password = False
            if account:
                try:
                    valid_password = PBKDF2PasswordHasher().verify(data.password, account['password'])
                except (TypeError, ValueError):
                    valid_password = False
            if not account or not valid_password or (current and current['id'] != account['id']):
                failures = min(255, row['password_failures'] + 1)
                locked_until = now + timedelta(minutes=5) if failures >= 5 else None
                connection.execute('''UPDATE attendance_devicemanagersession
                    SET password_failures=%s,password_locked_until=%s,
                    challenge_hash=CASE WHEN %s THEN '' ELSE challenge_hash END
                    WHERE device_id=%s''', [failures, locked_until, failures >= 5, data.device_id])
                status = 429 if failures >= 5 else 401
            else:
                grant = secrets.token_urlsafe(32)
                connection.execute('''UPDATE attendance_devicemanagersession SET manager_id=%s,
                    challenge_hash='',password_grant_hash=%s,password_grant_expires=%s,
                    password_failures=0,password_locked_until=NULL WHERE device_id=%s''',
                    [account['id'], digest(grant), now + timedelta(seconds=30), data.device_id])
                result = {'grant': grant, 'expires_in': 30}
    if status == 429:
        raise HTTPException(429, 'Too many failed Manager password attempts; wait five minutes')
    if status:
        raise HTTPException(status, 'Manager account or password is invalid')
    return result


def redeem_password_grant(data, database_url, expected_device):
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        row = session_row(connection, data.device_id)
        if not row or not row['password_grant_hash'] or not row['password_grant_expires'] or \
                row['password_grant_expires'] <= now or not secrets.compare_digest(
                    row['password_grant_hash'], digest(data.grant)):
            raise HTTPException(401, 'Manager password grant expired or already used')
        deleting = row['purpose'] == 'delete'
        if deleting and (row['auth_model'] != LEGACY_MODEL or not row['token_hash'] or row['expires_at'] <= now):
            raise HTTPException(401, 'Manager session missing or expired; authenticate again')
        manager = connection.execute(
            '''SELECT e.id,e.employee_id FROM attendance_employee e JOIN auth_user u ON u.id=e.user_id
               WHERE e.id=%s AND e.is_active AND e.role='manager' AND u.is_active FOR UPDATE OF e''',
            [row['manager_id']]).fetchone()
        if not manager:
            raise HTTPException(403, 'Manager authority is no longer active')
        token = secrets.token_urlsafe(32)
        connection.execute('''UPDATE attendance_devicemanagersession SET
            token_hash=%s,expires_at=%s,delete_proof_hash=%s,password_grant_hash='',password_grant_expires=NULL,
            auth_model=%s
            WHERE device_id=%s''', [row['token_hash'] if deleting else digest(token),
                                   now + timedelta(seconds=MANAGER_SESSION_IDLE_SECONDS),
                                   digest(token) if deleting else '', LEGACY_MODEL, data.device_id])
    return {'delete_proof' if deleting else 'session_token': token,
            'expires_in': max(0, int((row['challenge_expires_at'] - now).total_seconds()))
                if deleting else MANAGER_SESSION_IDLE_SECONDS,
            'manager_id': manager['employee_id']}


def employees(data, database_url, expected_device, *, model=LEGACY_MODEL):
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        authorize_session(connection, session_row(connection, data.device_id), data.session_token, now, model=model)
        people = connection.execute('''SELECT e.employee_id,e.name,e.role,e.version,e.recognition_enabled,u.username
            FROM attendance_employee e LEFT JOIN auth_user u ON u.id=e.user_id
            WHERE e.is_active ORDER BY e.employee_id''').fetchall()
        touch(connection, data.device_id, now, model=model)
    return {'employees': people}


def logout(data, database_url, expected_device, *, model=LEGACY_MODEL):
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        authorize_session(connection, session_row(connection, data.device_id), data.session_token, now, model=model)
        connection.execute('''UPDATE attendance_devicemanagersession SET token_hash='', challenge_hash='',
            delete_proof_hash='',password_grant_hash='',password_grant_expires=NULL,
            expires_at=%s WHERE device_id=%s''', [now, data.device_id])
    return {'status': 'closed'}


def change_employee(data, database_url, expected_device, fingerprint_key, threshold, margin, *, model=LEGACY_MODEL):
    if data.action != 'delete' and data.model != model:
        raise HTTPException(409, 'Face model differs from the configured gallery')
    payload = data.model_dump(exclude={'session_token', 'delete_proof'})
    content_hash = hmac.new(fingerprint_key, json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                                      ensure_ascii=False).encode(), hashlib.sha256).hexdigest()
    # Use Django's installed hasher without configuring a second ORM/database in this process.
    hasher = PBKDF2PasswordHasher()
    password_hash = hasher.encode(data.password, hasher.salt()) if data.action == 'create' else None
    with transaction(database_url, data.device_id, expected_device) as (connection, now):
        session = session_row(connection, data.device_id)
        # Match the attendance/correction writers' ascending Employee lock order.
        connection.execute('''SELECT id FROM attendance_employee WHERE id=%s OR employee_id=%s
            ORDER BY id FOR UPDATE''', [session['manager_id'] if session else None, data.employee_id]).fetchall()
        manager = authorize_session(connection, session, data.session_token, now, model=model)
        previous = connection.execute('SELECT * FROM attendance_manageroperation WHERE operation_id=%s',
                                      [data.operation_id]).fetchone()
        if previous:
            if previous['device_id'] != data.device_id or previous['manager_id'] != manager['id'] or not secrets.compare_digest(
                    previous['content_hash'], content_hash):
                raise HTTPException(409, 'Operation ID already committed with different content or authority')
            touch(connection, data.device_id, now, model=model)
            return previous['result']
        target = connection.execute('SELECT * FROM attendance_employee WHERE employee_id=%s FOR UPDATE',
                                    [data.employee_id]).fetchone()
        if data.action == 'create':
            if target:
                raise EnrollmentConflict('duplicate_employee_id', 'Employee ID already exists, including preserved inactive identities')
            count = connection.execute('''SELECT count(*) AS count FROM attendance_employee
                WHERE is_active AND recognition_enabled''').fetchone()['count']
            if count >= 50:
                raise EnrollmentConflict('gallery_full', 'The active gallery is limited to 50 employees')
        elif not target or not target['is_active'] or target['version'] != data.expected_version:
            raise HTTPException(409, 'Employee changed; refresh before retrying')
        if target and target['id'] == manager['id'] and (data.action == 'delete' or data.role != 'manager'):
            raise HTTPException(409, 'A Manager cannot delete or demote their own active session identity')
        if target and target['role'] == 'manager' and (data.action == 'delete' or data.role != 'manager'):
            remaining = connection.execute('''SELECT count(*) AS count FROM attendance_employee e
                JOIN auth_user u ON u.id=e.user_id WHERE e.is_active AND e.role='manager'
                AND u.is_active AND e.id<>%s''', [target['id']]).fetchone()['count']
            if not remaining:
                raise HTTPException(409, 'At least one active Manager account must remain')
        if data.action == 'update' and data.role == 'manager' and not connection.execute(
                'SELECT id FROM auth_user WHERE id=%s AND is_active', [target['user_id']]).fetchone():
            raise HTTPException(409, 'An active linked account is required before granting Manager authority')
        if data.action == 'update' and not target['recognition_enabled'] and (
                target['role'] != 'manager' or data.role != 'manager'):
            raise HTTPException(409, 'The password-provisioned Manager must enroll a face before changing role')
        if data.action == 'delete':
            if (session['purpose'] != 'delete' or session['target_id'] != data.employee_id or
                    session['target_version'] != data.expected_version or session['challenge_expires_at'] <= now or
                    not session['delete_proof_hash'] or not secrets.compare_digest(session['delete_proof_hash'], digest(data.delete_proof))):
                raise HTTPException(401, 'Deletion requires fresh face reauthentication for this exact version')
            connection.execute('''UPDATE attendance_employee SET is_active=FALSE, version=version+1 WHERE id=%s''', [target['id']])
            connection.execute('UPDATE attendance_facetemplate SET is_active=FALSE WHERE employee_id=%s AND is_active', [target['id']])
            connection.execute('UPDATE attendance_employeeactivity SET valid_to=%s WHERE employee_id=%s AND valid_to IS NULL',
                               [now, target['id']])
            if target['user_id']:
                connection.execute('UPDATE auth_user SET is_active=FALSE WHERE id=%s', [target['user_id']])
            connection.execute("UPDATE attendance_devicemanagersession SET delete_proof_hash='',challenge_hash='' WHERE device_id=%s", [data.device_id])
            version = target['version'] + 1
        else:
            vector = normalized(data.embedding)
            others = connection.execute('''SELECT e.employee_id,t.embedding FROM attendance_employee e
                JOIN attendance_facetemplate t ON t.employee_id=e.id AND t.is_active
                WHERE e.is_active AND e.employee_id<>%s AND t.model=%s''', [data.employee_id, model]).fetchall()
            if any(sum(a * b for a, b in zip(vector, normalized(other['embedding']))) >= threshold for other in others):
                raise EnrollmentConflict('duplicate_face', 'Face overlaps another active identity; no changes were committed')
            if data.action == 'create':
                user = connection.execute('''INSERT INTO auth_user
                    (password,last_login,is_superuser,username,first_name,last_name,email,is_staff,is_active,date_joined)
                    VALUES (%s,NULL,FALSE,%s,'','','',FALSE,TRUE,%s) RETURNING id''',
                    [password_hash, data.username, now]).fetchone()
                target = connection.execute('''INSERT INTO attendance_employee
                    (employee_id,name,role,user_id,is_active,version,created_at,recognition_enabled)
                    VALUES (%s,%s,%s,%s,TRUE,1,%s,TRUE) RETURNING *''',
                    [data.employee_id, data.name, data.role, user['id'], now]).fetchone()
                connection.execute('''INSERT INTO attendance_employeeactivity (employee_id,valid_from,valid_to)
                    VALUES (%s,%s,NULL)''', [target['id'], now])
                template_version, version = 1, 1
            else:
                active = connection.execute('''SELECT version FROM attendance_facetemplate
                    WHERE employee_id=%s AND is_active''', [target['id']]).fetchone()
                if not active and not target['recognition_enabled']:
                    count = connection.execute('''SELECT count(*) AS count FROM attendance_employee
                        WHERE is_active AND recognition_enabled''').fetchone()['count']
                    if count >= 50:
                        raise EnrollmentConflict('gallery_full', 'The active gallery is limited to 50 templates')
                    template_version, version = 1, target['version'] + 1
                    connection.execute('''UPDATE attendance_employee SET name=%s,role=%s,version=%s,
                        recognition_enabled=TRUE WHERE id=%s''', [data.name, data.role, version, target['id']])
                elif not active or active['version'] >= 0xffffffff:
                    raise HTTPException(409, 'Active template version is missing or exhausted')
                else:
                    template_version, version = active['version'] + 1, target['version'] + 1
                    connection.execute('UPDATE attendance_facetemplate SET is_active=FALSE WHERE employee_id=%s AND is_active', [target['id']])
                    connection.execute('UPDATE attendance_employee SET name=%s,role=%s,version=%s WHERE id=%s',
                                       [data.name, data.role, version, target['id']])
            connection.execute('''INSERT INTO attendance_facetemplate
                (employee_id,model,dimensions,embedding,version,is_active,created_at)
                VALUES (%s,%s,512,%s,%s,TRUE,%s)''', [target['id'], model, vector, template_version, now])
        _, revision = publish_locked_gallery(connection, threshold, margin, model=model)
        result = {'operation_id': data.operation_id, 'employee_id': data.employee_id, 'version': version,
                  'status': 'committed', 'gallery_revision': revision, 'cache_applied': False}
        connection.execute('''INSERT INTO attendance_manageroperation
            (operation_id,device_id,manager_id,content_hash,result,created_at) VALUES (%s,%s,%s,%s,%s,%s)''',
            [data.operation_id, data.device_id, manager['id'], content_hash, Jsonb(result), now])
        touch(connection, data.device_id, now, model=model)
    return result
