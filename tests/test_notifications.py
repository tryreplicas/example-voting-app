import hashlib
import hmac
import json
import logging
from unittest import mock

import pytest

from app import notifications

SECRET_URL = "https://hooks.example.test/services/T000/B000/SECRETVALUE"


def test_posts_message(monkeypatch):
    monkeypatch.setenv("SLACK_BILLING_WEBHOOK_URL", SECRET_URL)
    with mock.patch("app.notifications.urllib.request.urlopen") as urlopen:
        notifications.notify_invoice_paid(7, "Acme <Co>", 12050)
    req = urlopen.call_args.args[0]
    assert req.full_url == SECRET_URL and req.get_method() == "POST"
    assert json.loads(req.data)["text"] == "Invoice #7 paid: Acme &lt;Co&gt; ($120.50)"


def test_missing_var_skips_with_warning(monkeypatch, caplog):
    monkeypatch.delenv("SLACK_BILLING_WEBHOOK_URL", raising=False)
    with mock.patch("app.notifications.urllib.request.urlopen") as urlopen, caplog.at_level(logging.WARNING):
        notifications.notify_invoice_paid(1, "A", 100)
    urlopen.assert_not_called()
    assert "skipping" in caplog.text


def test_failure_does_not_raise_or_log_url(monkeypatch, caplog):
    monkeypatch.setenv("SLACK_BILLING_WEBHOOK_URL", SECRET_URL)
    with mock.patch("app.notifications.urllib.request.urlopen", side_effect=OSError(SECRET_URL)), caplog.at_level(logging.WARNING):
        notifications.notify_invoice_paid(1, "A", 100)
    assert "failed" in caplog.text and "SECRETVALUE" not in caplog.text


def test_webhook_flow_survives_slack_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "whsec")
    monkeypatch.setenv("SLACK_BILLING_WEBHOOK_URL", SECRET_URL)
    from app import db, payments
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setitem(payments.PAYMENT, "webhook_secret", "whsec")
    conn = db.connect()
    conn.executescript(db.SCHEMA)
    conn.execute("INSERT INTO orgs (id, name) VALUES (1, 'o')")
    conn.execute("INSERT INTO invoices (id, org_id, customer, amount_cents) VALUES (5, 1, 'Acme', 2500)")
    conn.commit()
    conn.close()
    from fastapi.testclient import TestClient
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(payments.router)
    body = json.dumps({"type": "payment.succeeded", "invoice_id": 5}).encode()
    sig = hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
    with mock.patch("app.notifications.urllib.request.urlopen", side_effect=OSError("boom")):
        r = TestClient(app).post("/payments/webhook", content=body, headers={"x-acmepay-signature": sig})
    assert r.status_code == 200
    assert db.connect().execute("SELECT status FROM invoices WHERE id = 5").fetchone()[0] == "paid"
