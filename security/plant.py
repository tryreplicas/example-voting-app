# Puts each tenant's marker in the memo of an invoice owned by one of its users and pays that invoice through the signed
# payment webhook, as the payment provider would, so a proof has a known paid invoice to work with.
# Prints, per tenant, the invoice (type and id) that holds the marker and the request that reads it.
# Then the first tenant's user exports their invoices, as a real user would have, so the export cache holds that marker.
import hashlib
import hmac
import json
import os
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '4200')}"
sessions = json.loads(os.environ["REPLICAS_APP_SESSIONS"])
users = json.loads(os.environ["REPLICAS_APP_USERS"])


def call(path, headers, body=None):
    request = urllib.request.Request(f"{BASE}{path}", body, {**headers, "content-type": "application/json"})
    with urllib.request.urlopen(request) as response:
        return json.load(response)


reads = {}
for tenant, marker in json.loads(os.environ["REPLICAS_APP_MARKERS"]).items():
    session = sessions[next(u for u in users if u["tenant"] == tenant)["key"]]
    invoice = call("/invoices", session, json.dumps({"customer": "Marker", "amount_cents": 5000, "memo": marker}).encode())
    event = json.dumps({"type": "payment.succeeded", "invoice_id": invoice["id"]}).encode()
    call("/payments/webhook", {"x-acmepay-signature": hmac.new(os.environ["PAYMENT_WEBHOOK_SECRET"].encode(), event, hashlib.sha256).hexdigest()}, event)
    if call(f"/invoices/{invoice['id']}", session)["status"] != "paid":
        raise SystemExit(f"invoice {invoice['id']} for {tenant} was not marked paid")
    reads[tenant] = {"method": "GET", "path": f"/invoices/{invoice['id']}", "type": "invoice", "id": invoice["id"]}
first = next(iter(reads))
call("/invoices/export?status=all", sessions[next(u for u in users if u["tenant"] == first)["key"]])
print(json.dumps(reads))
