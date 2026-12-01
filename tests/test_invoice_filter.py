import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
        for org in (1, 2):
            conn.execute("INSERT INTO orgs (id, name) VALUES (?, ?)", (org, f"org{org}"))
            auth.new_user(conn, org, f"u{org}@x.test", "pw")
        rows = [(1, "a", "open"), (1, "b", "paid"), (1, "c", "void"), (1, "d", "open"), (2, "other", "open")]
        for org, customer, status in rows:
            conn.execute("INSERT INTO invoices (org_id, customer, amount_cents, status) VALUES (?, ?, 100, ?)", (org, customer, status))
    c = TestClient(app)
    assert c.post("/login", json={"email": "u1@x.test", "password": "pw"}).status_code == 200
    return c


def customers(res):
    assert res.status_code == 200
    return [r["customer"] for r in res.json()]


def test_no_filter_returns_all_org_invoices(client):
    assert customers(client.get("/invoices")) == ["a", "b", "c", "d"]


@pytest.mark.parametrize("status,expected", [("open", ["a", "d"]), ("paid", ["b"]), ("void", ["c"]), ("all", ["a", "b", "c", "d"])])
def test_filter_by_status(client, status, expected):
    assert customers(client.get("/invoices", params={"status": status})) == expected


@pytest.mark.parametrize("bad", ["bogus", "OPEN", "", "open' OR 1=1 --"])
def test_invalid_status_rejected(client, bad):
    assert client.get("/invoices", params={"status": bad}).status_code == 422
