from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import CurrentUser
from db import get_pg, mongo
from deps import member_ids, q, rate_between, require_member, to_float
from rates import refresh_if_stale
from settlement import convert_shares, round_to, split_expense, split_shares, unit_for

router = APIRouter(prefix="/api", tags=["expenses"])


class ExpenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    category_id: int
    amount: float = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    paid_by: int
    split_type: str = Field(default="shares", pattern="^(shares|equal|amount|ratio)$")
    spent_at: date
    memo: str | None = None
    # shares (Splitser 방식, 화면 기본값): values = {uid: 배수 1x·2x…}, fixed = {uid: 고정 금액(결제 통화)}
    participants: list[int] = []          # equal: 분담 대상
    values: dict[str, float] = {}         # shares: 배수 / amount: 결제통화 금액 / ratio: 비율
    fixed: dict[str, float] = {}          # shares: 고정 금액


class ReceiptItem(BaseModel):
    name: str
    qty: float = 1
    price: float = 0


class ReceiptIn(BaseModel):
    store: str | None = None
    items: list[ReceiptItem] = []
    image: str | None = None              # data:image/...;base64,...
    note: str | None = None


def _compute(conn, trip, body: ExpenseIn):
    """환율 적용 + 분할 계산 → (rate, amount_base, {uid: share}, ratios)"""
    members = set(member_ids(conn, trip["trip_id"]))
    if body.paid_by not in members:
        raise HTTPException(400, "결제자는 여행 멤버여야 합니다.")
    cur = body.currency.upper()
    refresh_if_stale(conn)                           # 저장 시점의 실시간 환율 적용 (실패하면 저장된 환율)
    rate = rate_between(conn, cur, trip["base_currency"])
    amount = round_to(body.amount, unit_for(cur))
    unit = unit_for(trip["base_currency"])           # KRW·JPY 기준 여행은 1원/1엔 단위
    amount_base = round_to(amount * rate, unit)

    values = {int(k): Decimal(str(v)) for k, v in body.values.items() if v and float(v) > 0}
    fixed = {int(k): Decimal(str(v)) for k, v in body.fixed.items() if v and float(v) > 0}
    if not (set(values) | set(fixed) | set(body.participants)) <= members:
        raise HTTPException(400, "분담 대상은 여행 멤버여야 합니다.")
    try:
        if body.split_type == "shares":
            # 1) 결제 통화로 고정 금액 + 배수 분할  2) 기준 통화로 환산 (끝전은 결제자 말고 다른 사람에게)
            orig = split_shares(amount, values, fixed, unit_for(cur), avoid=body.paid_by)
            shares = convert_shares(orig, amount_base, unit, avoid=body.paid_by)
            ratios = {u: (values.get(u), fixed.get(u)) for u in shares}
        elif body.split_type == "equal":
            parts = body.participants or sorted(members)
            shares = split_expense(amount_base, "equal", parts, unit=unit)
            ratios = {}
        elif body.split_type == "amount":
            if round_to(sum(values.values()), unit_for(cur)) != amount:
                raise ValueError(f"금액 분할 합계({round_to(sum(values.values()), unit_for(cur))})가 결제 금액({amount})과 다릅니다.")
            # 결제 통화 금액을 기준 통화로 환산할 때 끝전 오차가 없도록 비율로 재분배
            shares = split_expense(amount_base, "ratio", [], values, unit=unit)
            ratios = {}
        else:
            shares = split_expense(amount_base, "ratio", [], values, unit=unit)
            ratios = values
    except ValueError as e:
        raise HTTPException(400, str(e))
    return rate, amount_base, shares, ratios


def _save_splits(conn, eid, shares, ratios):
    """ratios[uid] = 배수 또는 (배수, 고정 금액)"""
    conn.execute("DELETE FROM expense_splits WHERE expense_id=%s", (eid,))
    for uid, share in shares.items():
        r = ratios.get(uid)
        weight, fix = r if isinstance(r, tuple) else (r, None)
        conn.execute("""INSERT INTO expense_splits(expense_id,user_id,share_amount,ratio,fixed_amount)
                        VALUES (%s,%s,%s,%s,%s)""", (eid, uid, share, weight, fix))


def _expense_trip(conn, eid, uid):
    row = conn.execute("SELECT trip_id FROM expenses WHERE expense_id=%s", (eid,)).fetchone()
    if not row:
        raise HTTPException(404, "경비를 찾을 수 없습니다.")
    return require_member(conn, row["trip_id"], uid)


# ---------------------------------------------------------------- 목록 / 등록
@router.get("/trips/{trip_id}/expenses")
def list_expenses(trip_id: int, category_id: int | None = None, user=CurrentUser, conn=Depends(get_pg)):
    require_member(conn, trip_id, user["uid"])
    sql = """SELECT e.*, c.name AS category, c.icon, c.color, u.name AS paid_by_name,
                    (SELECT STRING_AGG(us.name, ', ' ORDER BY us.user_id)
                       FROM expense_splits s JOIN users us ON us.user_id = s.user_id
                      WHERE s.expense_id = e.expense_id) AS split_names,
                    (SELECT COUNT(*) FROM expense_splits s WHERE s.expense_id = e.expense_id) AS split_count
               FROM expenses e
               JOIN categories c ON c.category_id = e.category_id
               JOIN users u      ON u.user_id     = e.paid_by
              WHERE e.trip_id = %s"""
    params = [trip_id]
    if category_id:
        sql += " AND e.category_id = %s"
        params.append(category_id)
    sql += " ORDER BY e.spent_at DESC, e.expense_id DESC"
    rows = [to_float(r) for r in conn.execute(sql, params).fetchall()]
    # MongoDB: 영수증 존재 여부를 expense_id 로 통합
    ids = [r["expense_id"] for r in rows]
    with_receipt = {d["expense_id"] for d in mongo().receipts.find({"expense_id": {"$in": ids}}, {"expense_id": 1})}
    for r in rows:
        r["has_receipt"] = r["expense_id"] in with_receipt
    return rows


@router.post("/trips/{trip_id}/expenses", status_code=201)
def create_expense(trip_id: int, body: ExpenseIn, user=CurrentUser, conn=Depends(get_pg)):
    trip = require_member(conn, trip_id, user["uid"])
    rate, amount_base, shares, ratios = _compute(conn, trip, body)
    eid = conn.execute(
        """INSERT INTO expenses(trip_id,category_id,title,amount,currency,exchange_rate,amount_base,
                                paid_by,split_type,spent_at,memo)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING expense_id""",
        (trip_id, body.category_id, body.title, round_to(body.amount, unit_for(body.currency.upper())), body.currency.upper(), rate, amount_base,
         body.paid_by, body.split_type, body.spent_at, body.memo),
    ).fetchone()["expense_id"]
    _save_splits(conn, eid, shares, ratios)
    return {"expense_id": eid, "amount_base": float(amount_base),
            "shares": {str(k): float(v) for k, v in shares.items()}}


@router.post("/trips/{trip_id}/expenses/preview")
def preview_expense(trip_id: int, body: ExpenseIn, user=CurrentUser, conn=Depends(get_pg)):
    """저장하지 않고 환산 금액과 분담액만 미리 계산 (입력 폼 실시간 미리보기)."""
    trip = require_member(conn, trip_id, user["uid"])
    rate, amount_base, shares, _ = _compute(conn, trip, body)
    out = {"rate": float(rate), "amount_base": float(amount_base),
           "shares": {str(k): float(v) for k, v in shares.items()}}
    if body.split_type == "shares":   # 화면에는 결제 통화 금액도 함께 표시
        cur = body.currency.upper()
        orig = split_shares(round_to(body.amount, unit_for(cur)), body.values, body.fixed, unit_for(cur), avoid=body.paid_by)
        out["shares_orig"] = {str(k): float(v) for k, v in orig.items()}
    return out


# ---------------------------------------------------------------- 상세 / 수정 / 삭제
@router.get("/expenses/{eid}")
def expense_detail(eid: int, user=CurrentUser, conn=Depends(get_pg)):
    _expense_trip(conn, eid, user["uid"])
    exp = to_float(conn.execute(
        """SELECT e.*, c.name AS category, c.icon, c.color, u.name AS paid_by_name, t.base_currency
             FROM expenses e JOIN categories c ON c.category_id=e.category_id
             JOIN users u ON u.user_id=e.paid_by JOIN trips t ON t.trip_id=e.trip_id
            WHERE e.expense_id=%s""", (eid,)).fetchone())
    exp["splits"] = [to_float(r) for r in conn.execute(
        """SELECT s.user_id, u.name, s.share_amount, s.ratio, s.fixed_amount
             FROM expense_splits s JOIN users u ON u.user_id=s.user_id
            WHERE s.expense_id=%s ORDER BY s.user_id""", (eid,)).fetchall()]
    exp["receipt"] = mongo().receipts.find_one({"expense_id": eid}, {"_id": 0})   # MongoDB 통합
    return exp


@router.put("/expenses/{eid}")
def update_expense(eid: int, body: ExpenseIn, user=CurrentUser, conn=Depends(get_pg)):
    trip = _expense_trip(conn, eid, user["uid"])
    rate, amount_base, shares, ratios = _compute(conn, trip, body)
    conn.execute(
        """UPDATE expenses SET category_id=%s,title=%s,amount=%s,currency=%s,exchange_rate=%s,amount_base=%s,
                  paid_by=%s,split_type=%s,spent_at=%s,memo=%s WHERE expense_id=%s""",
        (body.category_id, body.title, round_to(body.amount, unit_for(body.currency.upper())), body.currency.upper(), rate, amount_base,
         body.paid_by, body.split_type, body.spent_at, body.memo, eid),
    )
    _save_splits(conn, eid, shares, ratios)
    return {"ok": True}


@router.delete("/expenses/{eid}")
def delete_expense(eid: int, user=CurrentUser, conn=Depends(get_pg)):
    _expense_trip(conn, eid, user["uid"])
    conn.execute("DELETE FROM expenses WHERE expense_id=%s", (eid,))
    mongo().receipts.delete_one({"expense_id": eid})
    return {"ok": True}


# ---------------------------------------------------------------- 영수증 (MongoDB)
@router.put("/expenses/{eid}/receipt")
def save_receipt(eid: int, body: ReceiptIn, user=CurrentUser, conn=Depends(get_pg)):
    trip = _expense_trip(conn, eid, user["uid"])
    if body.image and len(body.image) > 3_000_000:
        raise HTTPException(413, "이미지는 2MB 이하만 업로드할 수 있습니다.")
    doc = {
        "expense_id": eid,
        "trip_id": trip["trip_id"],
        "store": body.store,
        "items": [i.model_dump() for i in body.items],
        "items_total": round(sum(i.qty * i.price for i in body.items), 2),
        "note": body.note,
        "uploaded_by": user["uid"],
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    if body.image:
        doc["image"] = body.image
    mongo().receipts.update_one({"expense_id": eid}, {"$set": doc}, upsert=True)
    return {"ok": True}


@router.delete("/expenses/{eid}/receipt")
def delete_receipt(eid: int, user=CurrentUser, conn=Depends(get_pg)):
    _expense_trip(conn, eid, user["uid"])
    mongo().receipts.delete_one({"expense_id": eid})
    return {"ok": True}
