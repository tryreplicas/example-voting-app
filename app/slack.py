import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)


def notify_billing(text: str) -> None:
    """Post to Slack #billing. Never raises: a Slack failure must not affect callers."""
    url = os.environ.get("SLACK_BILLING_WEBHOOK_URL")
    if not url:
        return
    try:
        req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).close()
    except Exception:
        log.warning("slack billing notification failed", exc_info=True)
