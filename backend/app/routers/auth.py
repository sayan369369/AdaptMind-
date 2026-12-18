import hmac
import os
import time
from collections import defaultdict
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr
from backend.app.security import issue_token

router = APIRouter()
_attempts = defaultdict(list)

class LoginRequest(BaseModel):
    password: SecretStr

@router.post("/login")
def login(req: LoginRequest, request: Request, response: Response):
    address = request.client.host if request.client else "unknown"
    now = time.monotonic()
    _attempts[address] = [t for t in _attempts[address] if now-t < 60]
    if len(_attempts[address]) >= 10:
        raise HTTPException(429, "Too many login attempts; retry in one minute")
    _attempts[address].append(now)
    expected = os.getenv("APP_PASSWORD", "")
    if not expected:
        raise HTTPException(503, "APP_PASSWORD not configured")
    if not hmac.compare_digest(req.password.get_secret_value().encode(), expected.encode()):
        raise HTTPException(401, "Invalid password")
    _attempts.pop(address, None)
    response.set_cookie("interview_auth", issue_token(), httponly=True, samesite="strict",
                        secure=os.getenv("COOKIE_SECURE", "false").lower() == "true", max_age=10800)
    return {"ok": True}

@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("interview_auth")
    return {"ok": True}
