"""간단한 로그인: PBKDF2 비밀번호 해시 + HMAC 서명 토큰 (외부 라이브러리 없이 구현)."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import Depends, Header, HTTPException

SECRET = os.getenv("SECRET_KEY", "tripsync-dev-secret-change-me").encode()
TOKEN_TTL = 60 * 60 * 24 * 7  # 7일


def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 120_000)
    return f"pbkdf2${salt}${dk.hex()}"


def verify_password(pw: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, salt, h = stored.split("$")
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 120_000)
    return hmac.compare_digest(dk.hex(), h)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def make_token(user_id: int, name: str) -> str:
    payload = _b64(json.dumps({"uid": user_id, "name": name, "exp": int(time.time()) + TOKEN_TTL}).encode())
    sig = _b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str) -> dict:
    try:
        payload, sig = token.split(".")
        good = _b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["exp"] < time.time():
            raise ValueError
        return data
    except Exception:
        raise HTTPException(401, "로그인이 필요합니다.")


def current_user(authorization: str = Header(default="")) -> dict:
    """Authorization: Bearer <token> 헤더에서 사용자 정보를 꺼낸다."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "로그인이 필요합니다.")
    return read_token(authorization[7:])


CurrentUser = Depends(current_user)
