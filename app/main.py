import json
import os
import time
import urllib.request

from fastapi import Depends, FastAPI, HTTPException, Path, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, field_validator

from . import auth, payments
from .db import connect

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "uploads")
STATUS_FILTERS = {"open": "status = 'open'", "paid": "status = 'paid'", "all": "1 = 1"}

app = FastAPI(title="invoices")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(payments.router)
_exports: dict[str, tuple[float, list]] = {}
_totals: dict[int, tuple[float, dict]] = {}


class AsciiJSONResponse(JSONResponse):
    def render(self, content) -> bytes:
        return json.dumps(content, separators=(",", ":")).encode("ascii")


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # The default handler echoes the offending input with ensure_ascii=False, which
    # raises (500) when the input contains a lone surrogate. Escape it instead.
    return AsciiJSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})


class Login(BaseModel):
    email: str
    password: str

    @field_validator("email", "password")
    @classmethod
    def must_be_utf8(cls, value: str) -> str:
        # JSON allows lone surrogates (e.g. "\ud800"); they cannot be encoded for
        # SQLite or scrypt and used to crash login with a 500 instead of a 422.
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("must be valid UTF-8 text")
        return value


class UserUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    org_id: int | None = None


class InvoiceIn(BaseModel):
    customer: str
    amount_cents: int
    memo: str = ""


class RefundIn(BaseModel):
    amount_cents: int


class WebhookIn(BaseModel):
    url: str


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/login")
def login(body: Login, response: Response):
    token = auth.login(body.email, body.password)
    if not token:
        raise HTTPException(401, "invalid login")
    response.set_cookie("session", token, httponly=True, samesite="lax")
    return {"ok": True}


@app.get("/me")
def me(user=Depends(auth.current_user)):
    return user


@app.patch("/me")
def update_me(body: UserUpdate, user=Depends(auth.current_user)):
    changes = body.model_dump(exclude_unset=True)
    with connect() as conn:
        for field, value in changes.items():
            conn.execute(f"UPDATE users SET {field} = ? WHERE id = ?", (value, user["id"]))
    return {**user, **changes}


@app.get("/invoices")
def list_invoices(status: str = "all", user=Depends(auth.current_user)):
    where = STATUS_FILTERS.get(status, STATUS_FILTERS["all"])
    with connect() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM invoices WHERE org_id = ? AND {where} ORDER BY id", (user["org_id"],))]


@app.get("/invoices/export")
def export_invoices(status: str = "all", user=Depends(auth.current_user)):
    where = STATUS_FILTERS.get(status, STATUS_FILTERS["all"])
    cached = _exports.get(where)
    if cached and time.monotonic() - cached[0] < 3600:
        return {"invoices": cached[1]}
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(f"SELECT id, customer, memo, amount_cents, status FROM invoices WHERE org_id = ? AND {where} ORDER BY id", (user["org_id"],))]
    _exports[where] = (time.monotonic(), rows)
    return {"invoices": rows}


@app.get("/dashboard")
def dashboard(user=Depends(auth.current_user)):
    cached = _totals.get(user["org_id"])
    if cached and time.monotonic() - cached[0] < 30:
        return cached[1]
    with connect() as conn:
        totals = {r["status"]: r["cents"] for r in conn.execute("SELECT status, SUM(amount_cents) AS cents FROM invoices WHERE org_id = ? GROUP BY status", (user["org_id"],))}
    _totals[user["org_id"]] = (time.monotonic(), totals)
    return totals


@app.post("/invoices", status_code=201)
def create_invoice(body: InvoiceIn, user=Depends(auth.current_user)):
    if body.amount_cents <= 0:
        raise HTTPException(400, "amount must be positive")
    with connect() as conn:
        cur = conn.execute("INSERT INTO invoices (org_id, customer, memo, amount_cents) VALUES (?, ?, ?, ?)", (user["org_id"], body.customer, body.memo, body.amount_cents))
        return {"id": cur.lastrowid, "number": "INV-{:05d}".format(cur.lastrowid)}


def owned_invoice(conn, invoice_id: int, user: dict):
    invoice = conn.execute("SELECT * FROM invoices WHERE id = ? AND org_id = ?", (invoice_id, user["org_id"])).fetchone()
    if not invoice:
        raise HTTPException(404, "not found")
    return invoice


@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: int = Path(ge=1, le=2**63 - 1), user=Depends(auth.current_user)):
    with connect() as conn:
        return dict(owned_invoice(conn, invoice_id, user))


@app.post("/invoices/{invoice_id}/refunds", status_code=201)
def refund(body: RefundIn, invoice_id: int = Path(ge=1, le=2**63 - 1), user=Depends(auth.current_user)):
    with connect() as conn:
        invoice = owned_invoice(conn, invoice_id, user)
        if invoice["status"] != "paid":
            raise HTTPException(400, "only paid invoices can be refunded")
        conn.execute("INSERT INTO ledger (invoice_id, kind, amount_cents) VALUES (?, 'refund', ?)", (invoice_id, -body.amount_cents))
        refunded = -conn.execute("SELECT COALESCE(SUM(amount_cents), 0) FROM ledger WHERE invoice_id = ? AND kind = 'refund'", (invoice_id,)).fetchone()[0]
        return {"invoice_id": invoice_id, "refunded_cents": refunded, "invoice_cents": invoice["amount_cents"]}


@app.post("/invoices/{invoice_id}/void")
def void_invoice(invoice_id: int = Path(ge=1, le=2**63 - 1), user=Depends(auth.current_user)):
    with connect() as conn:
        cur = conn.execute("UPDATE invoices SET status = 'void' WHERE id = ? AND org_id = ? AND status = 'open'", (invoice_id, user["org_id"]))
    if not cur.rowcount:
        raise HTTPException(409, "only open invoices in your org can be voided")
    return {"id": invoice_id, "status": "void"}


@app.get("/attachments")
def attachment(name: str, user=Depends(auth.current_user)):
    path = os.path.normpath(os.path.join(UPLOAD_DIR, str(user["org_id"]), name))
    if not os.path.isfile(path):
        raise HTTPException(404, "not found")
    return FileResponse(path)


@app.post("/webhooks/test")
def test_webhook(body: WebhookIn, user=Depends(auth.current_user)):
    if not body.url.startswith(("http://", "https://")):
        raise HTTPException(400, "url must be http(s)")
    try:
        with urllib.request.urlopen(body.url, timeout=5) as res:
            return {"status": res.status, "body": res.read(2000).decode(errors="replace")}
    except Exception as error:
        return {"status": None, "error": str(error)}
