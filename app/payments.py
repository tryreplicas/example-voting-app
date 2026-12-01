import hashlib
import hmac
import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from . import auth
from .db import connect
from .notifications import notify_invoice_paid

router = APIRouter()
PAYMENT = {key.removeprefix("PAYMENT_").lower(): value for key, value in os.environ.items() if key.startswith("PAYMENT_")}


@router.get("/checkout/config")
def checkout_config(user=Depends(auth.current_user)):
    return {"provider": "acmepay", "currency": "usd", **PAYMENT}


@router.post("/payments/webhook")
async def payment_webhook(request: Request, signature: str = Header(alias="x-acmepay-signature")):
    body = await request.body()
    expected = hmac.new(PAYMENT["webhook_secret"].encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(400, "bad signature")
    event = json.loads(body)
    if event.get("type") != "payment.succeeded" or not isinstance(event.get("invoice_id"), int):
        return {"ok": True}
    paid = None
    with connect() as conn:
        cur = conn.execute("UPDATE invoices SET status = 'paid' WHERE id = ? AND status = 'open'", (event["invoice_id"],))
        if cur.rowcount:
            conn.execute("INSERT INTO ledger (invoice_id, kind, amount_cents) SELECT id, 'payment', amount_cents FROM invoices WHERE id = ?", (event["invoice_id"],))
            paid = conn.execute("SELECT id, customer, amount_cents FROM invoices WHERE id = ?", (event["invoice_id"],)).fetchone()
    if paid:
        notify_invoice_paid(paid["id"], paid["customer"], paid["amount_cents"])
    return {"ok": True}
