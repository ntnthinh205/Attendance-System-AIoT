"""Application factory and HTTP boundary; importing never opens the database."""
from contextlib import asynccontextmanager
from pathlib import Path
import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool

from host.gallery.database import FaceDatabase
from host.gallery.snapshot import gallery
from .schemas import AttendanceEvent, EventAck
from .storage import check_storage, store_event


def create_app(database_path, database_url, token, threshold=.5, margin=.05):
    """Application factory; importing this module never opens the production database."""
    if not isinstance(token, str) or not token or not token.isascii() or any(ord(c)<33 or ord(c)>126 for c in token):
        raise ValueError('A non-empty ASCII API token is required')
    database_path = Path(database_path)
    if not database_url:
        raise ValueError('DATABASE_URL is required; migrate the web database before starting the server')
    # Check policy at startup even when the gallery is empty.
    import math
    if not math.isfinite(threshold) or not -1 <= threshold <= 1 or not math.isfinite(margin) or not 0 <= margin <= 2:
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
        if credentials is None or credentials.scheme.lower()!='bearer' or not secrets.compare_digest(credentials.credentials.encode('utf-8'), token.encode('ascii')):
            raise HTTPException(401, 'Unauthorized', headers={'WWW-Authenticate':'Bearer'})

    @app.middleware('http')
    async def request_limits(request: Request, call_next):
        if request.method=='POST':
            try:
                length=int(request.headers.get('content-length','0'))
            except ValueError:
                return JSONResponse({'error':'Invalid Content-Length'}, status_code=400)
            if length<0 or length>32768:
                return JSONResponse({'error':'Request body exceeds 32 KB'}, status_code=413)
            body=await request.body()
            if not body or len(body)>32768:
                return JSONResponse({'error':'Expected a JSON body of at most 32 KB'}, status_code=413)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse({'error':exc.detail}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Avoid returning full biometric vectors or non-JSON NaN values in validation errors.
        details=[{key:error[key] for key in ('loc','msg','type')} for error in exc.errors()]
        return JSONResponse({'error':'Invalid request', 'details':details}, status_code=422)

    @app.get('/health', tags=['Service'])
    def health():
        return {'status':'ok', 'service':'esp32-hybrid', 'framework':'FastAPI', 'storage':'postgresql'}

    secure=[Depends(authorize)]

    @app.get('/v1/gallery', dependencies=secure, tags=['Recognition'],
             response_class=Response, responses={200:{'content':{'application/octet-stream':{}}}})
    def get_gallery():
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
        return await run_in_threadpool(store_event, await request.json(), database_path, database_url)

    return app
