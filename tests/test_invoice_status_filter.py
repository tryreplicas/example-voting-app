import pytest
from fastapi.testclient import TestClient

from app import auth, db


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    with db.connect() as conn:
        conn.executescript(db.SCHEMA)
        conn.execute("INSERT INTO orgs (name) VALUES ('a'), ('b')")
        auth.new_user(conn, 1, "a@test", "pw")
        rows = [(1, "open1", "open"), (1, "paid1", "paid"), (1, "void1", "void"), (1, "open2", "open"), (2, "other", "open")]
        for org, cust, status in rows:
            conn.execute("INSERT INTO invoices (org_id, customer, amount_cents, status) VALUES (?, ?, 100, ?)", (org, cust, status))
    from app.main import app

    c = TestClient(app)
    assert c.post("/login", json={"email": "a@test", "password": "pw"}).status_code == 200
    return c


def customers(res):
    assert res.status_code == 200
    return [i["customer"] for i in res.json()]


def test_no_filter_returns_all_org_invoices(client):
    assert customers(client.get("/invoices")) == ["open1", "paid1", "void1", "open2"]


@pytest.mark.parametrize("status,expected", [("open", ["open1", "open2"]), ("paid", ["paid1"]), ("void", ["void1"]), ("all", ["open1", "paid1", "void1", "open2"])])
def test_filter_by_status(client, status, expected):
    assert customers(client.get("/invoices", params={"status": status})) == expected


def test_unknown_status_is_400(client):
    res = client.get("/invoices", params={"status": "bogus"})
    assert res.status_code == 400
    assert "open" in res.json()["detail"]
