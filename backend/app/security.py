"""Single-administrator authentication for this research application."""
import hashlib
import hmac
import os
import secrets
import time

from fastapi import HTTPException, Request

_signing_key = secrets.token_bytes(32)


def issue_token():
    payload = str(int(time.time()) + 10800) + "." + secrets.token_hex(16)
    return payload + "." + hmac.new(_signing_key, payload.encode(), hashlib.sha256).hexdigest()


def require_auth(request: Request):
    token = request.cookies.get("interview_auth", "")
    try:
        payload, signature = token.rsplit(".", 1)
        expected = hmac.new(_signing_key, payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected) or int(payload.split(".")[0]) <= time.time():
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(401, "Sign in to the application") from None
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        allowed = {os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"), str(request.base_url).rstrip("/")}
        if origin and origin not in allowed:
            raise HTTPException(403, "Untrusted request origin")
