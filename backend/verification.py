"""Email challenges persisted in SQLite; no verification codes in API responses or logs."""
import hashlib
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CodeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    email: EmailStr = Field(max_length=254)
    website: str = Field(default='', max_length=200)
    language: str = Field(default='es', pattern='^(es|en)$')


class CodeVerification(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    email: EmailStr = Field(max_length=254)
    token: str = Field(min_length=30, max_length=100)
    code: str = Field(pattern=r'^\d{6}$')
    language: str = Field(default='es', pattern='^(es|en)$')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def create_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS email_challenges (
        token_hash TEXT PRIMARY KEY, email TEXT NOT NULL, code_hash TEXT NOT NULL,
        created_at REAL NOT NULL, expires_at REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        verified_at REAL, consumed INTEGER NOT NULL DEFAULT 0)''')
    db.execute('CREATE INDEX IF NOT EXISTS challenge_email ON email_challenges(email, created_at)')


def send_code(email, code, language):
    host = os.getenv('SMTP_HOST')
    sender = os.getenv('SMTP_FROM')
    if not host or not sender:
        raise HTTPException(503, 'El envío de correo no está configurado. Contacta con la asociación.')
    message = EmailMessage()
    message['From'] = sender
    message['To'] = email
    message['Subject'] = f'{code} · ' + ('Verify your email · ACM-UPM' if language == 'en' else 'Confirma tu correo · ACM-UPM')
    message.set_content(
        f'Your ACM-UPM verification code is: {code}\n\nIt expires in 10 minutes. If you did not request it, ignore this email.\n\nACM-UPM · Universidad Politécnica de Madrid'
        if language == 'en' else
        f'Tu código de confirmación de ACM-UPM es: {code}\n\nCaduca en 10 minutos. Si no lo has solicitado, ignora este correo.\n\nACM-UPM · Universidad Politécnica de Madrid'
    )
    security = os.getenv('SMTP_SECURITY', 'starttls')
    if security not in {'ssl', 'starttls', 'plain'} or (security == 'plain' and host not in {'localhost', '127.0.0.1'}):
        raise HTTPException(503, 'No hemos podido enviar el código. Inténtalo más tarde.')
    try:
        port = int(os.getenv('SMTP_PORT', '465' if security == 'ssl' else '587'))
        factory = smtplib.SMTP_SSL if security == 'ssl' else smtplib.SMTP
        options = {'context': ssl.create_default_context()} if security == 'ssl' else {}
        with factory(host, port, timeout=12, **options) as smtp:
            if security == 'starttls':
                smtp.starttls(context=ssl.create_default_context())
            if os.getenv('SMTP_USER'):
                smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError, KeyError):
        raise HTTPException(503, 'No hemos podido enviar el código. Inténtalo más tarde.') from None


def request_code(data, connect):
    if data.website:
        raise HTTPException(400, 'No se ha podido procesar la solicitud.')
    email = str(data.email).lower()
    now = time.time()
    token = secrets.token_urlsafe(32)
    code = f'{secrets.randbelow(1000000):06d}'
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM email_challenges WHERE created_at < ?', (now - 86400,))
        latest = db.execute('SELECT MAX(created_at), COUNT(*) FROM email_challenges WHERE email = ? AND created_at > ?', (email, now - 3600)).fetchone()
        if latest[0] is not None and latest[0] > now - 60:
            raise HTTPException(429, 'Espera un minuto antes de pedir otro código.', headers={'Retry-After': '60'})
        if latest[1] >= 5:
            raise HTTPException(429, 'Demasiados intentos. Espera unos minutos antes de volver a intentarlo.', headers={'Retry-After': '3600'})
        db.execute('INSERT INTO email_challenges (token_hash, email, code_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)', (digest(token), email, digest(token + code), now, now + 600))
    try:
        send_code(email, code, data.language)
    except HTTPException:
        with connect() as db:
            db.execute('DELETE FROM email_challenges WHERE token_hash = ?', (digest(token),))
        raise
    with connect() as db:
        db.execute('UPDATE email_challenges SET expires_at = ?, consumed = 1 WHERE email = ? AND token_hash != ?', (now, email, digest(token)))
    return {'token': token, 'expires_in': 600}


def verify_code(data, connect):
    error = None
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        item = db.execute('SELECT * FROM email_challenges WHERE token_hash = ?', (digest(data.token),)).fetchone()
        if not item or item['email'] != str(data.email).lower() or item['expires_at'] < time.time() or item['consumed'] or item['verified_at'] is not None:
            error = 'El código no es válido o ha caducado.'
        elif item['attempts'] >= 5:
            error = 'Has agotado los intentos. Solicita un nuevo código.'
        else:
            db.execute('UPDATE email_challenges SET attempts = attempts + 1 WHERE token_hash = ?', (digest(data.token),))
            if not secrets.compare_digest(item['code_hash'], digest(data.token + data.code)):
                error = 'El código no es válido o ha caducado.'
            else:
                db.execute('UPDATE email_challenges SET verified_at = ? WHERE token_hash = ?', (time.time(), digest(data.token)))
    if error:
        raise HTTPException(400, error)
    return {'verified': True}


def consume_verification(db, token, email):
    item = db.execute('SELECT * FROM email_challenges WHERE token_hash = ?', (digest(token),)).fetchone()
    if not item or item['email'] != email or item['verified_at'] is None or item['verified_at'] < time.time() - 3600 or item['consumed']:
        raise HTTPException(403, 'Confirma tu correo antes de enviar la inscripción.')
    db.execute('UPDATE email_challenges SET consumed = 1 WHERE token_hash = ?', (digest(token),))
