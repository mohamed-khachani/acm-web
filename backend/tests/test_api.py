import sqlite3
import time
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend import main, verification


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB_PATH', tmp_path / 'test.sqlite3')
    main.attempts.clear()
    sent = []
    monkeypatch.setattr(verification, 'send_code', lambda email, code, language: sent.append((email, code, language)))
    with TestClient(main.app) as client:
        client.sent_codes = sent
        yield client


def payload(**changes):
    return {'first_name': 'Ada', 'last_name': 'Lovelace', 'email': 'ada@example.org', 'studies': 'Informática', 'interests': ['ciberseguridad'], 'consent': True, **changes}


def challenge(client, email='ada@example.org'):
    result = client.post('/api/inscriptions/request-code', json={'email': email})
    assert result.status_code == 200
    assert 'code' not in result.json() and 'dev_code' not in result.json()
    return result.json()['token'], client.sent_codes[-1][1]


def verified(client, email='ada@example.org'):
    token, code = challenge(client, email)
    assert client.post('/api/inscriptions/verify-code', json={'token': token, 'code': code, 'email': email}).status_code == 200
    return token


def age_challenges(seconds):
    with main.connect() as db:
        db.execute('UPDATE email_challenges SET created_at = created_at - ?', (seconds,))


def test_persists_only_after_email_verification(client):
    assert client.post('/api/inscriptions', json=payload()).status_code == 403
    token = verified(client)
    result = client.post('/api/inscriptions', json=payload(verification_token=token))
    assert result.status_code == 201
    with main.connect() as db:
        record = db.execute('SELECT email, consent_version FROM inscriptions').fetchone()
    assert tuple(record) == ('ada@example.org', '2026-12-02')
    assert client.post('/api/inscriptions', json=payload(verification_token=token)).status_code == 403


def test_duplicate_is_case_insensitive(client):
    token = verified(client)
    assert client.post('/api/inscriptions', json=payload(verification_token=token)).status_code == 201
    age_challenges(61)
    token = verified(client, 'ADA@example.org')
    assert client.post('/api/inscriptions', json=payload(email='ADA@example.org', verification_token=token)).status_code == 409


@pytest.mark.parametrize('changes', [{'consent': False}, {'first_name': '   '}, {'email': 'invalid'}, {'interests': ['unknown']}])
def test_validation(client, changes):
    assert client.post('/api/inscriptions', json=payload(**changes)).status_code == 422


def test_expired_code_and_attempt_limit(client):
    token, code = challenge(client)
    wrong = '000001' if code == '000000' else '000000'
    for _ in range(5):
        assert client.post('/api/inscriptions/verify-code', json={'token': token, 'code': wrong, 'email': 'ada@example.org'}).status_code == 400
    assert 'agotado' in client.post('/api/inscriptions/verify-code', json={'token': token, 'code': code, 'email': 'ada@example.org'}).json()['detail']
    with main.connect() as db:
        db.execute('UPDATE email_challenges SET expires_at = ?', (time.time() - 1,))
    assert client.post('/api/inscriptions/verify-code', json={'token': token, 'code': code, 'email': 'ada@example.org'}).status_code == 400


def test_token_cannot_verify_another_email_or_be_replayed(client):
    token, code = challenge(client)
    assert client.post('/api/inscriptions/verify-code', json={'token': token, 'code': code, 'email': 'someone@example.org'}).status_code == 400
    assert client.post('/api/inscriptions/verify-code', json={'token': token, 'code': code, 'email': 'ada@example.org'}).status_code == 200
    assert client.post('/api/inscriptions', json=payload(email='someone@example.org', verification_token=token)).status_code == 403
    assert client.post('/api/inscriptions/verify-code', json={'token': token, 'code': code, 'email': 'ada@example.org'}).status_code == 400


def test_resend_invalidates_previous_code(client):
    old_token, old_code = challenge(client)
    assert client.post('/api/inscriptions/request-code', json={'email': 'ada@example.org'}).status_code == 429
    age_challenges(61)
    new_token, code = challenge(client)
    assert client.post('/api/inscriptions/verify-code', json={'email': 'ada@example.org', 'token': old_token, 'code': old_code}).status_code == 400
    assert client.post('/api/inscriptions/verify-code', json={'email': 'ada@example.org', 'token': new_token, 'code': code}).status_code == 200


def test_failed_delivery_does_not_claim_success(client, monkeypatch):
    def fail(*args):
        raise HTTPException(503, 'El envío de correo no está configurado. Contacta con la asociación.')
    monkeypatch.setattr(verification, 'send_code', fail)
    assert client.post('/api/inscriptions/request-code', json={'email': 'ada@example.org'}).status_code == 503
    with main.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM email_challenges').fetchone()[0] == 0


def test_bot_origin_size_and_invalid_email(client):
    for path in ['/api/inscriptions', '/api/inscriptions/request-code', '/api/inscriptions/verify-code']:
        assert client.post(path, json={}, headers={'Origin': 'https://other.example'}).status_code == 403
        assert client.post(path, content='x' * 17000).status_code == 413
    assert client.post('/api/inscriptions/request-code', json={'email': 'invalid'}).status_code == 422
    assert client.post('/api/inscriptions/request-code', json={'email': 'ada@example.org', 'website': 'spam'}).status_code == 400


def test_rate_limit(client):
    for _ in range(10):
        client.post('/api/inscriptions/request-code', json={'email': 'invalid'})
    assert client.post('/api/inscriptions/request-code', json={'email': 'ada@example.org'}).status_code == 429


def test_smtp_delivery_uses_tls_and_requested_language(monkeypatch):
    monkeypatch.setenv('SMTP_HOST', 'smtp.example.org')
    monkeypatch.setenv('SMTP_FROM', 'ACM-UPM <acm@example.org>')
    monkeypatch.setenv('SMTP_SECURITY', 'starttls')
    monkeypatch.setenv('SMTP_USER', 'acm')
    monkeypatch.setenv('SMTP_PASSWORD', 'test-only')
    smtp = MagicMock()
    monkeypatch.setattr(verification.smtplib, 'SMTP', smtp)
    verification.send_code('ada@example.org', '123456', 'en')
    connection = smtp.return_value.__enter__.return_value
    connection.starttls.assert_called_once()
    connection.login.assert_called_once_with('acm', 'test-only')
    message = connection.send_message.call_args.args[0]
    assert message['To'] == 'ada@example.org'
    assert '123456' in message.get_content() and 'expires in 10 minutes' in message.get_content()


def test_code_expiry_and_verified_proof_expiry(client):
    token, code = challenge(client)
    with main.connect() as db:
        db.execute('UPDATE email_challenges SET expires_at = ?', (time.time() - 1,))
    assert client.post('/api/inscriptions/verify-code', json={'email': 'ada@example.org', 'code': code, 'token': token}).status_code == 400
    age_challenges(61)
    token = verified(client)
    with main.connect() as db:
        db.execute('UPDATE email_challenges SET verified_at = ?', (time.time() - 3601,))
        row = db.execute('SELECT token_hash, code_hash FROM email_challenges WHERE token_hash = ?', (verification.digest(token),)).fetchone()
        assert row['token_hash'] != token and len(row['code_hash']) == 64
    assert client.post('/api/inscriptions', json=payload(verification_token=token)).status_code == 403


def test_csv_rotation_and_all_interest_options(client, monkeypatch):
    import csv
    monkeypatch.setenv('CSV_MAX_LINES', '2')
    token = verified(client)
    choices = ['hardware', 'ciberseguridad', 'desarrollo-web', 'inteligencia-artificial', 'programacion-competitiva', 'astronomia-ingenieria', 'impresion-3d']
    assert client.post('/api/inscriptions', json=payload(interests=choices, message='=CMD()\nsecond line', verification_token=token)).status_code == 201
    token = verified(client, 'other@example.org')
    assert client.post('/api/inscriptions', json=payload(email='other@example.org', verification_token=token)).status_code == 201
    paths = sorted((main.DB_PATH.parent / 'csv').glob('*.csv'))
    assert [p.name for p in paths] == ['inscripciones-0001.csv', 'inscripciones-0002.csv']
    with paths[0].open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1
    assert all(label in rows[0]['interests'] for label in ('Hardware', 'Ciberseguridad', 'Desarrollo web', 'Inteligencia Artificial', 'Programación Competitiva', 'Astronomía + Ingeniería', 'Impresión 3D'))
    assert rows[0]['message'] == "'=CMD() second line"
    assert len(paths[0].read_text(encoding='utf-8-sig').splitlines()) == 2
    with paths[1].open(encoding='utf-8-sig', newline='') as stream:
        assert len(list(csv.DictReader(stream))) == 1
