import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)


def notify_invoice_paid(invoice_id: int, customer: str, amount_cents: int) -> None:
    """Post to Slack #billing. Never raises: a webhook failure must not affect payment handling."""
    url = os.environ.get("SLACK_BILLING_WEBHOOK_URL")
    if not url:
        return
    try:
        text = f"Invoice #{invoice_id} paid by {customer}: ${amount_cents / 100:,.2f}"
        req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5).close()
    except Exception:
        log.warning("Slack billing notification failed for invoice %s", invoice_id, exc_info=True)
