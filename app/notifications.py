import json
import logging
import os
import urllib.request

logger = logging.getLogger(__name__)

WEBHOOK_ENV = "SLACK_BILLING_WEBHOOK_URL"


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def notify_invoice_paid(invoice_id: int, customer: str, amount_cents: int) -> None:
    """Post a message to Slack #billing. Never raises; never logs the webhook URL."""
    url = os.environ.get(WEBHOOK_ENV)
    if not url:
        logger.warning("%s is not set; skipping Slack billing notification for invoice %s", WEBHOOK_ENV, invoice_id)
        return
    text = f"Invoice #{invoice_id} paid: {_escape(customer)} (${amount_cents / 100:,.2f})"
    try:
        req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception as exc:
        # Log only the exception type: the message/URL of an HTTP error may embed the webhook URL.
        logger.warning("Slack billing notification for invoice %s failed (%s); skipping", invoice_id, type(exc).__name__)
