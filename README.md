# TripSync — Collaborative Travel & Financial Management

> 함께 떠나는 여행의 **일정 · 경비 · 정산**을 한곳에서 관리하는 웹 서비스
> 데이터베이스와서버프로그래밍 Term Project · 2344003 김나연

| 구분 | 사용 기술 |
|---|---|
| DB | **PostgreSQL** (정형 데이터: 사용자·여행·경비·분담·정산) + **MongoDB** (문서 데이터: 일정·장소·영수증·노트) |
| API | **FastAPI** (Python 3.10+), psycopg 3, PyMongo |
| UI | HTML / CSS / JavaScript (프레임워크 없음, FastAPI 가 정적 파일로 함께 서빙) |

## 🌐 온라인 데모 (설치 없이 바로 확인)

**주소: https://tripsync-app-production.up.railway.app**

| 아이디 | 비밀번호 |
|---|---|
| `nayeon` | `tripsync123` |

- 위 계정으로 로그인하면 제가 보는 화면(홍콩 여행 등 예시 여행 + 경비 · 일정 · 정산 데이터)이 그대로 보입니다.
- 로그인 화면 아래의 데모 아이디(`nayeon` 등)를 누르면 자동으로 입력됩니다. 다른 데모 계정은 [3. 데모 계정](#3-데모-계정) 참고.
- ⚠ **회원가입으로 새로 만든 계정**은 아직 참여한 여행이 없어서 빈 화면이 보입니다. 데이터를 보려면 데모 계정으로 로그인해 주세요.

![여행 탭 미리보기와 Overview](docs/screenshots/overview-tabs.jpg)

| 경비 입력 (균등 분할 · ₩ → HK$ · US$ 실시간 환산) | 정산 (7인 로마: 송금 21회 → 6회) |
|---|---|
| ![경비 입력](docs/screenshots/expense-input.jpg) | ![정산](docs/screenshots/settlements.jpg) |
| **내 여행** | **지출 분석** |
| ![내 여행](docs/screenshots/trips.jpg) | ![지출 분석](docs/screenshots/analytics.jpg) |

🎬 데모 영상: [docs/demo.mp4](docs/demo.mp4) (90초, 나와 Lucas 의 홍콩 여행으로 전체 사용 흐름)

---

## 1. 폴더 구조

```
tripsync/
├── backend/
│   ├── main.py              # FastAPI 앱 (API + 프론트엔드 서빙)
│   ├── db.py                # PostgreSQL / MongoDB 연결
│   ├── auth.py              # 아이디 로그인 (PBKDF2 비밀번호 해시 + HMAC 토큰)
│   ├── settlement.py        # 경비 분할 · 정산 최소 송금 알고리즘
│   ├── deps.py              # 권한 확인 · 환율 변환
│   ├── schema.sql           # PostgreSQL 테이블 · VIEW
│   ├── seed.py              # 테이블 생성 + 예시 데이터 (홍콩 여행)
│   ├── routers/             # auth / trips / expenses / itinerary / settlements
│   ├── tests/               # 정산 로직 단위 테스트 (pytest)
│   ├── requirements.txt
│   └── .env.example         # DB 접속 정보 예시
├── docs/                    # README 스크린샷 · 데모 영상
└── frontend/
    ├── index.html
    ├── style.css
    ├── app.js
    ├── icons.js             # 카테고리 아이콘 (Lucide, ISC License)
    ├── img/hongkong.jpg     # Hong Kong '26 대표 사진 (난롄 가든)
    └── fonts/               # Pretendard (SIL OFL)
```

## 2. 실행 방법

### 2-1. 준비물
- Python 3.10 이상
- 본인 **PostgreSQL** 서버 (수업 때 사용한 서버) — `tripsync` 데이터베이스를 하나 만들어 둔다.
  ```sql
  CREATE DATABASE tripsync;
  ```
- 본인 **MongoDB** 서버 (로컬 또는 Atlas)

### 2-2. 설치
```bash
cd tripsync/backend
python -m venv venv
# Windows:  venv\Scripts\activate
# macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt
```

### 2-3. DB 접속 정보 설정
`backend/.env.example` 을 복사해 `backend/.env` 로 저장하고 본인 정보로 수정한다.
```ini
PG_DSN=postgresql://postgres:비밀번호@localhost:5432/tripsync
MONGO_URL=mongodb://localhost:27017            # Atlas 라면 mongodb+srv://... 주소
MONGO_DB=tripsync
SECRET_KEY=아무-랜덤-문자열
```

### 2-4. 테이블 생성 + 예시 데이터 넣기
```bash
python seed.py
```
> ⚠ PostgreSQL 의 TripSync 테이블과 MongoDB 의 TripSync 컬렉션을 **지우고 다시 만듭니다.**

### 2-5. 서버 실행
```bash
uvicorn main:app --reload
```
- 화면: **http://localhost:8000**
- API 문서 (Swagger): **http://localhost:8000/docs**
- 연결 확인: http://localhost:8000/api/health

### 2-6. 테스트 (선택)
```bash
python -m pytest -q
```

## 3. 데모 계정

| 이름 | 아이디 | 비밀번호 |
|---|---|---|
| 김나연 | `nayeon` | tripsync123 |
| 이민지 | `minji` | tripsync123 |
| 박서준 | `seojun` | tripsync123 |
| 최하은 | `haeun` | tripsync123 |
| Lucas | `lucas` | tripsync123 |

로그인 화면의 데모 아이디를 누르면 자동으로 입력됩니다. 회원가입(아이디 · 이름 · 비밀번호, 이메일은 선택)으로 새 계정을 만들 수도 있습니다.

예시 여행 7개가 들어 있습니다. 모두 직접 찍은 사진이 대표 사진으로 들어 있습니다.
- **Hong Kong '26** (메인, 11/26 ~ 11/30) — 김나연 + Lucas 2인, HKD 기준. 원화(₩)로 결제한 8건을 HKD 로 환산
  - 항공권 ₩627,500 (Lucas) · 호텔 ₩434,000 (나) → 반반 / 타이핑쿤 ₩105,000 · 세븐일레븐 ₩21,000 · 아침 카페 ₩18,000 · 딤섬 ₩42,000 (Lucas 본인) / 간식 ₩4,500 · 카페 ₩9,400 (나 본인)
  - 정산 결과: 내가 Lucas 에게 ₩96,750 ≈ HK$572 (항공권과 호텔 차액의 절반)
- **Shanghai '26** (4인, CNY) · **Budapest '26** (나 · Maria · David, HUF) · **Athens '26** (나 · Melina · Isabel · Kohary, EUR)
- **Lisbon '26** (나 · Ana · Angeliki, EUR) · **Rome '26** (나 · Chloe · Fidan · Marialuisa · Adriana · Valerio · Stefano, 7인, EUR → 송금 21회 → 6회)
- **Bangkok** (Lucas 1인, THB) — 항공권(편도) · 호텔 3박 · 짜오프라야강 보트 투어, 모두 Lucas 결제 (예시 금액)
- 계정 없이 이름만 등록된 동행자(미가입 동행자)는 로그인 없이도 분담 · 정산에 포함됩니다.
- 제안서의 2인 계산 예시(숙소 2,400 · 식비 800 · 교통 400 → B → A 1,000 HKD)는 `tests/test_settlement.py` 에서 자동으로 확인합니다.

## 4. 사용 방법

1. **로그인** — 아이디 + 비밀번호. 데모 아이디를 누르거나 회원가입.
2. **내 여행** — 카드마다 대표 사진, 총 지출 · 예산, 가장 큰 지출 카테고리, 내 정산, 일정 진행을 바로 보여줍니다.
3. **여행 만들기** — `+ 새 여행 만들기`. 여행 이름, 여행지, 날짜, **기준 통화**, 예산, 동행자 입력.
   - 동행자 칸에 TripSync **아이디**를 쓰면 그 계정과 연결, 가입 전이면 이름만 써도 "미가입 동행자"로 등록됩니다.
   - 여행 날짜 수만큼 일정 문서(Day 1, Day 2 …)가 MongoDB 에 자동 생성됩니다.
4. **여행 탭 미리보기** — 여행 화면 위쪽 탭에 모든 여행이 나옵니다. **마우스만 올려도** 그 여행의 지출 · 예산 · 가장 큰 지출 · 내 정산 · 일정 진행이 미리보기로 뜹니다 (클릭하면 이동).
5. **Overview** — 대표 사진(올리기 · 바꾸기 · 삭제), 총 경비, 남은 예산, 내가 받을/보낼 금액, 일정 진행률, 최근 지출, 카테고리별 비중(아이콘). 제목 옆 `수정` 을 누르면 **여행 이름 · 여행지 · 기간 · 기준 통화 · 예산**을 그 자리에서 고치고 `변경 사항 적용` 으로 저장합니다. (경비가 있는 여행은 기준 통화 고정, 일정이 있는 날은 기간에서 뺄 수 없음)
6. **Itinerary (일정)**
   - 날짜 카드의 `+` 로 일정 추가 (시간, 장소, 종류, 메모, 예약처·예약번호).
   - 체크박스로 완료 표시, 마우스를 올리면 수정 ✎ / 삭제 ✕.
   - `가고 싶은 장소`: 태그와 자유 항목("영업시간: 10:00-22:00")을 저장.
   - `여행 노트`: `#태그` 를 붙여 팁을 공유.
7. **Expenses (경비)** — 입력 방식은 Splitser(WieBetaaltWat)를 참고했습니다.
   - `+ 경비 추가` → 무엇에 썼는지와 **금액**부터. 설명을 보고 **카테고리 아이콘이 자동 선택**됩니다 (예: "호텔" → 숙소, "라멘" → 식비, 직접 바꿀 수 있음).
   - **결제 통화** 선택 (₩ KRW · HK$ HKD · $ USD 버튼, 그 밖의 통화는 목록). 마지막에 쓴 통화를 기억합니다.
   - 금액을 쓰는 즉시 **기준 통화(HKD)와 USD 로 실시간 환산**해서 보여줍니다. 저장할 때는 그 시점 환율로 HKD 환산액을 저장합니다.
   - **결제한 사람** 선택.
   - **분할**: Splitser 와 같은 배치 — `[배수 / 금액 직접 입력]` `[사람 아이콘: 모두 포함·빼기]` `[균등 분할]`, 그 아래 동행자마다 **이름 · 배수(0x, 1x, 2x …) · 금액** 한 줄.
   - **균등 분할**을 누르면 모두 1x. 배수 칸을 누르면 +1x (오른쪽 클릭 / Shift+클릭은 −1x).
   - 사람 옆 **금액 칸에 직접 쓰면 그 사람은 고정 금액**, 남은 금액은 배수대로 자동 분배.
   - 나눠떨어지지 않는 1센트(원·엔은 1원)는 **결제한 사람이 아닌 사람**에게 갑니다.
   - **송금** 탭: 이미 주고받은 돈을 바로 "완료된 정산"으로 기록.
   - 경비를 클릭하면 분담 내역(1x · 2x · 고정)과 **영수증**(상호, 구매 항목, 사진)을 확인·등록.
   - 카테고리 아이콘 칩으로 필터링.
   - 카테고리: 숙소 · 식비 · 카페·간식 · 교통 · 항공 · 관광 · 쇼핑 · 기타 (각각 아이콘)
8. **Settlements (정산)**
   - 개인별 잔액(결제액 − 부담액)과 **최소 송금안**(누가 누구에게 얼마)을 보여줍니다.
   - `정산 요청 기록하기` → 대기 목록에 저장 → 송금 후 `송금 완료` → 잔액에 반영.
   - 실제 송금은 하지 않고 정산 내역만 기록합니다.
9. **Analytics (분석)** — 날짜별 지출 차트, 카테고리별 지출, 동행자별 결제액 vs 부담액, 평균보다 큰 지출, 통화별 결제, MongoDB Aggregation 결과(일정 종류, 영수증 항목, 장소 태그).

## 5. 데이터베이스 설계

### PostgreSQL (정확한 계산 · 무결성)
| 테이블 | 설명 |
|---|---|
| `users` | 사용자: 로그인 **아이디(username)**, 이름, 이메일(선택), 비밀번호 해시 — 아이디가 NULL 이면 미가입 동행자 |
| `trips` | 여행 (기준 통화, 예산, CHECK 제약: 종료일 ≥ 시작일) |
| `trip_members` | 여행 ↔ 사용자 N:M, 역할(owner/member) |
| `categories` | 지출 카테고리 (이름 · 아이콘 이름 · 색) |
| `exchange_rates` | 환율 (1 단위 = ? 원) — 실시간 환율로 자동 갱신, `source` · `updated_at` 기록 |
| `expenses` | 경비 (원래 금액·통화, 적용 환율, 기준 통화 환산액, 결제자, 분할 방식 `shares`) |
| `expense_splits` | 경비별 개인 부담액 + 입력값(배수, 고정 금액) — 분담 합계 = 결제 금액 보장 |
| `settlements` | 정산 기록 (pending / completed) |
| `member_balances` (VIEW) | 개인별 결제액 · 부담액 · 보낸/받은 금액 (Subquery 집계) |

사용한 SQL: PK/FK, ON DELETE CASCADE, CHECK(아이디 형식 정규식 포함), UNIQUE, JOIN, Subquery, GROUP BY 집계, Window 함수(`SUM() OVER()`), `DISTINCT ON`, `ANY(array)`, `generate_series`, `STRING_AGG`, VIEW, 트랜잭션(commit/rollback).

### MongoDB (구조가 유연한 문서)
| 컬렉션 | 문서 구조 |
|---|---|
| `itineraries` | `{trip_id, day, date, title, items: [{item_id, time, place, category, memo, reservation:{...}, done}]}` |
| `destinations` | `{trip_id, name, type, tags: [...], location:{lat,lng}, extra:{장소마다 다른 필드}}` |
| `receipts` | `{expense_id, trip_id, store, items: [{name, qty, price}], image(base64), note}` |
| `travel_notes` | `{trip_id, author_id, content, tags: [...], created_at}` |
| `trip_covers` | `{trip_id, image}` — 여행 대표 사진 (화면에서 1400px 로 줄인 data URL, 또는 이미지 경로) |

사용한 기능: Nested Document, Array, `$push` / `$pull` / positional `$` 업데이트, upsert, `$in` 조회, Aggregation(`$match` · `$unwind` · `$group` · `$sort` · `$limit`), 인덱스.

### 실시간 환율
- `backend/rates.py` 가 [ExchangeRate-API](https://www.exchangerate-api.com) 무료 엔드포인트(키 필요 없음, 하루 1회 갱신)에서 원화 기준 환율을 받아 `exchange_rates` 를 갱신합니다.
- 6시간마다 한 번만 받아오고, 인터넷이 안 되면 저장된 환율(2026-12-15 기준)을 그대로 씁니다. 실패 후 10분 동안은 다시 시도하지 않습니다.
- 경비 입력 창에 환율 갱신 시각과 출처 링크(“Rates By Exchange Rate API”, 제공처 이용 조건)를 표시합니다.

### 두 DB 통합 (FastAPI)
- `GET /api/expenses/{id}` → PostgreSQL 경비·분담 + MongoDB 영수증을 `expense_id` 로 합쳐 반환
- `GET /api/trips/{id}/overview` → PostgreSQL 지출 통계 + MongoDB 일정 진행률을 `trip_id` 로 합쳐 반환
- `GET /api/trips/{id}/expenses` → 경비 목록에 영수증 유무(MongoDB) 표시
- `GET /api/trips/{id}/notes` → MongoDB 노트에 작성자 이름(PostgreSQL) 결합
- `GET /api/trips/previews` → 모든 내 여행의 지출 통계 · 내 정산(PostgreSQL) + 일정 진행 · 대표 사진(MongoDB)을 한 번에 (여행 탭 미리보기)

## 6. 주요 API

| Method | URL | 설명 |
|---|---|---|
| POST | `/api/auth/signup`, `/api/auth/login` | 회원가입 / 아이디 로그인 (토큰 발급) |
| GET | `/api/exchange-rates` | 환율 목록 (오래됐으면 실시간 환율로 먼저 갱신, `?refresh=true` 강제 갱신) |
| GET | `/api/trips` | 내 여행 목록 |
| GET | `/api/trips/previews` | 여행 탭 미리보기 (두 DB 통합) |
| PUT/DELETE | `/api/trips/{id}/cover` | 대표 사진 저장 / 삭제 (MongoDB) |
| POST | `/api/trips` | 여행 생성 (+ 동행자, 일정 문서 생성) |
| GET/PUT/DELETE | `/api/trips/{id}` | 여행 상세 / 수정 / 삭제 |
| POST/DELETE | `/api/trips/{id}/members` | 동행자 추가 / 삭제 |
| GET | `/api/trips/{id}/overview` | 대시보드 (두 DB 통합) |
| GET/POST | `/api/trips/{id}/expenses` | 경비 목록 / 등록 |
| POST | `/api/trips/{id}/expenses/preview` | 환산·분담액 미리 계산 (저장 X) |
| GET/PUT/DELETE | `/api/expenses/{id}` | 경비 상세 / 수정 / 삭제 |
| PUT/DELETE | `/api/expenses/{id}/receipt` | 영수증 저장 / 삭제 (MongoDB) |
| GET | `/api/trips/{id}/itinerary` | 일정 |
| POST/PUT/DELETE | `/api/trips/{id}/itinerary/{day}/items[/{item_id}]` | 일정 항목 추가 / 수정 / 삭제 |
| PATCH | `/api/trips/{id}/itinerary/{day}/items/{item_id}/toggle` | 완료 표시 |
| GET/POST/DELETE | `/api/trips/{id}/destinations`, `/notes` | 장소 / 여행 노트 |
| GET | `/api/trips/{id}/settlements` | 잔액 · 최소 송금안 · 정산 기록 |
| POST | `/api/trips/{id}/settlements/record` | 송금안을 정산 요청으로 기록 |
| PATCH | `/api/settlements/{id}/complete` | 송금 완료 처리 |
| POST | `/api/trips/{id}/transfers` | 경비 입력 창의 송금 탭: 바로 완료된 정산으로 기록 |
| GET | `/api/trips/{id}/analytics` | 지출 분석 (SQL + Aggregation) |

전체 목록과 직접 호출은 `/docs` (Swagger UI) 에서 확인할 수 있습니다.

## 7. 정산 알고리즘

1. 각 경비를 나눈다: 고정 금액을 먼저 빼고, 남은 금액을 배수(1x, 2x …)대로 나눈다. 최소 단위(0.01, 원·엔은 1)로 내림한 뒤 남은 끝전을 소수부가 큰 사람부터 배분하되 **결제한 사람은 맨 마지막** (Splitser 방식) → **분담 합계 = 결제 금액**이 항상 정확히 맞는다.
2. 개인별 잔액 = 결제액 − 부담액 (+ 보낸 금액 − 받은 금액).
3. 가장 많이 받을 사람과 가장 많이 보낼 사람을 반복해서 매칭 → 송금 횟수 **최대 (인원 − 1)회**.
4. 비교용으로 "경비마다 결제자에게 직접 송금"하는 방식의 횟수도 함께 계산해 보여준다. (예시 7인 로마 여행: 21회 → 6회, 4인 상하이 여행: 6회 → 3회)

## 8. 배포
- **Railway 에 배포됨**: https://tripsync-app-production.up.railway.app (FastAPI 앱 + PostgreSQL + MongoDB 서비스 3개)
- 설정 파일: `railway.json`, `railpack.json` (시작 명령 `cd backend && uvicorn main:app --host 0.0.0.0 --port $PORT`), 루트 `requirements.txt`
- 환경 변수 `PG_DSN`, `MONGO_URL`, `MONGO_DB`, `SECRET_KEY` 는 Railway 에 등록 (Railway 값이 `.env` 보다 우선 적용)
- 온라인 DB 에는 로컬 DB 를 `pg_dump` / `mongodump` 로 내보내 그대로 복원했다.
- 프론트엔드를 따로 배포하는 경우 `index.html` 에서 `app.js` 보다 먼저 `<script>window.TRIPSYNC_API="https://백엔드주소"</script>` 를 넣는다. (CORS 허용되어 있음)

## 9. 출처
- 카테고리 아이콘: [Lucide](https://lucide.dev) (ISC License, `frontend/icons.js` 머리말에 라이선스 포함)
- 글꼴: Pretendard (SIL Open Font License)
- 경비 입력 방식 참고: Splitser(WieBetaaltWat)의 지출 입력 화면
- 환율: [Rates By Exchange Rate API](https://www.exchangerate-api.com)

## 10. 확장 계획
환율 알림, 영수증 OCR, 실제 송금 연동, 여행 초대 링크.
