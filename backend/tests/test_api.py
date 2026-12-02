import sqlite3
import pytest
from fastapi.testclient import TestClient
from backend import main

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB_PATH', tmp_path / 'test.sqlite3')
    main.attempts.clear()
    with TestClient(main.app) as client:
        yield client


def payload(**changes):
    return {'first_name':'Ada', 'last_name':'Lovelace', 'email':'ada@example.org', 'studies':'Informática', 'interests':['python'], 'consent':True, **changes}


def test_persists_and_rejects_duplicate(client):
    result=client.post('/api/inscriptions', json=payload())
    assert result.status_code==201
    with sqlite3.connect(main.DB_PATH) as db:
        record=db.execute('SELECT email, consent_version FROM inscriptions').fetchone()
    assert record==('ada@example.org','2026-12-02')
    assert client.post('/api/inscriptions',json=payload(email='ADA@example.org')).status_code==409


@pytest.mark.parametrize('changes',[{'consent':False},{'first_name':'   '},{'email':'invalid'},{'interests':['unknown']}])
def test_validation(client,changes):
    assert client.post('/api/inscriptions',json=payload(**changes)).status_code==422


def test_bot_origin_and_size(client):
    assert client.post('/api/inscriptions',json=payload(website='spam')).status_code==400
    assert client.post('/api/inscriptions',json=payload(),headers={'Origin':'https://other.example'}).status_code==403
    assert client.post('/api/inscriptions',content='x'*17000).status_code==413


def test_rate_limit(client):
    for _ in range(10):
        client.post('/api/inscriptions',json=payload(consent=False))
    assert client.post('/api/inscriptions',json=payload()).status_code==429
