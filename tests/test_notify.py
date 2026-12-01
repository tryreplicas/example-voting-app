import hashlib
import hmac
import json
import sqlite3
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app import db, notify, payments


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    path = str(tmp_path / "t.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript(db.SCHEMA)
    conn.execute("INSERT INTO invoices (id, org_id, customer, amount_cents) VALUES (1, 1, 'Acme', 12345)")
    conn.commit()
    conn.close()
    monkeypatch.setitem(payments.PAYMENT, "webhook_secret", "s3cret")
    app = FastAPI()
    app.include_router(payments.router)
    return TestClient(app), path


def send(client, invoice_id=1):
    body = json.dumps({"type": "payment.succeeded", "invoice_id": invoice_id}).encode()
    sig = hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    return client.post("/payments/webhook", content=body, headers={"x-acmepay-signature": sig})


def status(path):
    return sqlite3.connect(path).execute("SELECT status FROM invoices WHERE id = 1").fetchone()[0]


def test_paid_posts_to_slack(client, monkeypatch):
    c, path = client
    monkeypatch.setenv("SLACK_BILLING_WEBHOOK_URL", "https://hooks.example/x")
    with mock.patch("urllib.request.urlopen") as op:
        assert send(c).status_code == 200
    req = op.call_args[0][0]
    assert req.full_url == "https://hooks.example/x"
    assert "Invoice #1" in json.loads(req.data)["text"] and "$123.45" in json.loads(req.data)["text"]
    assert status(path) == "paid"


def test_webhook_failure_does_not_break_payment(client, monkeypatch):
    c, path = client
    monkeypatch.setenv("SLACK_BILLING_WEBHOOK_URL", "https://hooks.example/x")
    with mock.patch("urllib.request.urlopen", side_effect=OSError("boom")):
        assert send(c).status_code == 200
    assert status(path) == "paid"


def test_no_url_skips(client, monkeypatch):
    c, path = client
    monkeypatch.delenv("SLACK_BILLING_WEBHOOK_URL", raising=False)
    with mock.patch("urllib.request.urlopen") as op:
        assert send(c).status_code == 200
    op.assert_not_called()


def test_already_paid_does_not_repost(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("SLACK_BILLING_WEBHOOK_URL", "https://hooks.example/x")
    with mock.patch("urllib.request.urlopen") as op:
        send(c)
        send(c)
    assert op.call_count == 1
