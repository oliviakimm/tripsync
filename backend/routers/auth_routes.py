from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import CurrentUser, hash_password, make_token, verify_password
from db import get_pg

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME = r"^[A-Za-z0-9_]{3,20}$"


class SignupIn(BaseModel):
    username: str = Field(pattern=USERNAME)          # 로그인 아이디 (영문·숫자·_ 3~20자)
    name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=4, max_length=100)
    email: str | None = Field(default=None, max_length=120)   # 선택: 동행자로 먼저 등록된 경우 연결


class LoginIn(BaseModel):
    username: str
    password: str


def user_out(row) -> dict:
    return {"user_id": row["user_id"], "username": row["username"], "name": row["name"], "email": row["email"]}


@router.post("/signup")
def signup(body: SignupIn, conn=Depends(get_pg)):
    username = body.username.lower()
    email = body.email.strip().lower() if body.email and body.email.strip() else None
    if conn.execute("SELECT 1 FROM users WHERE username=%s", (username,)).fetchone():
        raise HTTPException(409, "이미 사용 중인 아이디입니다.")
    row = conn.execute("SELECT user_id, password_hash FROM users WHERE email=%s", (email,)).fetchone() if email else None
    if row and row["password_hash"]:
        raise HTTPException(409, "이미 가입된 이메일입니다.")
    if row:  # 동행자로 먼저 등록된 사람이 가입 → 그 기록을 계정으로 활성화
        conn.execute("UPDATE users SET username=%s, name=%s, password_hash=%s WHERE user_id=%s",
                     (username, body.name, hash_password(body.password), row["user_id"]))
        uid = row["user_id"]
    else:
        uid = conn.execute(
            "INSERT INTO users(username, name, email, password_hash) VALUES (%s,%s,%s,%s) RETURNING user_id",
            (username, body.name, email, hash_password(body.password)),
        ).fetchone()["user_id"]
    row = conn.execute("SELECT * FROM users WHERE user_id=%s", (uid,)).fetchone()
    return {"token": make_token(uid, body.name), "user": user_out(row)}


@router.post("/login")
def login(body: LoginIn, conn=Depends(get_pg)):
    row = conn.execute("SELECT * FROM users WHERE username=%s", (body.username.strip().lower(),)).fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다.")
    return {"token": make_token(row["user_id"], row["name"]), "user": user_out(row)}


@router.get("/me")
def me(user=CurrentUser, conn=Depends(get_pg)):
    row = conn.execute("SELECT * FROM users WHERE user_id=%s", (user["uid"],)).fetchone()
    if not row:
        raise HTTPException(401, "사용자를 찾을 수 없습니다.")
    return user_out(row)
