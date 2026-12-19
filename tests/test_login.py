import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth import new_user
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
        org_id = conn.execute("INSERT INTO orgs (name) VALUES ('acme')").lastrowid
        new_user(conn, org_id, "user+tag@example.com", "pw-plus")
        new_user(conn, org_id, "plain@example.com", "pw-plain")
    return TestClient(app, raise_server_exceptions=False)


def login(client, email, password):
    return client.post("/login", json={"email": email, "password": password})


def test_plain_email_logs_in(client):
    assert login(client, "plain@example.com", "pw-plain").status_code == 200


def test_plus_email_logs_in_and_sets_session(client):
    res = login(client, "user+tag@example.com", "pw-plus")
    assert res.status_code == 200
    assert client.get("/me").json()["email"] == "user+tag@example.com"


@pytest.mark.parametrize(
    "email,password",
    [
        ("user+tag@example.com", "wrong"),
        ("nobody+tag@example.com", "pw-plus"),
        ("user tag@example.com", "pw-plus"),  # "+" decoded to a space must not match
        ("user%2Btag@example.com", "pw-plus"),
        ("+", ""),
    ],
)
def test_plus_variants_get_clean_401(client, email, password):
    assert login(client, email, password).status_code == 401


def test_form_and_query_input_get_422_not_500(client):
    form = client.post("/login", data={"email": "user+tag@example.com", "password": "pw-plus"})
    query = client.post("/login?email=user+tag@example.com&password=pw-plus")
    assert form.status_code == 422
    assert query.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        '{"email": "\\ud800+tag@example.com", "password": "pw"}',
        '{"email": "user+tag@example.com", "password": "\\ud800"}',
    ],
)
def test_unencodable_input_gets_422_not_500(client, body):
    res = client.post("/login", content=body, headers={"content-type": "application/json"})
    assert res.status_code == 422


@pytest.mark.parametrize(
    "content_type,body,expected",
    [
        # Safari-style request shapes for the "only on Safari" report.
        ("application/json;charset=UTF-8", '{"email":"user+tag@example.com","password":"pw-plus"}', 200),
        ("text/plain;charset=UTF-8", '{"email":"user+tag@example.com","password":"pw-plus"}', 422),
        ("application/x-www-form-urlencoded", "email=user+tag@example.com&password=pw-plus", 422),
        ("application/json", '{"email":"user+tag@example.com\\u00a0","password":"pw-plus"}', 401),
        ("application/json", '{"email":"\\u200buser+tag@example.com","password":"pw-plus"}', 401),
        ("application/json", '{"email":"\\ud83d+tag@example.com","password":"pw-plus"}', 422),
    ],
)
def test_safari_request_shapes_never_500(client, content_type, body, expected):
    res = client.post("/login", content=body, headers={"content-type": content_type, "origin": "http://localhost:3000"})
    assert res.status_code == expected
