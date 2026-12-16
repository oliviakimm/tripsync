from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import CurrentUser
from db import get_pg, mongo
from deps import member_ids, rate_between, require_member, to_float
from settlement import minimize_transfers, naive_transfers, q, round_to, unit_for

router = APIRouter(prefix="/api", tags=["settlements"])


def _balances(conn, trip_id):
    rows = conn.execute("SELECT * FROM member_balances WHERE trip_id=%s ORDER BY user_id", (trip_id,)).fetchall()
    out = []
    for r in rows:
        bal = r["paid"] - r["owed"] + r["sent"] - r["received"]
        out.append({**to_float(r), "balance": float(q(bal)), "_bal": q(bal)})
    return out


# ---------------------------------------------------------------- 정산 현황
@router.get("/trips/{trip_id}/settlements")
def settlement_status(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    trip = require_member(conn, trip_id, user["uid"])
    bals = _balances(conn, trip_id)
    names = {b["user_id"]: b["name"] for b in bals}

    optimized = minimize_transfers({b["user_id"]: b["_bal"] for b in bals})

    # 비교용 '단순 송금' 횟수 (경비마다 결제자에게 직접 보내는 경우)
    splits = conn.execute(
        """SELECT e.paid_by AS payer, s.user_id AS "user", s.share_amount AS share
             FROM expense_splits s JOIN expenses e ON e.expense_id = s.expense_id
            WHERE e.trip_id = %s""", (trip_id,)).fetchall()
    naive = naive_transfers(splits)
    has_completed = conn.execute(
        "SELECT 1 FROM settlements WHERE trip_id=%s AND status='completed' LIMIT 1", (trip_id,)).fetchone()

    history = conn.execute(
        """SELECT st.*, f.name AS from_name, t.name AS to_name
             FROM settlements st JOIN users f ON f.user_id=st.from_user JOIN users t ON t.user_id=st.to_user
            WHERE st.trip_id=%s ORDER BY st.status, st.created_at DESC""", (trip_id,)).fetchall()

    for b in bals:
        b.pop("_bal")
    return {
        "base_currency": trip["base_currency"],
        "balances": bals,
        "transfers": [{"from": t["from"], "from_name": names[t["from"]], "to": t["to"],
                       "to_name": names[t["to"]], "amount": float(t["amount"])} for t in optimized],
        "naive_count": None if has_completed else len(naive),
        "optimized_count": len(optimized),
        "history": [to_float(h) for h in history],
        "all_settled": len(optimized) == 0,
    }


@router.post("/trips/{trip_id}/settlements/record", status_code=201)
def record_settlements(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    """현재 계산된 최적 송금안을 '정산 대기' 내역으로 저장 (기존 대기 내역은 교체)."""
    require_member(conn, trip_id, user["uid"])
    bals = _balances(conn, trip_id)
    transfers = minimize_transfers({b["user_id"]: b["_bal"] for b in bals})
    conn.execute("DELETE FROM settlements WHERE trip_id=%s AND status='pending'", (trip_id,))
    for t in transfers:
        conn.execute("INSERT INTO settlements(trip_id,from_user,to_user,amount) VALUES (%s,%s,%s,%s)",
                     (trip_id, t["from"], t["to"], t["amount"]))
    return {"recorded": len(transfers)}


class TransferIn(BaseModel):
    from_user: int
    to_user: int
    amount: float = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)


@router.post("/trips/{trip_id}/transfers", status_code=201)
def direct_transfer(trip_id: int, body: TransferIn, user=CurrentUser, conn=Depends(get_pg)):
    """경비 입력 창의 '송금' 탭: 이미 주고받은 돈을 바로 '완료된 정산'으로 기록."""
    trip = require_member(conn, trip_id, user["uid"])
    members = set(member_ids(conn, trip_id))
    if body.from_user not in members or body.to_user not in members or body.from_user == body.to_user:
        raise HTTPException(400, "보내는 사람과 받는 사람은 서로 다른 여행 멤버여야 합니다.")
    cur = body.currency.upper()
    amount = round_to(round_to(body.amount, unit_for(cur)) * rate_between(conn, cur, trip["base_currency"]),
                      unit_for(trip["base_currency"]))
    sid = conn.execute(
        """INSERT INTO settlements(trip_id,from_user,to_user,amount,status,completed_at)
           VALUES (%s,%s,%s,%s,'completed',now()) RETURNING settlement_id""",
        (trip_id, body.from_user, body.to_user, amount)).fetchone()["settlement_id"]
    return {"settlement_id": sid, "amount": float(amount)}


@router.patch("/settlements/{sid}/complete")
def complete_settlement(sid: int, user=CurrentUser, conn=Depends(get_pg)):
    row = conn.execute("SELECT trip_id, status FROM settlements WHERE settlement_id=%s", (sid,)).fetchone()
    if not row:
        raise HTTPException(404, "정산 내역이 없습니다.")
    require_member(conn, row["trip_id"], user["uid"])
    conn.execute("UPDATE settlements SET status='completed', completed_at=now() WHERE settlement_id=%s", (sid,))
    return {"ok": True}


@router.delete("/settlements/{sid}")
def delete_settlement(sid: int, user=CurrentUser, conn=Depends(get_pg)):
    row = conn.execute("SELECT trip_id FROM settlements WHERE settlement_id=%s", (sid,)).fetchone()
    if not row:
        raise HTTPException(404, "정산 내역이 없습니다.")
    require_member(conn, row["trip_id"], user["uid"])
    conn.execute("DELETE FROM settlements WHERE settlement_id=%s", (sid,))
    return {"ok": True}


# ---------------------------------------------------------------- 지출 분석
@router.get("/trips/{trip_id}/analytics")
def analytics(trip_id: int, user=CurrentUser, conn=Depends(get_pg)):
    trip = to_float(require_member(conn, trip_id, user["uid"]))
    f = lambda rows: [to_float(r) for r in rows]

    by_category = f(conn.execute(
        """SELECT c.name, c.icon, c.color, COUNT(*) AS cnt, SUM(e.amount_base) AS total,
                  ROUND(100.0 * SUM(e.amount_base) / SUM(SUM(e.amount_base)) OVER (), 1) AS pct
             FROM expenses e JOIN categories c ON c.category_id=e.category_id
            WHERE e.trip_id=%s GROUP BY c.category_id ORDER BY total DESC""", (trip_id,)).fetchall())

    by_day = f(conn.execute(
        """SELECT d::date AS day, COALESCE(SUM(e.amount_base),0) AS total
             FROM generate_series(%s::date, %s::date, interval '1 day') d
             LEFT JOIN expenses e ON e.trip_id=%s AND e.spent_at = d::date
            GROUP BY d ORDER BY d""", (trip["start_date"], trip["end_date"], trip_id)).fetchall())

    by_member = f(conn.execute(
        """SELECT user_id, name, paid, owed FROM member_balances WHERE trip_id=%s ORDER BY paid DESC""",
        (trip_id,)).fetchall())

    by_currency = f(conn.execute(
        """SELECT currency, COUNT(*) AS cnt, SUM(amount) AS original, SUM(amount_base) AS converted
             FROM expenses WHERE trip_id=%s GROUP BY currency ORDER BY converted DESC""", (trip_id,)).fetchall())

    # 평균보다 비싼 지출 (서브쿼리)
    above_avg = f(conn.execute(
        """SELECT e.title, e.amount_base, c.name AS category, u.name AS paid_by_name
             FROM expenses e JOIN categories c ON c.category_id=e.category_id JOIN users u ON u.user_id=e.paid_by
            WHERE e.trip_id=%s
              AND e.amount_base > (SELECT AVG(amount_base) FROM expenses WHERE trip_id=%s)
            ORDER BY e.amount_base DESC LIMIT 5""", (trip_id, trip_id)).fetchall())

    # ---- MongoDB Aggregation
    db = mongo()
    schedule_by_cat = list(db.itineraries.aggregate([
        {"$match": {"trip_id": trip_id}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$items.category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]))
    receipt_items = list(db.receipts.aggregate([
        {"$match": {"trip_id": trip_id}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$items.name", "qty": {"$sum": "$items.qty"},
                    "spent": {"$sum": {"$multiply": ["$items.qty", "$items.price"]}}}},
        {"$sort": {"spent": -1}},
        {"$limit": 5},
    ]))
    place_tags = list(db.destinations.aggregate([
        {"$match": {"trip_id": trip_id}},
        {"$unwind": "$tags"},
        {"$group": {"_id": "$tags", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 8},
    ]))

    total = sum(c["total"] for c in by_category)
    days = len(by_day) or 1
    members = len(by_member) or 1
    return {
        "base_currency": trip["base_currency"],
        "budget": trip["budget"],
        "total": total,
        "per_day": total / days,
        "per_person_per_day": total / days / members,
        "by_category": by_category,
        "by_day": [{"day": str(d["day"]), "total": d["total"]} for d in by_day],
        "by_member": by_member,
        "by_currency": by_currency,
        "above_average": above_avg,
        "schedule_by_category": [{"category": s["_id"], "count": s["count"]} for s in schedule_by_cat],
        "top_receipt_items": [{"name": r["_id"], "qty": r["qty"], "spent": r["spent"]} for r in receipt_items],
        "place_tags": [{"tag": t["_id"], "count": t["count"]} for t in place_tags],
    }
