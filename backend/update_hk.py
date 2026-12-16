import json
from datetime import datetime
from pathlib import Path
from db import pg
from settlement import split_shares
from routers.expenses import _save_splits

# N = 김나연 / L = Lucas
# Day | Payer | HKD | Category | Transaction

rows = """26 L 70 교통 공항 → 침사추이 버스
26 N 168 식비 홍콩식 볶음면 & 볶음밥
26 L 48 카페·간식 세븐일레븐 물 & 간식
26 L 520 식비 타이핑쿤 레스토랑
27 N 68 카페·간식 파인애플 번 & 홍콩 밀크티
27 L 14 교통 몽콕행 이층버스
27 L 218 식비 딤섬 & 새우 창펀
27 N 28 카페·간식 홍콩 로컬 베이커리
27 N 24 교통 침사추이 MTR
27 L 268 식비 현지 레스토랑 저녁 식사
27 N 320 식비 센트럴 칵테일 바
27 L 168 식비 란콰이퐁 맥주
27 L 98 교통 숙소 귀가 택시
28 N 108 교통 디즈니랜드 왕복 MTR
28 L 1518 관광 홍콩 디즈니랜드 입장권 (2인)
28 L 158 식비 디즈니랜드 터키 레그
28 N 98 식비 토이스토리 핫도그
28 N 72 카페·간식 미키 와플
28 L 498 식비 홍콩 훠궈 저녁 식사
29 N 108 식비 청힝키 생전포
29 L 58 식비 홍콩식 버거
29 N 32 교통 케네디타운 MTR
29 L 28 카페·간식 홍콩 에그와플
29 N 6 교통 홍콩 딩딩 트램
29 L 336 관광 피크 트램 & 스카이 테라스 (2인)
29 N 138 식비 완탕면 & 우육면
30 L 32 교통 다이아몬드힐 MTR
30 N 88 카페·간식 에그타르트 2개 & 커피
30 N 118 식비 홍콩식 카레라이스 & 밀크티
30 N 70 교통 홍콩 국제공항 이동"""

with pg() as c:
    q = c.execute

    q("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")

    # Find Hong Kong trip only
    trip, = q("""
        SELECT trip_id FROM trips
        WHERE title=%s
        AND destination='홍콩'
        AND base_currency='HKD'
        AND start_date='2026-11-26'
        AND end_date='2026-11-30'
        FOR UPDATE
    """, ("Hong Kong '26",)).fetchall()

    t = trip["trip_id"]

    # Find trip members
    ids = {
        r["username"]: r["user_id"]
        for r in q("""
            SELECT * FROM trip_members
            JOIN users USING(user_id)
            WHERE trip_id=%s
        """, (t,))
    }

    if set(ids) != {"nayeon", "lucas"}:
        raise ValueError("Unexpected trip members")

    pay = {
        "N": ids["nayeon"],
        "L": ids["lucas"]
    }

    # 40% Nayeon / 60% Lucas
    weights = {
        pay["N"]: 2,
        pay["L"]: 3
    }

    # Read current expenses
    old = q("""
        SELECT * FROM expenses
        WHERE trip_id=%s FOR UPDATE
    """, (t,)).fetchall()

    # Original demo transactions
    demo = {
        "팀호완 딤섬": 42000,
        "세븐일레븐 (편의점)": 21000,
        "브렉퍼스트 카페 (아침)": 18000,
        "간식": 4500,
        "카페": 9400,
        "타이핑쿤 레스토랑 (Tai Ping Koon)": 105000
    }

    keep = {
        "인천 ↔ 홍콩 항공권 (2인)",
        "침사추이 호텔 4박"
    }

    # Prevent duplicate imports or unexpected overwrites
    if len(old) != 8 or {
        e["title"] for e in old
    } != keep | set(demo):
        raise ValueError(
            "Expenses changed or already imported"
        )

    if q("""
        SELECT 1 FROM settlements
        WHERE trip_id=%s
    """, (t,)).fetchone():
        raise ValueError("Existing settlements")

    splits = q("""
        SELECT s.* FROM expense_splits s
        JOIN expenses USING(expense_id)
        WHERE trip_id=%s
    """, (t,)).fetchall()

    for e in old:
        if e["title"] in demo:
            if (
                e["currency"] != "KRW"
                or e["amount"] != demo[e["title"]]
                or e["memo"]
            ):
                raise ValueError(
                    "Edited expense: " + e["title"]
                )

    cats = {
        r["name"]: r["category_id"]
        for r in q("SELECT * FROM categories")
    }

    print(rows)

    answer = input(
        "Import Hong Kong expenses with 60/40 split? Type YES: "
    )

    if answer != "YES":
        raise SystemExit("Cancelled")

    # Backup existing expenses and splits (timestamped so it never clashes)
    backup = Path(
        "hk_before_" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
    )
    with backup.open(
        "x", encoding="utf8"
    ) as f:
        json.dump(
            [old, splits],
            f,
            default=str,
            ensure_ascii=False,
            indent=2
        )
    print("Backup saved to", backup)

    # Remove original sample expenses only
    for e in old:
        if e["title"] in demo:
            q("""
                DELETE FROM expenses
                WHERE expense_id=%s
            """, (e["expense_id"],))

    # Insert new Hong Kong expenses
    for line in rows.splitlines():
        day, p, a, cat, title = line.split(" ", 4)

        q("""
            INSERT INTO expenses(
                trip_id,
                category_id,
                title,
                amount,
                currency,
                exchange_rate,
                amount_base,
                paid_by,
                split_type,
                spent_at,
                memo
            )
            VALUES (
                %s, %s, %s, %s,
                'HKD', 1, %s, %s,
                'shares', %s,
                '추정 금액 · 날짜 및 결제자 미확인'
            )
        """, (
            t,
            cats[cat],
            title,
            int(a),
            int(a),
            pay[p],
            "2026-11-" + day
        ))

    # Update split information
    q("""
        UPDATE expenses
        SET split_type='shares',
            memo=CASE
                WHEN memo='반반'
                THEN 'Lucas 60%% · 나연 40%%'
                ELSE memo
            END
        WHERE trip_id=%s
    """, (t,))

    result = q("""
        SELECT * FROM expenses
        WHERE trip_id=%s
    """, (t,)).fetchall()

    # Apply 60/40 to every Hong Kong expense
    for e in result:
        parts = split_shares(
            e["amount_base"],
            weights,
            avoid=e["paid_by"]
        )

        _save_splits(
            c,
            e["expense_id"],
            parts,
            weights
        )

    if len(result) != 32:
        raise ValueError("Unexpected expense count")

print("Hong Kong expenses updated successfully!")
print("Total transactions:", len(result))
print("Total HKD:", sum(e["amount_base"] for e in result))
print("Lucas 60% / Nayeon 40%")