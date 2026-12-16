"""e2e stand-in for plata by mono's API (https://monobank.ua/api-docs/acquiring/methods/ia, .../dev/webhooks): the four
methods the API calls and a payment page with "Pay" / "Decline". Its own ECDSA key is made at start; the webhooks it
sends to webHookUrl are signed with it, as mono signs them. In-memory, test-only, never deployed.

Run from backend/ (its venv has fastapi, uvicorn, cryptography): MONO_STUB_PORT=… MONO_TOKEN=… uv run python ../tests/e2e/mono_stub.py
"""
import base64
import json
import os
import time
import urllib.request
import uuid
from datetime import UTC, datetime
from html import escape

import uvicorn
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

PORT = int(os.environ["MONO_STUB_PORT"])
TOKEN = os.environ["MONO_TOKEN"]
KEY = ec.generate_private_key(ec.SECP256R1())
app = FastAPI()
invoices: dict[str, dict] = {}
HIDDEN = ("redirectUrl", "webHookUrl")  # ours to keep, not part of mono's status body


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def find(invoice_id: str, x_token: str) -> dict:
    if x_token != TOKEN:
        raise HTTPException(403)
    if invoice_id not in invoices:
        raise HTTPException(404)
    return invoices[invoice_id]


def status_body(inv: dict) -> dict:
    return {k: v for k, v in inv.items() if k not in HIDDEN}


def change(inv: dict, status: str, **kw) -> None:
    """New status → a signed webhook, retried up to 3 times like mono's."""
    inv.update(status=status, modifiedDate=now(), **kw)
    body = json.dumps(status_body(inv)).encode()
    sign = base64.b64encode(KEY.sign(body, ec.ECDSA(hashes.SHA256()))).decode()
    req = urllib.request.Request(inv["webHookUrl"], body, {"Content-Type": "application/json", "X-Sign": sign})
    for _ in range(3):
        try:
            urllib.request.urlopen(req, timeout=10).close()
            return
        except Exception:
            time.sleep(0.5)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/merchant/pubkey")
def pubkey(x_token: str = Header("")):
    if x_token != TOKEN:
        raise HTTPException(403)
    pem = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {"key": base64.b64encode(pem).decode()}


@app.post("/api/merchant/invoice/create")
def create(body: dict, x_token: str = Header("")):
    if x_token != TOKEN:
        raise HTTPException(403)
    inv = f"p2_{uuid.uuid4().hex[:12]}"
    invoices[inv] = {"invoiceId": inv, "status": "created", "amount": body["amount"], "ccy": body.get("ccy", 980),
                     "finalAmount": body["amount"], "createdDate": now(), "modifiedDate": now(),
                     "reference": body["merchantPaymInfo"]["reference"], "cancelList": [],
                     "redirectUrl": body["redirectUrl"], "webHookUrl": body["webHookUrl"]}
    return {"invoiceId": inv, "pageUrl": f"http://127.0.0.1:{PORT}/pay/{inv}"}


@app.get("/api/merchant/invoice/status")
def status(invoiceId: str, x_token: str = Header("")):  # noqa: N803 (mono's name)
    return status_body(find(invoiceId, x_token))


def refund(inv: dict, item: dict) -> None:
    time.sleep(0.5)  # after the answer, like mono: the refund lands later, by webhook
    item.update(status="success", modifiedDate=now())
    change(inv, "reversed", finalAmount=0)


@app.post("/api/merchant/invoice/cancel")
def cancel(body: dict, tasks: BackgroundTasks, x_token: str = Header("")):
    inv = find(body["invoiceId"], x_token)
    if inv["status"] != "success":
        raise HTTPException(400)
    item = {"status": "processing", "amount": inv["amount"], "ccy": inv["ccy"], "createdDate": now(),
            "modifiedDate": now(), "extRef": body.get("extRef")}
    inv["cancelList"].append(item)
    tasks.add_task(refund, inv, item)
    return {"status": "processing", "createdDate": item["createdDate"], "modifiedDate": item["modifiedDate"]}


@app.get("/pay/{invoice_id}", response_class=HTMLResponse)
def page(invoice_id: str):
    inv = invoices.get(invoice_id) or {}
    if inv.get("status") != "created":
        raise HTTPException(404)
    i = escape(invoice_id)
    return f"""<!doctype html><meta name="viewport" content="width=device-width"><title>mono stub</title>
<h1>Pay {inv['amount'] / 100:.2f} UAH</h1><p>Test stand-in for plata by mono</p>
<form method="post" action="/pay/{i}/success"><button>Pay</button></form>
<form method="post" action="/pay/{i}/failure"><button>Decline</button></form>"""


@app.post("/pay/{invoice_id}/{result}")
def pay(invoice_id: str, result: str):
    inv = invoices.get(invoice_id)
    if not inv or inv["status"] != "created" or result not in ("success", "failure"):
        raise HTTPException(404)
    info = {"maskedPan": "424242******4242", "paymentSystem": "visa", "paymentMethod": "pan", "terminal": "STUB"}
    extra = {"failureReason": "Declined on the test page", "errCode": "59"} if result == "failure" else {}
    change(inv, result, paymentInfo=info, **extra)
    return RedirectResponse(inv["redirectUrl"], 303)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
