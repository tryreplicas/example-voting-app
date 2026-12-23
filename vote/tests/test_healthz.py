import pytest

from app import app


@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


def test_healthz_returns_ok(client):
    resp = client.get('/healthz')

    assert resp.status_code == 200
    assert resp.mimetype == 'text/plain'
    assert resp.data == b'ok'


def test_healthz_rejects_post(client):
    resp = client.post('/healthz')

    assert resp.status_code == 405
