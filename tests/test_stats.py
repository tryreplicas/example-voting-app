import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
        conn.execute("INSERT INTO orgs (id, name) VALUES (1, 'a'), (2, 'b')")
        auth.new_user(conn, 1, "a@x.com", "pw")
        conn.execute("INSERT INTO sessions (token, user_id) VALUES ('tok', 1)")
        conn.executemany(
            "INSERT INTO invoices (org_id, customer, amount_cents, status) VALUES (?, 'c', ?, ?)",
            [(1, 100, "open"), (1, 250, "open"), (1, 500, "paid"), (2, 999, "paid")],
        )
    c = TestClient(app)
    c.cookies.set("session", "tok")
    return c


def test_stats_per_status_scoped_to_org(client):
    res = client.get("/invoices/stats")
    assert res.status_code == 200
    assert res.json() == {
        "open": {"count": 2, "total_cents": 350},
        "paid": {"count": 1, "total_cents": 500},
    }


def test_stats_empty(client):
    with db.connect() as conn:
        conn.execute("DELETE FROM invoices")
    assert client.get("/invoices/stats").json() == {}


def test_stats_requires_auth(client):
    client.cookies.clear()
    assert client.get("/invoices/stats").status_code == 401
