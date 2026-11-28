import os
import sqlite3

DB_PATH = os.environ.get("DATABASE_PATH", "invoices.db")

SCHEMA = """
CREATE TABLE orgs (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE users (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, email TEXT NOT NULL UNIQUE, name TEXT, password_hash TEXT NOT NULL, salt TEXT NOT NULL);
CREATE TABLE sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL);
CREATE TABLE invoices (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, customer TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '', amount_cents INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open');
CREATE TABLE ledger (id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL, kind TEXT NOT NULL, amount_cents INTEGER NOT NULL);
CREATE TABLE webhooks (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, url TEXT NOT NULL);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn
