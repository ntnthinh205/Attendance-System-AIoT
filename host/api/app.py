"""Application factory and HTTP boundary; importing never opens the database."""
from contextlib import asynccontextmanager
from pathlib import Path
import hashlib
import secrets
import time
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import psycopg
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import ValidationError

from host.gallery.database import FaceDatabase
from host.gallery.snapshot import gallery
from host.gallery.model import LEGACY_MODEL, valid_model_id
from host.paths import PRIVATE_MEDIA_ROOT
from .detections import store_detection
from .gallery import publish_gallery, roster_generation
from . import manager
from .schemas import (AttendanceEvent, DetectionMetadata, EventAck, EmployeeChange,
                      ManagerAuthentication, ManagerChallenge, ManagerPasswordAuthentication,
                      ManagerPasswordRedeem, ManagerRequest)
from .storage import check_storage, store_event


def create_app(database_path, database_url, token, threshold=.5, margin=.05, *,
               device_id=None, media_root=PRIVATE_MEDIA_ROOT, model=LEGACY_MODEL):
    """Application factory; importing this module never opens the production database."""
    if not isinstance(token, str) or not token or not token.isascii() or any(ord(c)<33 or ord(c)>126 for c in token):
        raise ValueError('A non-empty ASCII API token is required')
    token_digest = hashlib.sha256(token.encode('ascii')).digest()
    database_path = Path(database_path)
    if not database_url:
        raise ValueError('DATABASE_URL is required; migrate the web database before starting the server')
    # Check policy at startup even when the gallery is empty.
    import math
    if not valid_model_id(model) or not math.isfinite(threshold) or not -1 <= threshold <= 1 or not math.isfinite(margin) or not 0 <= margin <= 2:
        raise ValueError('Invalid threshold/margin')

    @asynccontextmanager
    async def lifespan(app):
        # Django migrations own the shared schema; fail startup if PostgreSQL isn't ready.
        await run_in_threadpool(check_storage, database_url)
        yield

    app = FastAPI(title='ESP32 Device API', version='1.0.0', lifespan=lifespan,
                  description='Edge gallery distribution and idempotent attendance sync. Use Authorize with api_token from edge_config.json.')
    bearer = HTTPBearer(auto_error=False)

    def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        if credentials is None or credentials.scheme.lower()!='bearer' or not secrets.compare_digest(
                hashlib.sha256(credentials.credentials.encode('utf-8')).digest(), token_digest):
            raise HTTPException(401, 'Unauthorized', headers={'WWW-Authenticate':'Bearer'})

    def error_response(request, status, message, headers=None):
        if request.url.path == '/api/edge/detections':
            code = {400: 'invalid_payload', 401: 'invalid_device_credentials', 403: 'device_mismatch',
                    409: 'id_conflict', 413: 'payload_too_large', 415: 'unsupported_media_type',
                    422: 'invalid_payload', 503: 'storage_unavailable', 504: 'storage_timeout'}.get(status, 'request_failed')
            body = {'error': {'code': code, 'message': message}}
        else:
            body = {'error': message}
        return JSONResponse(body, status_code=status, headers={'Cache-Control': 'no-store', **(headers or {})})

    @app.middleware('http')
    async def request_limits(request: Request, call_next):
        if request.method=='POST':
            limit = 65536 if request.url.path == '/api/edge/detections' else 32768
            try:
                length=int(request.headers.get('content-length','0'))
            except ValueError:
                return error_response(request, 400, 'Invalid Content-Length')
            if length<0 or length>limit:
                return error_response(request, 413, 'Request body exceeds the endpoint limit')
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    return error_response(request, 413, 'Request body exceeds the endpoint limit')
                body.extend(chunk)
            if not body:
                return error_response(request, 413, 'Expected a bounded, non-empty request body')
            # Replay only the bounded buffer through Starlette's cached request.
            request._body = bytes(body)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        return response

    @app.exception_handler(HTTPException)
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return error_response(request, exc.status_code, exc.detail, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Avoid returning full biometric vectors or non-JSON NaN values in validation errors.
        details=[{key:error[key] for key in ('loc','msg','type')} for error in exc.errors()]
        body = {'error': 'Invalid request', 'details': details}
        if request.url.path == '/v2/manager/change':
            fields = {'employee_id': 'employee_id', 'name': 'employee_name', 'username': 'employee_username',
                      'password': 'employee_password', 'embedding': 'employee_face'}
            codes = set(fields.values())
            for error in details:
                code = error['type']
                if code not in codes:
                    code = fields.get(next(iter(error['loc'][1:]), None))
                if code:
                    body['code'] = code
                    break
        return JSONResponse(body, status_code=422)

    @app.get('/health', tags=['Service'])
    def health():
        return {'status':'ok', 'service':'esp32-hybrid', 'framework':'FastAPI', 'storage':'postgresql'}

    secure=[Depends(authorize)]

    @app.post('/v2/manager/challenge', dependencies=secure, tags=['Local Manager'])
    def manager_challenge(data: ManagerChallenge, request: Request):
        origin = 'http://' + request.client.host if request.client else ''
        if data.viewer_port is not None:
            origin = 'http://127.0.0.1'
            if data.viewer_port != 80:
                origin += f':{data.viewer_port}'
        return manager.challenge(data, database_url, device_id, origin, model=model)

    @app.post('/v2/manager/authenticate', dependencies=secure, tags=['Local Manager'])
    def manager_authenticate(data: ManagerAuthentication):
        return manager.authenticate(data, database_url, device_id, model=model)

    @app.options('/v2/manager/password-authenticate', tags=['Local Manager'])
    def manager_password_preflight(request: Request, device_id: str):
        origin = request.headers.get('origin', '')
        if not manager.password_origin_allowed(database_url, device_id, origin):
            return Response(status_code=403)
        return Response(status_code=204, headers={
            'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Methods': 'POST',
            'Access-Control-Allow-Headers': 'content-type', 'Access-Control-Allow-Private-Network': 'true',
            'Access-Control-Max-Age': '20', 'Vary': 'Origin', 'Cache-Control': 'no-store'})

    @app.post('/v2/manager/password-authenticate', tags=['Local Manager'])
    def manager_password_authenticate(data: ManagerPasswordAuthentication, request: Request):
        origin = request.headers.get('origin', '')
        allowed = manager.password_origin_allowed(database_url, data.device_id, origin)
        if not allowed:
            return JSONResponse({'error': 'Local Manager challenge origin is invalid'}, status_code=403)
        headers = {'Access-Control-Allow-Origin': origin, 'Vary': 'Origin', 'Cache-Control': 'no-store'}
        try:
            return JSONResponse(manager.authenticate_password(data, database_url, device_id, origin, model=model), headers=headers)
        except HTTPException as exc:
            return JSONResponse({'error': exc.detail}, status_code=exc.status_code, headers=headers)

    @app.post('/v2/manager/password-redeem', dependencies=secure, tags=['Local Manager'])
    def manager_password_redeem(data: ManagerPasswordRedeem):
        return manager.redeem_password_grant(data, database_url, device_id, model=model)

    @app.post('/v2/manager/employees', dependencies=secure, tags=['Local Manager'])
    def manager_employees(data: ManagerRequest):
        return manager.employees(data, database_url, device_id, model=model)

    @app.post('/v2/manager/change', dependencies=secure, tags=['Local Manager'])
    def manager_change(data: EmployeeChange):
        try:
            return manager.change_employee(data, database_url, device_id, token_digest, threshold, margin, model=model)
        except manager.EnrollmentConflict as exc:
            return JSONResponse({'error': exc.detail, 'code': exc.code}, status_code=409)

    @app.post('/v2/manager/logout', dependencies=secure, tags=['Local Manager'])
    def manager_logout(data: ManagerRequest):
        return manager.logout(data, database_url, device_id, model=model)

    @app.get('/v1/time', dependencies=secure, tags=['Service'])
    def device_time():
        return {'timestamp': int(time.time())}

    @app.get('/v2/gallery', dependencies=secure, response_class=Response, tags=['Recognition'])
    def canonical_gallery():
        try:
            binary, _ = publish_gallery(database_url, threshold, margin, model=model)
            return Response(binary, media_type='application/octet-stream')
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(503, 'Canonical gallery is not ready; initialize Employee/Face Data') from exc
        except psycopg.Error as exc:
            raise HTTPException(503, 'Canonical gallery storage unavailable') from exc

    @app.get('/v2/gallery/generation', dependencies=secure, tags=['Recognition'])
    def gallery_generation():
        try:
            return Response(roster_generation(database_url), media_type='text/plain')
        except psycopg.Error as exc:
            raise HTTPException(503, 'Canonical gallery storage unavailable') from exc

    @app.get('/v1/gallery', dependencies=secure, tags=['Recognition'],
             response_class=Response, responses={200:{'content':{'application/octet-stream':{}}}})
    def get_gallery():
        if model != LEGACY_MODEL:
            raise HTTPException(409, 'The configured model requires a canonical gallery')
        try:
            binary, _, _=gallery(FaceDatabase(database_path), threshold, margin)
            return Response(binary, media_type='application/octet-stream', headers={'Cache-Control':'no-store'})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(503, 'Face gallery unavailable') from exc

    @app.post('/v1/recognize', dependencies=secure, include_in_schema=False)
    def recognize_removed():
        raise HTTPException(410, 'Recognition must run on the Edge; update the firmware (SRS C02)')

    @app.post('/v1/events', dependencies=secure, response_model=EventAck, tags=['Attendance'])
    async def attendance(data: AttendanceEvent, request: Request):
        return await run_in_threadpool(store_event, await request.json(), database_path, database_url,
                                       media_root, data.model_dump(mode="json", include=set(AttendanceEvent.model_fields)))

    @app.post('/api/edge/detections', dependencies=secure, tags=['Attendance'])
    async def detection(request: Request):
        if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'multipart/form-data':
            raise HTTPException(415, 'Expected multipart metadata and JPEG image')
        async with request.form(max_files=1, max_fields=1, max_part_size=512) as form:
            if len(form.multi_items()) != 2 or set(form) != {'metadata', 'image'}:
                raise HTTPException(400, 'Expected exactly one metadata field and one image')
            raw, upload = form['metadata'], form['image']
            if not isinstance(raw, str) or len(raw.encode('utf-8')) > 512 or not isinstance(upload, UploadFile):
                raise HTTPException(400, 'Metadata must be UTF-8 JSON of at most 512 bytes')
            if upload.content_type != 'image/jpeg':
                raise HTTPException(415, 'Expected a JPEG image part')
            try:
                metadata = DetectionMetadata.model_validate_json(raw)
            except ValidationError as exc:
                raise HTTPException(400, 'Invalid detection metadata') from exc
            image = await upload.read(32769)
        if not 0 < len(image) <= 32768:
            raise HTTPException(413, 'JPEG must contain 1–32768 bytes')
        result, created = await run_in_threadpool(store_detection, metadata, image, database_url, media_root, device_id)
        return JSONResponse(result, status_code=201 if created else 200)

    return app
