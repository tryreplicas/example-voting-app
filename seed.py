import os

from app.auth import new_user
from app.db import DB_PATH, SCHEMA, connect

if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
with connect() as conn:
    conn.executescript(SCHEMA)
    for name in ("initech", "umbrella"):
        org_id = conn.execute("INSERT INTO orgs (name) VALUES (?)", (name,)).lastrowid
        new_user(conn, org_id, f"owner@{name}.test", "seed-password", "Owner")
        invoice_id = conn.execute("INSERT INTO invoices (org_id, customer, amount_cents, status) VALUES (?, 'Seed customer', 12000, 'paid')", (org_id,)).lastrowid
        conn.execute("INSERT INTO ledger (invoice_id, kind, amount_cents) VALUES (?, 'payment', 12000)", (invoice_id,))
