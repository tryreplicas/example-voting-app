# Creates the test users Replicas Security asks for (REPLICAS_APP_USERS); tenants map to orgs.
import json
import os
import sys

sys.path.insert(0, os.getcwd())
from app.auth import new_user  # noqa: E402
from app.db import connect  # noqa: E402

with connect() as conn:
    for user in json.loads(os.environ["REPLICAS_APP_USERS"]):
        conn.execute("INSERT OR IGNORE INTO orgs (name) VALUES (?)", (user["tenant"],))
        org_id = conn.execute("SELECT id FROM orgs WHERE name = ?", (user["tenant"],)).fetchone()[0]
        new_user(conn, org_id, user["email"], user["password"], user["key"])
