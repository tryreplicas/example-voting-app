import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth import new_user


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
        org = conn.execute("INSERT INTO orgs (name) VALUES ('a')").lastrowid
        other = conn.execute("INSERT INTO orgs (name) VALUES ('b')").lastrowid
        new_user(conn, org, "u@a.test", "pw")
        for o, status in [(org, "open"), (org, "open"), (org, "paid"), (org, "void"), (other, "open")]:
            conn.execute("INSERT INTO invoices (org_id, customer, amount_cents, status) VALUES (?, 'c', 100, ?)", (o, status))
    from app.main import app

    c = TestClient(app)
    assert c.post("/login", json={"email": "u@a.test", "password": "pw"}).status_code == 200
    return c


@pytest.mark.parametrize("status,count", [("open", 2), ("paid", 1), ("void", 1), ("all", 4)])
def test_filter_by_status(client, status, count):
    rows = client.get("/invoices", params={"status": status}).json()
    assert len(rows) == count
    if status != "all":
        assert {r["status"] for r in rows} == {status}


def test_default_is_all(client):
    assert len(client.get("/invoices").json()) == 4


def test_unknown_status_is_400(client):
    r = client.get("/invoices", params={"status": "bogus"})
    assert r.status_code == 400
    assert "open" in r.json()["detail"]


def test_requires_auth(client):
    client.cookies.clear()
    assert client.get("/invoices?status=open").status_code == 401
