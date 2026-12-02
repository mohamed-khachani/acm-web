"""Small registration API. Run from project root: uvicorn backend.main:app."""
import hashlib
import logging
import os
import sqlite3
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from backend import verification
from backend import csv_export

DB_PATH = Path(os.getenv('DATABASE_PATH', 'backend/data/registrations.sqlite3'))
ALLOWED_INTERESTS = {'hardware', 'ciberseguridad', 'desarrollo-web', 'inteligencia-artificial', 'programacion-competitiva', 'astronomia-ingenieria', 'impresion-3d'}


def connect():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS inscriptions (
            reference TEXT PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE, studies TEXT NOT NULL,
            interests TEXT NOT NULL, message TEXT NOT NULL, consent_version TEXT NOT NULL,
            created_at TEXT NOT NULL)''')
        verification.create_table(db)
    csv_export.sync(DB_PATH)
    DB_PATH.chmod(0o600)


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title='ACM-UPM · Inscripciones', version='1.0.0', lifespan=lifespan,
              docs_url='/api/docs' if os.getenv('ENABLE_API_DOCS') == '1' else None, redoc_url=None, openapi_url=None)
origins = [v.strip() for v in os.getenv('ALLOWED_ORIGINS', 'http://127.0.0.1:4321,http://localhost:4321').split(',') if v.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=['POST', 'GET'], allow_headers=['Content-Type'])
attempts = defaultdict(deque)
rate_lock = Lock()


class Inscription(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=120)
    email: EmailStr = Field(max_length=254)
    studies: str = Field(min_length=2, max_length=160)
    interests: list[str] = Field(default_factory=list, max_length=7)
    message: str = Field(default='', max_length=1500)
    consent: Literal[True]
    website: str = Field(default='', max_length=200)
    verification_token: str = Field(default='', max_length=100)
    language: str = Field(default='es', pattern='^(es|en)$')

    @field_validator('interests')
    @classmethod
    def known_interests(cls, values):
        if any(value not in ALLOWED_INTERESTS for value in values):
            raise ValueError('Grupo de interés no válido')
        return list(dict.fromkeys(values))


@app.middleware('http')
async def request_limits(request: Request, call_next):
    from starlette.responses import JSONResponse
    if request.url.path.startswith('/api/inscriptions') and request.method == 'POST':
        origin = request.headers.get('origin')
        if origin and origin not in origins:
            return JSONResponse({'detail': 'Origen no permitido.'}, status_code=403)
        size = 0
        chunks = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > 16384:
                return JSONResponse({'detail': 'Solicitud demasiado grande.'}, status_code=413)
            chunks.append(chunk)
        request._body = b''.join(chunks)
        # Do not trust client-supplied forwarding headers. Configure proxy trust at Uvicorn.
        key = hashlib.sha256((request.client.host if request.client else 'unknown').encode()).hexdigest()
        now = time.monotonic()
        with rate_lock:
            for stale in list(attempts):
                if not attempts[stale] or now - attempts[stale][-1] > 600:
                    del attempts[stale]
            queue = attempts[key]
            while queue and now - queue[0] > 600:
                queue.popleft()
            if len(queue) >= 10:
                return JSONResponse({'detail': 'Demasiados intentos. Espera unos minutos antes de volver a intentarlo.'}, status_code=429, headers={'Retry-After': '600'})
            queue.append(now)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/api/health')
def health():
    with connect() as db:
        db.execute('SELECT 1')
    return {'status': 'ok'}


@app.post('/api/inscriptions', status_code=201)
def register(data: Inscription):
    import json
    if data.website:
        raise HTTPException(400, 'No se ha podido procesar la solicitud.')
    reference = 'ACM-' + uuid.uuid4().hex[:12].upper()
    try:
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            verification.consume_verification(db, data.verification_token, str(data.email).lower())
            db.execute('''INSERT INTO inscriptions
                (reference, first_name, last_name, email, studies, interests, message, consent_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (reference, data.first_name, data.last_name, str(data.email).lower(), data.studies,
                 json.dumps(data.interests, ensure_ascii=False), data.message, '2026-12-02', datetime.now(timezone.utc).isoformat()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'Ya existe una inscripción con este correo. Si necesitas modificarla, escribe a acm@alumnos.fi.upm.es.')
    except sqlite3.OperationalError:
        raise HTTPException(503, 'No podemos guardar la solicitud ahora. Inténtalo de nuevo en unos minutos.')
    try:
        csv_export.sync(DB_PATH)
    except (OSError, sqlite3.Error, ValueError):
        logging.exception('No se pudo actualizar el CSV; se reintentará con la próxima inscripción o reinicio')
    return {'reference': reference, 'message': 'Inscripción guardada correctamente.'}


@app.post('/api/inscriptions/request-code')
def request_email_code(data: verification.CodeRequest):
    return verification.request_code(data, connect)


@app.post('/api/inscriptions/verify-code')
def verify_email_code(data: verification.CodeVerification):
    return verification.verify_code(data, connect)
