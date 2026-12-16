"""plata by mono (monobank internet acquiring), test mode. Format as in https://monobank.ua/api-docs/acquiring:
invoices — /methods/ia, webhooks and the public key — /dev/webhooks. Blocking HTTP (urllib, 10 s, like mail.py):
callers run these in a thread. The token travels only in the X-Token header; errors carry only their type."""
import base64
import binascii
import json
import time
import urllib.parse
import urllib.request

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.settings import settings

KEY_REFRESH_S = 60  # a bad signature refetches mono's key at most this often: forged webhooks cannot flood mono


class MonoError(Exception):
    """mono did not answer, or answered with an error. The message is the error's type only."""


def _call(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        settings.mono_api_url.rstrip("/") + path, None if body is None else json.dumps(body).encode(),
        {"X-Token": settings.mono_token, "Content-Type": "application/json", "User-Agent": "dronex/1.0"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"{}")
    except Exception as e:  # HTTPError holds mono's answer, the chain holds the request: neither goes further
        raise MonoError(type(e).__name__) from None


def create_invoice(amount_kop: int, reference: str, redirect_url: str, webhook_url: str, validity_s: int) -> tuple[str, str]:
    """A UAH invoice (ccy 980) → (invoiceId, pageUrl)."""
    r = _call("POST", "/api/merchant/invoice/create", {
        "amount": amount_kop, "ccy": 980, "merchantPaymInfo": {"reference": reference, "destination": "Dronex delivery"},
        "redirectUrl": redirect_url, "webHookUrl": webhook_url, "validity": validity_s})
    return r["invoiceId"], r["pageUrl"]


def invoice_status(invoice_id: str) -> dict:
    """The same body a webhook brings."""
    return _call("GET", "/api/merchant/invoice/status?" + urllib.parse.urlencode({"invoiceId": invoice_id}))


def cancel_invoice(invoice_id: str, ext_ref: str) -> dict:
    """Full refund of a paid invoice → {status: processing|success|failure, ...}; its outcome comes in cancelList."""
    return _call("POST", "/api/merchant/invoice/cancel", {"invoiceId": invoice_id, "extRef": ext_ref})


_key: tuple[ec.EllipticCurvePublicKey, float] | None = None  # (mono's key, time.monotonic() it was fetched)


def _pubkey(refresh: bool = False):
    global _key
    if _key is None or refresh:
        pem = base64.b64decode(_call("GET", "/api/merchant/pubkey")["key"])  # base64 of a PEM public key
        _key = (serialization.load_pem_public_key(pem), time.monotonic())
    return _key[0]


def verify(body: bytes, x_sign: str) -> bool:
    """X-Sign is base64 of an ECDSA signature over SHA-256 of the raw body. A miss with the cached key → fetch the key
    once (mono may have rotated it). Raises MonoError if the key cannot be fetched."""
    try:
        sign = base64.b64decode(x_sign, validate=True)
    except (binascii.Error, ValueError):
        return False
    if not sign:
        return False
    for refresh in (False, True):
        if refresh and time.monotonic() - _key[1] < KEY_REFRESH_S:
            return False
        try:
            _pubkey(refresh).verify(sign, body, ec.ECDSA(hashes.SHA256()))
            return True
        except InvalidSignature:
            pass
    return False
