"""라우터 공통 헬퍼: 권한 확인, 환율 변환."""
from decimal import Decimal

from fastapi import HTTPException

from settlement import q


def require_member(conn, trip_id: int, user_id: int) -> dict:
    """여행 멤버만 접근 가능. 여행 정보를 반환."""
    trip = conn.execute(
        """SELECT t.*, tm.role AS my_role
             FROM trips t
             JOIN trip_members tm ON tm.trip_id = t.trip_id AND tm.user_id = %s
            WHERE t.trip_id = %s""",
        (user_id, trip_id),
    ).fetchone()
    if not trip:
        raise HTTPException(404, "여행을 찾을 수 없거나 접근 권한이 없습니다.")
    return trip


def member_ids(conn, trip_id: int) -> list[int]:
    rows = conn.execute("SELECT user_id FROM trip_members WHERE trip_id=%s ORDER BY user_id", (trip_id,)).fetchall()
    return [r["user_id"] for r in rows]


def rate_between(conn, src: str, dst: str) -> Decimal:
    """src 1단위 = ? dst.  (exchange_rates 에 저장된 원화 기준 환율을 이용)"""
    if src == dst:
        return Decimal(1)
    rows = conn.execute(
        "SELECT currency, rate_to_krw FROM exchange_rates WHERE currency IN (%s, %s)", (src, dst)
    ).fetchall()
    r = {row["currency"]: row["rate_to_krw"] for row in rows}
    if src not in r or dst not in r:
        raise HTTPException(400, f"환율 정보가 없습니다: {src} → {dst}")
    # 환산 금액은 전체 정밀도로 계산하고, DB 에는 소수 6자리로 저장된다.
    return Decimal(r[src]) / Decimal(r[dst])


def to_float(row: dict) -> dict:
    """Decimal → float (JSON 직렬화용)."""
    return {k: (float(v) if isinstance(v, Decimal) else v) for k, v in row.items()}


__all__ = ["require_member", "member_ids", "rate_between", "to_float", "q"]
