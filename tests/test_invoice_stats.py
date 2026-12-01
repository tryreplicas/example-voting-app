import os
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture()
def client(monkeypatch):
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    monkeypatch.setenv("DATABASE_PATH", path)
    from app import db

    monkeypatch.setattr(db, "DB_PATH", path)
    from app.auth import new_user
    from app.main import app

    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
        a = conn.execute("INSERT INTO orgs (name) VALUES ('a')").lastrowid
        b = conn.execute("INSERT INTO orgs (name) VALUES ('b')").lastrowid
        new_user(conn, a, "a@test", "pw")
        new_user(conn, b, "b@test", "pw")
        rows = [(a, 100, "open"), (a, 250, "open"), (a, 500, "paid"), (b, 999, "void")]
        for org, cents, status in rows:
            conn.execute("INSERT INTO invoices (org_id, customer, amount_cents, status) VALUES (?, 'c', ?, ?)", (org, cents, status))
    return TestClient(app)


def login(client, email):
    assert client.post("/login", json={"email": email, "password": "pw"}).status_code == 200


def test_requires_auth(client):
    assert client.get("/invoices/stats").status_code == 401


def test_stats_per_status_scoped_to_org(client):
    login(client, "a@test")
    res = client.get("/invoices/stats")
    assert res.status_code == 200
    assert res.json() == {"open": {"count": 2, "total_cents": 350}, "paid": {"count": 1, "total_cents": 500}}


def test_stats_empty_org(client):
    from app import db

    with db.connect() as conn:
        c = conn.execute("INSERT INTO orgs (name) VALUES ('c')").lastrowid
        from app.auth import new_user

        new_user(conn, c, "c@test", "pw")
    login(client, "c@test")
    assert client.get("/invoices/stats").json() == {}
