from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import CurrentUser
from db import get_pg, mongo
from deps import require_member, to_float

from contextlib import asynccontextmanager
from starlette.concurrency import run_in_threadpool

@asynccontextmanager
async def invite_lifespan(app):
    await run_in_threadpool(prepare_invites)
    yield

router = APIRouter(lifespan=invite_lifespan, prefix="/api", tags=["trips"])


class Companion(BaseModel):
    name: str = Field(default="", max_length=50)
    account: str = Field(default="", max_length=120)   # TripSync 아이디 또는 이메일 (비워도 됨)


class TripIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date
    base_currency: str = Field(default="KRW", min_length=3, max_length=3)
    budget: float = Field(default=0, ge=0)
    companions: list[Companion] = []


class CoverIn(BaseModel):
    x: float = Field(default=50,ge=0,le=100)
    y: float = Field(default=40,ge=0,le=100)
    zoom: float = Field(default=1,ge=1,le=4)
    image: str = Field(min_length=10)     # data:image/jpeg;base64,... (화면에서 1200px 로 줄여서 전송)


def covers_for(ids: list[int]) -> dict:
    """MongoDB trip_covers: 여행 대표 사진 (이미지 URL 또는 data URL)"""
    return {d["trip_id"]: d["image"] for d in mongo().trip_covers.find({"trip_id": {"$in": ids}}, {"_id": 0})}


class TripUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=100)
    destination: str | None = Field(default=None, max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    base_currency: str | None = Field(default=None, min_length=3, max_length=3)
    budget: float | None = Field(default=None, ge=0)


def find_or_create_user(conn, name: str, account: str) -> int:
    """동행자 찾기: 아이디(가입자) → 이메일 → 없으면 미가입 동행자로 새로 만든다."""
    account, name = account.strip().lower(), name.strip()
    if account and "@" not in account:
        row = conn.execute("SELECT user_id FROM users WHERE username=%s", (account,)).fetchone()
        if not row:
            raise HTTPException(404, f"'{account}' 아이디를 찾을 수 없습니다. 이름만 적거나 이메일로 등록하세요.")
        return row["user_id"]
    if account:
        row = conn.execute("SELECT user_id FROM users WHERE email=%s", (account,)).fetchone()
        if row:
            return row["user_id"]
    if not name:
        raise HTTPException(400, "동행자 이름을 입력하세요.")
    return conn.execute("INSERT INTO users(name,email) VALUES (%s,%s) RETURNING user_id",
                        (name, account or None)).fetchone()["user_id"]


def ensure_itinerary_days(trip_id: int, start: date, end: date):
    """MongoDB: 여행 날짜마다 itinerary 문서를 하나씩 준비한다."""
    col = mongo().itineraries
    n = (end - start).days + 1
    for i in range(n):
        d = start + timedelta(days=i)
        col.update_one(
            {"trip_id": trip_id, "day": i + 1},
            {"$setOnInsert": {"trip_id": trip_id, "day": i + 1, "date": d.isoformat(),
                              "title": "", "items": []}},
            upsert=True,
        )


# ---------------------------------------------------------------- 목록 / 생성
@router.get("/trips")
def my_trips(user=CurrentUser, conn=Depends(get_pg)):
    # JOIN + 서브쿼리 + 집계: 내가 속한 여행 목록과 인원 수, 총 지출
    rows = conn.execute(
        """SELECT t.trip_id, t.title, t.destination, t.start_date, t.end_date,
                  t.base_currency, t.budget, tm.role,
                  (SELECT COUNT(*) FROM trip_members m WHERE m.trip_id = t.trip_id)            AS member_count,
                  (SELECT COALESCE(SUM(e.amount_base),0) FROM expenses e WHERE e.trip_id = t.trip_id) AS total_spent
             FROM trips t
             JOIN trip_members tm ON tm.trip_id = t.trip_id
            WHERE tm.user_id = %s
            ORDER BY t.start_date DESC""",
        (user["uid"],),
    ).fetchall()
    covers = covers_for([r["trip_id"] for r in rows])
    return [{**to_float(r), "cover": covers.get(r["trip_id"])} for r in rows]


@router.get("/trips/previews")
def trip_previews(user=CurrentUser, conn=Depends(get_pg)):
    """여행 탭에 마우스만 올려도 보이는 미리보기 — 모든 내 여행을 한 번에 (두 DB 통합)."""
    uid = user["uid"]
    trips = conn.execute(
        """SELECT t.trip_id, t.title, t.destination, t.start_date, t.end_date, t.base_currency, t.budget,
                  (SELECT COALESCE(SUM(e.amount_base),0) FROM expenses e WHERE e.trip_id=t.trip_id) AS total_spent,
                  (SELECT COUNT(*) FROM expenses e WHERE e.trip_id=t.trip_id)                      AS expense_count
             FROM trips t JOIN trip_members tm ON tm.trip_id=t.trip_id AND tm.user_id=%s
            ORDER BY t.start_date DESC""", (uid,)).fetchall()
    ids = [t["trip_id"] for t in trips]
    if not ids:
        return []
    members = {}
    for r in conn.execute("""SELECT tm.trip_id, u.name FROM trip_members tm JOIN users u USING(user_id)
                              WHERE tm.trip_id = ANY(%s) ORDER BY tm.role DESC, u.user_id""", (ids,)).fetchall():
        members.setdefault(r["trip_id"], []).append(r["name"])
    # 여행별 가장 큰 지출 카테고리 (DISTINCT ON)
    top = {r["trip_id"]: to_float(r) for r in conn.execute(
        """SELECT DISTINCT ON (e.trip_id) e.trip_id, c.name, c.icon, c.color, SUM(e.amount_base) AS total
             FROM expenses e JOIN categories c ON c.category_id=e.category_id
            WHERE e.trip_id = ANY(%s)
            GROUP BY e.trip_id, c.category_id ORDER BY e.trip_id, total DESC""", (ids,)).fetchall()}
    bal = {r["trip_id"]: float(r["paid"] - r["owed"] + r["sent"] - r["received"]) for r in conn.execute(
        "SELECT * FROM member_balances WHERE user_id=%s AND trip_id = ANY(%s)", (uid, ids)).fetchall()}
    # MongoDB: 일정 진행률과 다음 일정
    prog = {}
    for d in mongo().itineraries.find({"trip_id": {"$in": ids}}, {"_id": 0}).sort([("trip_id", 1), ("day", 1)]):
        p = prog.setdefault(d["trip_id"], {"items": 0, "done": 0, "next": None})
        for it in sorted(d.get("items", []), key=lambda x: x.get("time", "")):
            p["items"] += 1
            if it.get("done"):
                p["done"] += 1
            elif p["next"] is None:
                p["next"] = f"Day {d['day']} {it.get('time', '')} {it.get('place', '')}"
    covers = covers_for(ids)
    today = date.today()
    out = []
    for t in trips:
        t = to_float(t)
        status = "upcoming" if t["start_date"] > today else "ongoing" if t["end_date"] >= today else "done"
        out.append({**t, "cover": covers.get(t["trip_id"]), "members": members.get(t["trip_id"], []),
                    "top_category": top.get(t["trip_id"]),
                    "my_balance": round(bal.get(t["trip_id"], 0.0), 2), "status": status,
                    "itinerary": prog.get(t["trip_id"], {"items": 0, "done": 0, "next": None})})
    return out


@router.post("/trips", status_code=201)
def create_trip(body: TripIn, user=CurrentUser, conn=Depends(get_pg)):
    if body.end_date < body.start_date:
        raise HTTPException(400, "종료일이 시작일보다 빠릅니다.")
    cur = body.base_currency.upper()
    if not conn.execute("SELECT 1 FROM exchange_rates WHERE currency=%s", (cur,)).fetchone():
        raise HTTPException(400, f"지원하지 않는 통화입니다: {cur}")
    trip_id = conn.execute(
        """INSERT INTO trips(title,destination,start_date,end_date,base_currency,budget,created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING trip_id""",
        (body.title, body.destination, body.start_date, body.end_date, cur, body.budget, user["uid"]),
    ).fetchone()["trip_id"]
    conn.execute("INSERT INTO trip_members(trip_id,user_id,role) VALUES (%s,%s,'owner')", (trip_id, user["uid"]))
    sent = []
    for c in body.companions:
        if not (c.name.strip() or c.account.strip()):
            continue
        sent.append(invite(conn,trip_id,user["uid"],c))
    ensure_itinerary_days(trip_id, body.start_date, body.end_date)
    return {"trip_id": trip_id,"sent":sent}


# ---------------------------------------------------------------- 상세 / 수정 / 삭제
@router.get("/trips/{trip_id}")
def trip_detail(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    trip = to_float(require_member(conn, trip_id, user["uid"]))
    trip["members"] = conn.execute(
        """SELECT u.user_id, u.username, u.name, u.email, tm.role, (u.password_hash IS NOT NULL) AS has_account
             FROM trip_members tm JOIN users u ON u.user_id = tm.user_id
            WHERE tm.trip_id = %s ORDER BY tm.role DESC, u.user_id""",
        (trip_id,),
    ).fetchall()
    doc = mongo().trip_covers.find_one({"trip_id":trip_id}) or {}
    trip["cover"] = doc.get("image")
    trip["frame"] = doc.get("frame")
    return trip


@router.put("/trips/{trip_id}/cover")
def set_cover(trip_id: int, body: CoverIn, user=CurrentUser, conn=Depends(get_pg)):
    require_member(conn, trip_id, user["uid"])
    if len(body.image) > 3_000_000:
        raise HTTPException(413, "사진은 2MB 이하만 올릴 수 있습니다.")
    if not body.image.startswith(("data:image/", "img/")):
        raise HTTPException(400, "이미지 형식이 아닙니다.")
    mongo().trip_covers.update_one({"trip_id": trip_id},
                                   {"$set": {"trip_id": trip_id, "image": body.image, "frame":{"x":body.x,"y":body.y,"zoom":body.zoom}, "updated_by": user["uid"]}},
                                   upsert=True)
    return {"ok": True}


@router.delete("/trips/{trip_id}/cover")
def delete_cover(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    require_member(conn, trip_id, user["uid"])
    mongo().trip_covers.delete_one({"trip_id": trip_id})
    return {"ok": True}


@router.put("/trips/{trip_id}")
def update_trip(trip_id: int, body: TripUpdate, user=CurrentUser, conn=Depends(get_pg)):
    """여행 기본 정보 수정 (Overview 의 '수정' → '변경 사항 적용')."""
    trip = require_member(conn, trip_id, user["uid"])
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    for k in ("title", "destination"):
        if k in fields:
            fields[k] = fields[k].strip()
            if not fields[k]:
                raise HTTPException(400, "여행 이름과 여행지는 비워 둘 수 없습니다.")

    # 기준 통화: 이미 기준 통화로 환산된 경비 · 정산이 있으면 바꿀 수 없다
    if "base_currency" in fields:
        cur = fields["base_currency"].upper()
        fields["base_currency"] = cur
        if cur == trip["base_currency"].strip():
            del fields["base_currency"]
        else:
            if not conn.execute("SELECT 1 FROM exchange_rates WHERE currency=%s", (cur,)).fetchone():
                raise HTTPException(400, f"지원하지 않는 통화입니다: {cur}")
            if conn.execute("""SELECT 1 FROM expenses WHERE trip_id=%s
                               UNION ALL SELECT 1 FROM settlements WHERE trip_id=%s LIMIT 1""",
                            (trip_id, trip_id)).fetchone():
                raise HTTPException(400, "경비나 정산 기록이 있는 여행은 기준 통화를 바꿀 수 없습니다.")

    # 날짜: 줄어드는 날에 일정이 남아 있으면 막는다
    start = fields.get("start_date", trip["start_date"])
    end = fields.get("end_date", trip["end_date"])
    if end < start:
        raise HTTPException(400, "종료일이 시작일보다 빠릅니다.")
    dates_changed = (start, end) != (trip["start_date"], trip["end_date"])
    if dates_changed:
        n = (end - start).days + 1
        busy = mongo().itineraries.find_one(
            {"trip_id": trip_id, "day": {"$gt": n}, "items.0": {"$exists": True}}, {"day": 1})
        if busy:
            raise HTTPException(400, f"Day {busy['day']} 에 일정이 있어서 여행 기간을 {n}일로 줄일 수 없습니다. 먼저 그 일정을 옮기거나 지워 주세요.")

    if fields:
        sets = ", ".join(f"{k}=%s" for k in fields)
        conn.execute(f"UPDATE trips SET {sets} WHERE trip_id=%s", (*fields.values(), trip_id))

    if dates_changed:   # MongoDB 일정: Day 번호는 그대로, 날짜만 새 기간에 맞춘다
        col = mongo().itineraries
        col.delete_many({"trip_id": trip_id, "day": {"$gt": n}})
        for i in range(n):
            col.update_many({"trip_id": trip_id, "day": i + 1},
                            {"$set": {"date": (start + timedelta(days=i)).isoformat()}})
        ensure_itinerary_days(trip_id, start, end)
    return {"ok": True}


@router.delete("/trips/{trip_id}")
def delete_trip(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    trip = require_member(conn, trip_id, user["uid"])
    if trip["my_role"] != "owner":
        raise HTTPException(403, "여행을 만든 사람만 삭제할 수 있습니다.")
    conn.execute("DELETE FROM trips WHERE trip_id=%s", (trip_id,))  # CASCADE: 멤버/경비/분담/정산
    db = mongo()
    for col in ("itineraries", "destinations", "receipts", "travel_notes", "trip_covers"):
        db[col].delete_many({"trip_id": trip_id})
    return {"ok": True}


# ---------------------------------------------------------------- 동행자
@router.post("/trips/{trip_id}/members", status_code=201)
def add_member(trip_id: int, body: Companion, user=CurrentUser, conn=Depends(get_pg)):
    require_member(conn, trip_id, user["uid"])
    return invite(conn,trip_id,user["uid"],body)

@router.delete("/trips/{trip_id}/members/{member_id}")
def remove_member(trip_id: int, member_id: int, user=CurrentUser, conn=Depends(get_pg)):
    require_member(conn, trip_id, user["uid"])
    used = conn.execute(
        """SELECT 1 FROM expenses e
            WHERE e.trip_id=%s AND (e.paid_by=%s OR EXISTS
                  (SELECT 1 FROM expense_splits s WHERE s.expense_id=e.expense_id AND s.user_id=%s))
            LIMIT 1""",
        (trip_id, member_id, member_id),
    ).fetchone()
    if used:
        raise HTTPException(400, "경비 내역이 있는 동행자는 삭제할 수 없습니다.")
    role = conn.execute("SELECT role FROM trip_members WHERE trip_id=%s AND user_id=%s",
                        (trip_id, member_id)).fetchone()
    if role and role["role"] == "owner":
        raise HTTPException(400, "여행 생성자는 삭제할 수 없습니다.")
    if conn.execute("DELETE FROM trip_members WHERE trip_id=%s AND user_id=%s", (trip_id, member_id)).rowcount:
        trip_code(conn,trip_id,True)
    return {"ok": True}


# ---------------------------------------------------------------- Overview (두 DB 통합)
@router.get("/trips/{trip_id}/overview")
def overview(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    trip = to_float(require_member(conn, trip_id, user["uid"]))

    # --- PostgreSQL
    total = float(conn.execute("SELECT COALESCE(SUM(amount_base),0) AS s FROM expenses WHERE trip_id=%s",
                               (trip_id,)).fetchone()["s"])
    members = conn.execute("SELECT COUNT(*) AS c FROM trip_members WHERE trip_id=%s", (trip_id,)).fetchone()["c"]
    my = conn.execute("SELECT * FROM member_balances WHERE trip_id=%s AND user_id=%s",
                      (trip_id, user["uid"])).fetchone()
    my_balance = float(my["paid"] - my["owed"] + my["sent"] - my["received"]) if my else 0.0
    recent = conn.execute(
        """SELECT e.expense_id, e.title, e.amount, e.currency, e.amount_base, e.spent_at,
                  c.name AS category, c.icon, c.color, u.name AS paid_by_name
             FROM expenses e
             JOIN categories c ON c.category_id = e.category_id
             JOIN users u      ON u.user_id     = e.paid_by
            WHERE e.trip_id=%s ORDER BY e.spent_at DESC, e.expense_id DESC LIMIT 5""",
        (trip_id,),
    ).fetchall()
    by_cat = conn.execute(
        """SELECT c.name, c.icon, c.color, SUM(e.amount_base) AS total
             FROM expenses e JOIN categories c ON c.category_id = e.category_id
            WHERE e.trip_id=%s GROUP BY c.category_id ORDER BY total DESC""",
        (trip_id,),
    ).fetchall()

    # --- MongoDB
    db = mongo()
    days = list(db.itineraries.find({"trip_id": trip_id}, {"_id": 0}).sort("day", 1))
    item_count = sum(len(d.get("items", [])) for d in days)
    done_count = sum(1 for d in days for it in d.get("items", []) if it.get("done"))
    upcoming = None
    for d in days:
        for it in sorted(d.get("items", []), key=lambda x: x.get("time", "")):
            if not it.get("done"):
                upcoming = {"day": d["day"], "date": d["date"], **{k: it.get(k) for k in ("time", "place", "category")}}
                break
        if upcoming:
            break

    return {
        "trip": trip,
        "invite_code": trip_code(conn,trip_id),
        "total_spent": total,
        "remaining_budget": round(trip["budget"] - total, 2),
        "member_count": members,
        "per_person": total / members if members else 0,
        "my_balance": round(my_balance, 2),
        "recent": [to_float(r) for r in recent],
        "by_category": [{**to_float(r), "ratio": float(r["total"]) / total if total else 0} for r in by_cat],
        "itinerary": {"days": len(days), "items": item_count, "done": done_count, "next": upcoming},
        "places": db.destinations.count_documents({"trip_id": trip_id}),
        "notes": db.travel_notes.count_documents({"trip_id": trip_id}),
    }

# TripSync invitations
import hashlib
import re
import secrets

def invite(conn, trip_id, sender, body):
    key = body.account.strip().lower().removeprefix("@")
    if not body.account.strip():
        guest = find_or_create_user(conn, body.name, "")
        conn.execute("INSERT INTO trip_members(trip_id,user_id) VALUES (%s,%s)", (trip_id, guest))
        return {"user_id": guest}
    if not re.fullmatch(r"[a-z0-9_]{3,20}|[^@\s]+@[^@\s]+\.[^@\s]+",key):
        raise HTTPException(400,"아이디 또는 이메일을 확인해 주세요.")
    target = conn.execute("""SELECT user_id,name FROM users WHERE password_hash IS NOT NULL
        AND (username=%s OR lower(email)=%s)""",(key,key)).fetchone()
    recipient = target["user_id"] if target else None
    if conn.execute("SELECT 1 FROM trip_members WHERE trip_id=%s AND user_id=%s",(trip_id,recipient)).fetchone():
        raise HTTPException(409,"이미 함께하는 동행자예요.")
    code = None if target else secrets.token_urlsafe(18)
    digest = hashlib.sha256(code.encode()).hexdigest() if code else None
    row = conn.execute("""INSERT INTO ts_invites(trip_id,sender,recipient,account,secret)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
        (trip_id,sender,recipient,key,digest)).fetchone()
    if not row and not target:
        row=conn.execute("""UPDATE ts_invites SET secret=%s WHERE trip_id=%s AND sender=%s
            AND account=%s AND recipient IS NULL RETURNING id""",(digest,trip_id,sender,key)).fetchone()
    if not row:
        raise HTTPException(409,"이미 초대가 대기 중이에요.")
    return {"invited": target["name"] if target else (body.name.strip() or key), "code":code}

@router.get("/invitations")
def inbox(user=CurrentUser,conn=Depends(get_pg)):
    return conn.execute("""SELECT i.id, i.recipient IS NULL AS locked,
        CASE WHEN i.recipient IS NOT NULL THEN t.title END AS title,u.name AS sender,
        CASE WHEN i.recipient IS NOT NULL THEN t.start_date END AS start_date,
        CASE WHEN i.recipient IS NOT NULL THEN t.end_date END AS end_date
        FROM ts_invites i JOIN trips t USING(trip_id) JOIN users u ON u.user_id=i.sender
        JOIN users me ON me.user_id=%s
        WHERE recipient=me.user_id OR (i.recipient IS NULL AND
            (i.account=me.username OR i.account=lower(me.email)))
        ORDER BY i.id DESC""",(user["uid"],)).fetchall()

def new_trip_code():
    while True:
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
        if not code.isalpha() and not code.isdigit():
            return code


def trip_code(conn, tid, rotate=False):
    row = conn.execute("SELECT code FROM ts_trip_codes WHERE trip_id=%s",(tid,)).fetchone()
    if row and not rotate and len(row["code"]) == 6:
        return row["code"]
    conn.execute("SELECT trip_id FROM trips WHERE trip_id=%s FOR UPDATE",(tid,))
    row = conn.execute("SELECT code FROM ts_trip_codes WHERE trip_id=%s",(tid,)).fetchone()
    if row and not rotate and len(row["code"]) == 6:
        return row["code"]
    if row:
        conn.execute("DELETE FROM ts_trip_codes WHERE trip_id=%s",(tid,))
    if rotate:
        conn.execute("DELETE FROM ts_invites WHERE trip_id=%s AND account LIKE 'code:%%'",(tid,))
    for _ in range(20):
        code = new_trip_code()
        if row and code == row["code"]:
            continue
        if conn.execute("""INSERT INTO ts_trip_codes VALUES (%s,%s)
            ON CONFLICT DO NOTHING RETURNING code""",(tid,code)).fetchone():
            return code
    raise HTTPException(503,"초대 코드를 다시 발급해 주세요.")


@router.post("/trips/{trip_id}/invite-code/rotate")
def rotate_code(trip_id:int,user=CurrentUser,conn=Depends(get_pg)):
    if require_member(conn,trip_id,user["uid"])["my_role"]!="owner":
        raise HTTPException(403,"여행을 만든 사람만 코드를 변경할 수 있어요.")
    return {"code":trip_code(conn,trip_id,True)}


class Claim(BaseModel):
    code: str = Field(min_length=1,max_length=100)

@router.post("/invitations/claim")
def claim(body:Claim,user=CurrentUser,conn=Depends(get_pg)):
    code = body.code.strip().replace("-","").replace(" ","").upper()
    if len(code)==6:
        from db import pg
        with pg() as limit:
            attempts = limit.execute("""INSERT INTO ts_code_limits VALUES (%s,now(),1)
                ON CONFLICT (uid) DO UPDATE SET
                attempts=CASE WHEN ts_code_limits.started<now()-interval '1 minute' THEN 1 ELSE ts_code_limits.attempts+1 END,
                started=CASE WHEN ts_code_limits.started<now()-interval '1 minute' THEN now() ELSE ts_code_limits.started END
                RETURNING attempts""",(user["uid"],)).fetchone()["attempts"]
        if attempts>10:
            raise HTTPException(429,"잠시 후 다시 시도해 주세요.")
        trip=conn.execute("""SELECT t.trip_id,t.created_by FROM ts_trip_codes c
            JOIN trips t USING(trip_id) WHERE c.code=%s FOR SHARE OF c""",(code,)).fetchone()
        if not trip:
            raise HTTPException(400,"유효하지 않은 여행 초대 코드예요.")
        tid,uid=trip["trip_id"],user["uid"]
        if conn.execute("SELECT 1 FROM trip_members WHERE trip_id=%s AND user_id=%s",(tid,uid)).fetchone():
            raise HTTPException(409,"이미 참여 중인 여행이에요.")
        if not conn.execute("SELECT 1 FROM ts_invites WHERE trip_id=%s AND recipient=%s",(tid,uid)).fetchone():
            claimed=conn.execute("""UPDATE ts_invites i SET recipient=u.user_id,secret=NULL
                FROM users u WHERE u.user_id=%s AND i.trip_id=%s AND i.recipient IS NULL
                AND (i.account=u.username OR i.account=lower(u.email))
                AND i.id=(SELECT min(id) FROM ts_invites WHERE trip_id=%s AND recipient IS NULL
                  AND account IN (u.username,lower(u.email))) RETURNING i.id""",(uid,tid,tid)).fetchone()
            if not claimed:
                conn.execute("""INSERT INTO ts_invites(trip_id,sender,recipient,account)
                    VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",(tid,trip["created_by"],uid,f"code:{uid}"))
        return {"ok":True}
    row = conn.execute("""UPDATE ts_invites i SET recipient=u.user_id,secret=NULL
        FROM users u WHERE u.user_id=%s AND i.recipient IS NULL AND i.secret=%s
        AND (u.username=i.account OR lower(u.email)=i.account)
        AND NOT EXISTS (SELECT FROM trip_members m WHERE m.trip_id=i.trip_id AND m.user_id=u.user_id)
        AND NOT EXISTS (SELECT FROM ts_invites j WHERE j.trip_id=i.trip_id AND j.recipient=u.user_id)
        RETURNING i.id""",(user["uid"],hashlib.sha256(body.code.strip().encode()).hexdigest())).fetchone()
    if not row:
        raise HTTPException(400,"초대 코드와 로그인 계정을 확인해 주세요.")
    return {"ok":True}

@router.post("/invitations/{iid}/{action}")
def respond(iid:int,action:str,user=CurrentUser,conn=Depends(get_pg)):
    if action not in ("accept","decline"):
        raise HTTPException(400,"잘못된 요청입니다.")
    row=conn.execute("DELETE FROM ts_invites WHERE id=%s AND recipient=%s RETURNING trip_id",
        (iid,user["uid"])).fetchone()
    if not row:
        raise HTTPException(404,"이미 처리된 초대이거나 권한이 없어요.")
    if action=="accept":
        conn.execute("INSERT INTO trip_members(trip_id,user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                     (row["trip_id"],user["uid"]))
    return row


def prepare_invites():
    from db import pg
    with pg() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS ts_code_limits (
            uid INT PRIMARY KEY REFERENCES users ON DELETE CASCADE,
            started TIMESTAMPTZ NOT NULL, attempts INT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS ts_trip_codes (
            trip_id INT PRIMARY KEY REFERENCES trips(trip_id) ON DELETE CASCADE,
            code TEXT NOT NULL UNIQUE
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS ts_invites (
            id BIGSERIAL PRIMARY KEY, trip_id INT NOT NULL REFERENCES trips ON DELETE CASCADE,
            sender INT NOT NULL REFERENCES users ON DELETE CASCADE,
            recipient INT REFERENCES users ON DELETE CASCADE,account TEXT NOT NULL,secret TEXT UNIQUE,
            UNIQUE(trip_id,recipient), UNIQUE(trip_id,account),
            FOREIGN KEY(trip_id,sender) REFERENCES trip_members(trip_id,user_id) ON DELETE CASCADE
        )""")
        c.execute("CREATE TABLE IF NOT EXISTS ts_upgrades (key TEXT PRIMARY KEY)")
        users = {r["username"]:r["user_id"] for r in c.execute(
            """SELECT * FROM users WHERE username IN ('nayeon','lucas') AND email=username||'@tripsync.com'""")}
        if len(users)==2 and c.execute("INSERT INTO ts_upgrades VALUES ('bangkok-demo') ON CONFLICT DO NOTHING RETURNING key").fetchone():
            r=c.execute("""INSERT INTO trips(title,destination,start_date,end_date,base_currency,created_by)
                VALUES ('Bangkok','방콕',CURRENT_DATE+30,CURRENT_DATE+33,'THB',%s) RETURNING *""",(users['lucas'],)).fetchone()
            c.execute("INSERT INTO trip_members(trip_id,user_id,role) VALUES (%s,%s,'owner')",(r['trip_id'],users['lucas']))
            c.execute("INSERT INTO ts_invites(trip_id,sender,recipient,account) VALUES (%s,%s,%s,'nayeon')",
                (r['trip_id'],users['lucas'],users['nayeon']))
            ensure_itinerary_days(r['trip_id'],r['start_date'],r['end_date'])
            print("Bangkok demo invitation created.")