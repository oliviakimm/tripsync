"""초기화 + 예시 데이터 생성 (가상 홍콩 여행).

    python seed.py

⚠ PostgreSQL 의 TripSync 테이블과 MongoDB 의 TripSync 컬렉션을 모두 지우고 다시 만듭니다.
"""
import os
from datetime import date, timedelta

from auth import hash_password
from db import mongo, pg
from rates import refresh_if_stale
from routers.expenses import ExpenseIn, _compute, _save_splits

HERE = os.path.dirname(__file__)
DEMO_PW = "tripsync123"

USERS = [   # (이름, 로그인 아이디, 이메일)
    ("김나연", "nayeon", "nayeon@tripsync.com"),
    ("이민지", "minji", "minji@tripsync.com"),
    ("박서준", "seojun", "seojun@tripsync.com"),
    ("최하은", "haeun", "haeun@tripsync.com"),
    ("Lucas", "lucas", "lucas@tripsync.com"),
]
# 로그인 계정 없이 이름만 등록된 동행자 (미가입 동행자)
COMPANIONS = ["Melina", "Isabel", "Kohary", "Maria", "David", "Ana", "Angeliki",
              "Chloe", "Fidan", "Marialuisa", "Adriana", "Valerio", "Stefano"]
CATEGORIES = [   # (이름, 아이콘 이름, 색) — 색은 색각 이상 검증을 통과한 순서
    ("숙소", "bed-double", "#257de0"),
    ("식비", "utensils", "#f47230"),
    ("교통", "train-front", "#00b894"),
    ("관광", "ticket", "#f2a600"),
    ("쇼핑", "shopping-bag", "#ee7fac"),
    ("카페·간식", "coffee", "#008a17"),
    ("항공", "plane", "#6a4ce2"),
    ("기타", "ellipsis", "#8a8f98"),
]
# 데모용 고정 환율 (1 단위 = ? 원). 실시간 환율 API 는 추후 확장 기능.
RATES = {"KRW": 1, "HKD": 169.12, "USD": 1324.50, "JPY": 8.19, "EUR": 1426.53,   # 2026-12-15 기준 저장값
         "CNY": 197.90, "HUF": 3.8766, "TWD": 40.03, "THB": 38.89}


def run():
    with pg() as conn:
        # ---------------- PostgreSQL 스키마
        with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
            conn.execute(f.read())

        uid = {}
        for name, username, email in USERS:
            uid[name] = conn.execute(
                "INSERT INTO users(username,name,email,password_hash) VALUES (%s,%s,%s,%s) RETURNING user_id",
                (username, name, email, hash_password(DEMO_PW))).fetchone()["user_id"]
        for name in COMPANIONS:
            uid[name] = conn.execute("INSERT INTO users(name) VALUES (%s) RETURNING user_id", (name,)).fetchone()["user_id"]
        cat = {}
        for name, icon, color in CATEGORIES:
            cat[name] = conn.execute("INSERT INTO categories(name,icon,color) VALUES (%s,%s,%s) RETURNING category_id",
                                     (name, icon, color)).fetchone()["category_id"]
        for cur, r in RATES.items():
            conn.execute("INSERT INTO exchange_rates(currency,rate_to_krw) VALUES (%s,%s)", (cur, r))
        live = refresh_if_stale(conn, force=True)        # 인터넷이 되면 오늘 환율로 갱신

        def make_trip(title, dest, start, end, cur, budget, members):
            tid = conn.execute(
                """INSERT INTO trips(title,destination,start_date,end_date,base_currency,budget,created_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING trip_id""",
                (title, dest, start, end, cur, budget, uid[members[0]])).fetchone()["trip_id"]
            for i, m in enumerate(members):
                conn.execute("INSERT INTO trip_members(trip_id,user_id,role) VALUES (%s,%s,%s)",
                             (tid, uid[m], "owner" if i == 0 else "member"))
            return conn.execute("SELECT * FROM trips WHERE trip_id=%s", (tid,)).fetchone()

        def add(trip, title, category, amount, currency, payer, day, people=None, x=None, fixed=None, memo=None):
            """Splitser 방식: people = 1x 로 나눌 사람(기본 전원), x = {이름: 배수}, fixed = {이름: 고정 금액}"""
            members = [r["name"] for r in conn.execute(
                "SELECT u.name FROM trip_members tm JOIN users u USING(user_id) WHERE tm.trip_id=%s ORDER BY u.user_id",
                (trip["trip_id"],)).fetchall()]
            weights = {p: 1 for p in (people if people is not None else members)}
            weights.update(x or {})
            for p in (fixed or {}):
                if people is None and not x:
                    weights.pop(p, None)          # 고정 금액만 낸 사람은 나머지 분할에서 제외
            body = ExpenseIn(
                title=title, category_id=cat[category], amount=amount, currency=currency,
                paid_by=uid[payer], split_type="shares",
                spent_at=trip["start_date"] + timedelta(days=day - 1), memo=memo,
                values={str(uid[k]): v for k, v in weights.items() if v},
                fixed={str(uid[k]): v for k, v in (fixed or {}).items()},
            )
            rate, base, shares, ratios = _compute(conn, trip, body)
            eid = conn.execute(
                """INSERT INTO expenses(trip_id,category_id,title,amount,currency,exchange_rate,amount_base,
                                        paid_by,split_type,spent_at,memo)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING expense_id""",
                (trip["trip_id"], body.category_id, title, amount, currency, rate, base,
                 body.paid_by, "shares", body.spent_at, memo)).fetchone()["expense_id"]
            _save_splits(conn, eid, shares, ratios)
            return eid

        # ================= Trip 1: 홍콩 여행 (메인) — 나와 Lucas 2명, 원화로 결제한 금액을 HKD 로 환산
        # 항공권 · 호텔은 반반, 식비 · 간식은 결제한 사람 본인 몫
        hk = make_trip("Hong Kong '26", "홍콩", date(2026, 11, 26), date(2026, 11, 30), "HKD", 8000,
                       ["김나연", "Lucas"])
        add(hk, "인천 ↔ 홍콩 항공권 (2인)", "항공", 627500, "KRW", "Lucas", 1, memo="반반")
        add(hk, "침사추이 호텔 4박", "숙소", 434000, "KRW", "김나연", 1, memo="반반")
        e_dimsum = add(hk, "팀호완 딤섬", "식비", 42000, "KRW", "Lucas", 1, people=["Lucas"])
        add(hk, "세븐일레븐 (편의점)", "카페·간식", 21000, "KRW", "Lucas", 1, people=["Lucas"])
        add(hk, "브렉퍼스트 카페 (아침)", "식비", 18000, "KRW", "Lucas", 2, people=["Lucas"])
        e_tpk = add(hk, "타이핑쿤 레스토랑 (Tai Ping Koon)", "식비", 105000, "KRW", "Lucas", 2, people=["Lucas"])
        add(hk, "간식", "카페·간식", 4500, "KRW", "김나연", 3, people=["김나연"])
        add(hk, "카페", "카페·간식", 9400, "KRW", "김나연", 4, people=["김나연"])

        # ================= Trip 2~6: 탭 미리보기용 여행들 (예시 데이터)
        sh = make_trip("Shanghai '26", "상하이", date(2026, 8, 14), date(2026, 8, 17), "CNY", 18000,
                       ["김나연", "이민지", "박서준", "최하은"])
        add(sh, "인천 ↔ 푸동 항공권 (4인)", "항공", 1560000, "KRW", "최하은", 1)
        add(sh, "와이탄 호텔 3박", "숙소", 3600, "CNY", "박서준", 1)
        add(sh, "자기부상열차", "교통", 200, "CNY", "이민지", 1)
        add(sh, "난샹 샤오룽바오", "식비", 280, "CNY", "김나연", 1)
        add(sh, "동방명주 전망대", "관광", 640, "CNY", "최하은", 2)
        add(sh, "신천지 카페", "카페·간식", 168, "CNY", "이민지", 2)
        add(sh, "예원 기념품", "쇼핑", 420, "CNY", "김나연", 2, people=[], fixed={"김나연": 180, "최하은": 240})
        add(sh, "훠궈 저녁", "식비", 760, "CNY", "박서준", 2, x={"박서준": 2}, memo="많이 먹은 서준 2x")
        add(sh, "상하이 디즈니랜드", "관광", 1900, "CNY", "박서준", 3, people=["이민지", "박서준", "최하은"])
        add(sh, "디디 택시", "교통", 156, "CNY", "이민지", 4)

        bud = make_trip("Budapest '26", "부다페스트", date(2026, 1, 5), date(2026, 1, 8), "HUF", 400000,
                        ["김나연", "Maria", "David"])
        add(bud, "부다 성 근처 호텔 3박", "숙소", 168000, "HUF", "김나연", 1)
        add(bud, "어부의 요새 전망대", "관광", 12000, "HUF", "Maria", 1)
        add(bud, "굴라쉬 저녁", "식비", 27000, "HUF", "David", 1)
        add(bud, "세체니 온천", "관광", 39000, "HUF", "Maria", 2)
        add(bud, "뉴욕 카페", "카페·간식", 22200, "HUF", "김나연", 2)
        add(bud, "트램 24시간권", "교통", 7500, "HUF", "David", 3)

        ath = make_trip("Athens '26", "아테네", date(2026, 1, 9), date(2026, 1, 12), "EUR", 1200,
                        ["김나연", "Melina", "Isabel", "Kohary"])
        add(ath, "플라카 에어비앤비 3박", "숙소", 520, "EUR", "김나연", 1)
        add(ath, "메트로 공항선", "교통", 36, "EUR", "Melina", 1)
        add(ath, "아크로폴리스 입장권", "관광", 120, "EUR", "Isabel", 2)
        add(ath, "수블라키 점심", "식비", 48, "EUR", "Kohary", 2)
        add(ath, "프레도 에스프레소", "카페·간식", 16, "EUR", "Melina", 2)
        add(ath, "무사카 & 그릭 샐러드 저녁", "식비", 104, "EUR", "Isabel", 3)
        add(ath, "올리브오일 기념품", "쇼핑", 45, "EUR", "김나연", 3, people=[], fixed={"김나연": 25, "Kohary": 20})

        lis = make_trip("Lisbon '26", "리스본", date(2026, 2, 14), date(2026, 2, 18), "EUR", 1000,
                        ["김나연", "Ana", "Angeliki"])
        add(lis, "바이샤 호텔 4박", "숙소", 600, "EUR", "김나연", 1)
        add(lis, "28번 트램", "교통", 9, "EUR", "Ana", 1)
        add(lis, "아우구스타 개선문 전망대", "관광", 15, "EUR", "Angeliki", 2)
        add(lis, "파스테이스 드 벨렝 에그타르트", "카페·간식", 14.4, "EUR", "Ana", 2)
        add(lis, "해산물 저녁", "식비", 96, "EUR", "김나연", 2)
        add(lis, "신트라 당일치기 기차", "교통", 13.8, "EUR", "Angeliki", 3)

        rom = make_trip("Rome '26", "로마", date(2026, 2, 19), date(2026, 2, 22), "EUR", 2500,
                        ["김나연", "Chloe", "Fidan", "Marialuisa", "Adriana", "Valerio", "Stefano"])
        add(rom, "트라스테베레 아파트 3박", "숙소", 840, "EUR", "Chloe", 1)
        add(rom, "바티칸 박물관 · 시스티나 성당", "관광", 175, "EUR", "김나연", 2)
        add(rom, "젤라또", "카페·간식", 28, "EUR", "Fidan", 2)
        add(rom, "카르보나라 저녁", "식비", 210, "EUR", "Valerio", 2)
        add(rom, "아페리티보", "식비", 63, "EUR", "Adriana", 2)
        add(rom, "콜로세움 입장권", "관광", 126, "EUR", "Stefano", 3)
        add(rom, "트레비 분수 근처 피자", "식비", 91, "EUR", "Marialuisa", 3)
        add(rom, "테르미니 → 공항 기차", "교통", 14, "EUR", "김나연", 4, people=["김나연"])

        # ================= Trip 7: 방콕 — Lucas 혼자, 항공 · 숙소 · 보트 투어 모두 Lucas 결제 (예시 금액)
        bkk = make_trip("Bangkok", "방콕", date(2027, 1, 14), date(2027, 1, 17), "THB", 0, ["Lucas"])
        add(bkk, "인천 → 방콕 항공권 (편도)", "항공", 268000, "KRW", "Lucas", 1, memo="예시 금액")
        add(bkk, "방콕 호텔 3박", "숙소", 5400, "THB", "Lucas", 1, memo="예시 금액")
        add(bkk, "짜오프라야강 보트 투어", "관광", 1500, "THB", "Lucas", 2, memo="예시 금액")

    # ---------------- MongoDB
    db = mongo()
    for col in ("itineraries", "destinations", "receipts", "travel_notes", "trip_covers"):
        db[col].drop()
    db.itineraries.create_index([("trip_id", 1), ("day", 1)], unique=True)
    db.destinations.create_index("trip_id")
    db.receipts.create_index("expense_id", unique=True)
    db.travel_notes.create_index("trip_id")
    db.trip_covers.create_index("trip_id", unique=True)

    t1 = hk["trip_id"]
    # 여행 대표 사진 (직접 찍은 사진). 화면에서 바꾸거나 새로 올릴 수 있다.
    db.trip_covers.insert_many([{"trip_id": t["trip_id"], "image": f"img/{name}.jpg"} for t, name in
                                [(hk, "hongkong"), (sh, "shanghai"), (bud, "budapest"), (ath, "athens"),
                                 (lis, "lisbon"), (rom, "rome"), (bkk, "bangkok")]])
    n = 0

    def item(time, place, category, memo=None, reservation=None, done=True):
        nonlocal n
        n += 1
        d = {"item_id": f"seed{n:04d}", "time": time, "place": place, "category": category, "done": done}
        if memo:
            d["memo"] = memo
        if reservation:
            d["reservation"] = reservation
        return d

    days1 = [
        ("도착 & 침사추이", [
            item("10:30", "홍콩 국제공항 도착", "교통", reservation={"provider": "Cathay Pacific", "code": "CX411"}),
            item("12:00", "호텔 체크인 · 침사추이", "숙소", reservation={"provider": "Agoda", "code": "AG-77120"}),
            item("13:00", "팀호완 딤섬", "식사", "하가우 · 차슈바오 필수"),
            item("17:30", "빅토리아 피크", "관광", "피크트램 줄 길다 → 일찍 가기"),
            item("22:00", "세븐일레븐", "쇼핑", "물 · 간식"),
        ]),
        ("몽콕 · 야경", [
            item("09:00", "브렉퍼스트 카페", "식사"),
            item("11:00", "웡타이신 사원", "관광"),
            item("15:00", "몽콕 레이디스 마켓", "쇼핑"),
            item("19:00", "타이핑쿤 레스토랑", "식사", "스위스 소스 윙 · 수플레"),
            item("20:00", "심포니 오브 라이트", "관광", "스타의 거리에서 관람"),
        ]),
        ("디즈니랜드", [
            item("09:30", "홍콩 디즈니랜드", "관광", reservation={"provider": "Klook", "code": "KL-4821"}),
            item("15:00", "간식", "카페"),
        ]),
        ("센트럴 · 소호", [
            item("10:00", "스타페리 · 센트럴", "교통"),
            item("11:30", "미드레벨 에스컬레이터", "관광"),
            item("15:00", "카페", "카페", "소호"),
        ]),
        ("귀국", [
            item("10:00", "체크아웃 · 에어포트 익스프레스", "교통", done=False),
            item("13:40", "홍콩 국제공항 출발", "교통", reservation={"provider": "Cathay Pacific", "code": "CX418"},
                 done=False),
        ]),
    ]
    for i, (title, items) in enumerate(days1):
        db.itineraries.insert_one({"trip_id": t1, "day": i + 1,
                                   "date": (hk["start_date"] + timedelta(days=i)).isoformat(),
                                   "title": title, "items": items})
    def plan(trip, days):
        for i, (title, items) in enumerate(days):
            db.itineraries.insert_one({"trip_id": trip["trip_id"], "day": i + 1,
                                       "date": (trip["start_date"] + timedelta(days=i)).isoformat(),
                                       "title": title, "items": items})

    plan(sh, [
        ("와이탄", [item("11:00", "푸동 공항 도착", "교통"), item("19:30", "와이탄 야경", "관광")]),
        ("예원 · 신천지", [item("10:00", "예원", "관광"), item("15:00", "신천지 카페", "카페"), item("19:00", "훠궈", "식사")]),
        ("디즈니", [item("09:00", "상하이 디즈니랜드", "관광")]),
        ("귀국", [item("12:00", "디디 택시 → 공항", "교통")]),
    ])
    plan(bud, [
        ("부다 성", [item("14:00", "부다페스트 공항 도착", "교통"), item("16:30", "어부의 요새", "관광", "국회의사당 전망"),
                    item("19:00", "굴라쉬 저녁", "식사")]),
        ("온천 · 카페", [item("10:00", "세체니 온천", "관광"), item("16:00", "뉴욕 카페", "카페")]),
        ("도나우 강", [item("18:00", "국회의사당 야경", "관광")]),
        ("이동", [item("09:00", "아테네로 이동", "항공")]),
    ])
    plan(ath, [
        ("플라카", [item("13:00", "아테네 공항 도착", "교통"), item("15:00", "플라카 산책", "관광")]),
        ("아크로폴리스", [item("08:30", "아크로폴리스 · 파르테논", "관광", "아침 일찍 가기"), item("12:30", "수블라키 점심", "식사")]),
        ("시내", [item("10:00", "국립 고고학 박물관", "관광"), item("19:00", "무사카 저녁", "식사")]),
        ("귀국", [item("11:00", "메트로 → 공항", "교통")]),
    ])
    plan(lis, [
        ("바이샤", [item("15:00", "리스본 도착", "교통"), item("17:00", "아우구스타 거리", "관광")]),
        ("벨렝", [item("10:00", "아우구스타 개선문 전망대", "관광"), item("14:00", "파스테이스 드 벨렝", "카페")]),
        ("신트라", [item("09:00", "신트라 당일치기", "관광")]),
        ("알파마", [item("11:00", "28번 트램", "교통"), item("19:30", "파두 공연", "관광")]),
        ("이동", [item("10:00", "로마로 이동", "항공")]),
    ])
    plan(rom, [
        ("트라스테베레", [item("13:00", "로마 도착", "교통"), item("19:00", "트라스테베레 산책", "관광")]),
        ("바티칸", [item("09:00", "바티칸 박물관 · 시스티나 성당", "관광", "천장화 꼭 보기"), item("20:00", "카르보나라", "식사")]),
        ("고대 로마", [item("10:00", "콜로세움 · 포로 로마노", "관광"), item("16:00", "트레비 분수", "관광")]),
        ("귀국", [item("09:00", "테르미니 → 공항", "교통")]),
    ])

    plan(bkk, [("", [])] * 4)   # 방콕: 일정은 비워 둔 4일

    # 장소: 종류마다 필드 구조가 다르다 (MongoDB 의 유연한 스키마)
    db.destinations.insert_many([
        {"trip_id": t1, "name": "빅토리아 피크", "type": "관광지", "address": "The Peak, Hong Kong",
         "tags": ["야경", "필수", "전망"], "must_visit": True, "location": {"lat": 22.2759, "lng": 114.1455},
         "extra": {"입장료": "피크트램 왕복 HK$88", "추천시간": "일몰 1시간 전"}},
        {"trip_id": t1, "name": "팀호완 (삼수이포)", "type": "맛집", "address": "9-11 Fuk Wing St",
         "tags": ["딤섬", "미슐랭", "가성비"], "must_visit": True,
         "extra": {"대표메뉴": ["차슈바오", "하가우", "청펀"], "웨이팅": "30분"}},
        {"trip_id": t1, "name": "홍콩 디즈니랜드", "type": "관광지", "address": "Lantau Island",
         "tags": ["테마파크", "필수"], "must_visit": True,
         "extra": {"운영시간": "10:00-21:00", "예약": "Klook 모바일 티켓"}},
        {"trip_id": t1, "name": "레이디스 마켓", "type": "쇼핑", "address": "Tung Choi St, Mong Kok",
         "tags": ["야시장", "기념품", "흥정"], "must_visit": False, "extra": {"팁": "현금 준비, 흥정 필수"}},
        {"trip_id": t1, "name": "타이청 베이커리", "type": "맛집", "address": "35 Lyndhurst Terrace",
         "tags": ["디저트", "에그타르트"], "must_visit": False, "extra": {"가격대": "HK$10~"}},
        {"trip_id": t1, "name": "스타의 거리", "type": "관광지", "address": "Tsim Sha Tsui Promenade",
         "tags": ["야경", "무료"], "must_visit": False, "extra": {"쇼": "심포니 오브 라이트 20:00"}},
        {"trip_id": t1, "name": "웡타이신 사원", "type": "관광지", "address": "2 Chuk Yuen Village",
         "tags": ["사원", "전통"], "must_visit": False, "extra": {"입장료": "무료"}},
    ])

    db.receipts.insert_many([
        {"expense_id": e_dimsum, "trip_id": t1, "store": "Tim Ho Wan", "uploaded_by": uid["Lucas"],
         "items": [{"name": "하가우", "qty": 2, "price": 9000}, {"name": "차슈바오", "qty": 2, "price": 7000},
                   {"name": "밀크티", "qty": 2, "price": 5000}],
         "items_total": 42000, "note": "카드 결제 (원화)", "uploaded_at": "2026-11-19T13:40:00+08:00"},
        {"expense_id": e_tpk, "trip_id": t1, "store": "Tai Ping Koon", "uploaded_by": uid["Lucas"],
         "items": [{"name": "스위스 소스 치킨윙", "qty": 1, "price": 38000}, {"name": "수플레", "qty": 1, "price": 32000},
                   {"name": "소고기 볶음면", "qty": 1, "price": 35000}],
         "items_total": 105000, "note": "카드 결제 (원화)", "uploaded_at": "2026-11-20T21:05:00+08:00"},
    ])

    db.travel_notes.insert_many([
        {"trip_id": t1, "author_id": 1, "content": "옥토퍼스 카드는 공항에서 바로 사기! 보증금 없음.",
         "tags": ["교통", "팁"], "created_at": "2026-11-19T11:00:00+08:00"},
        {"trip_id": t1, "author_id": uid["Lucas"], "content": "피크트램은 오후 4시 전에 가야 줄이 짧아요.",
         "tags": ["관광"], "created_at": "2026-11-19T18:30:00+08:00"},
        {"trip_id": t1, "author_id": uid["Lucas"], "content": "타이핑쿤은 수플레를 식사 시작할 때 미리 주문하기 🙂",
         "tags": ["쇼핑", "팁"], "created_at": "2026-11-20T16:00:00+08:00"},
    ])
    print("✅ Seed 완료 —", "실시간 환율 적용" if live else "저장된 환율 사용 (인터넷 연결 안 됨)")
    print(f"   데모 계정 아이디: {', '.join(u for _, u, _ in USERS)}  /  비밀번호: {DEMO_PW}")


if __name__ == "__main__":
    run()
