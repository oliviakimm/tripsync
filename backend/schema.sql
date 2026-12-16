-- =====================================================================
-- TripSync · PostgreSQL schema
-- 정확한 계산과 무결성이 중요한 데이터: 사용자 · 여행 · 경비 · 분담 · 정산
-- =====================================================================

DROP TABLE IF EXISTS settlements      CASCADE;
DROP TABLE IF EXISTS expense_splits   CASCADE;
DROP TABLE IF EXISTS expenses         CASCADE;
DROP TABLE IF EXISTS exchange_rates   CASCADE;
DROP TABLE IF EXISTS categories       CASCADE;
DROP TABLE IF EXISTS trip_members     CASCADE;
DROP TABLE IF EXISTS trips            CASCADE;
DROP TABLE IF EXISTS users            CASCADE;

-- 사용자 (로그인 계정 또는 비회원 동행자)
CREATE TABLE users (
    user_id       SERIAL PRIMARY KEY,
    username      VARCHAR(20)  UNIQUE CHECK (username ~ '^[a-z0-9_]{3,20}$'),  -- 로그인 아이디 (NULL = 미가입 동행자)
    name          VARCHAR(50)  NOT NULL,
    email         VARCHAR(120) UNIQUE,                                         -- 선택 (동행자 초대·연결용)
    password_hash VARCHAR(255),                 -- NULL 이면 로그인 불가(동행자로만 등록됨)
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 여행
CREATE TABLE trips (
    trip_id       SERIAL PRIMARY KEY,
    title         VARCHAR(100) NOT NULL,
    destination   VARCHAR(100) NOT NULL,
    start_date    DATE         NOT NULL,
    end_date      DATE         NOT NULL,
    base_currency CHAR(3)      NOT NULL DEFAULT 'KRW',
    budget        NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (budget >= 0),
    created_by    INT          NOT NULL REFERENCES users(user_id),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK (end_date >= start_date)
);

-- 여행 ↔ 사용자 (N:M)
CREATE TABLE trip_members (
    trip_id   INT NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
    user_id   INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    role      VARCHAR(10) NOT NULL DEFAULT 'member' CHECK (role IN ('owner','member')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (trip_id, user_id)
);

-- 지출 카테고리
CREATE TABLE categories (
    category_id SERIAL PRIMARY KEY,
    name        VARCHAR(20) NOT NULL UNIQUE,
    icon        VARCHAR(30) NOT NULL,                -- 아이콘 이름 (Lucide)
    color       VARCHAR(10) NOT NULL
);

-- 환율 (1 단위 통화 = rate_to_krw 원). 실시간 환율로 자동 갱신, 실패하면 저장된 값 사용
CREATE TABLE exchange_rates (
    currency    CHAR(3) PRIMARY KEY,
    rate_to_krw NUMERIC(14,6) NOT NULL CHECK (rate_to_krw > 0),
    source      VARCHAR(40) NOT NULL DEFAULT '저장된 환율',   -- 'ExchangeRate-API' = 실시간으로 받아온 값
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 경비
CREATE TABLE expenses (
    expense_id    SERIAL PRIMARY KEY,
    trip_id       INT NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
    category_id   INT NOT NULL REFERENCES categories(category_id),
    title         VARCHAR(100) NOT NULL,
    amount        NUMERIC(14,2) NOT NULL CHECK (amount > 0),   -- 결제한 원래 통화 금액
    currency      CHAR(3) NOT NULL REFERENCES exchange_rates(currency),
    exchange_rate NUMERIC(14,6) NOT NULL,                      -- 결제 통화 → 여행 기준 통화
    amount_base   NUMERIC(14,2) NOT NULL,                      -- 기준 통화 환산 금액
    paid_by       INT NOT NULL REFERENCES users(user_id),
    split_type    VARCHAR(10) NOT NULL CHECK (split_type IN ('equal','amount','ratio','shares')),
    spent_at      DATE NOT NULL,
    memo          TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_expenses_trip ON expenses(trip_id);

-- 경비 분담 (누가 얼마를 부담하는가, 기준 통화)
CREATE TABLE expense_splits (
    expense_id   INT NOT NULL REFERENCES expenses(expense_id) ON DELETE CASCADE,
    user_id      INT NOT NULL REFERENCES users(user_id),
    share_amount NUMERIC(14,2) NOT NULL CHECK (share_amount >= 0),
    ratio        NUMERIC(7,4),                                 -- 배수(1x, 2x …) / 비율 입력값
    fixed_amount NUMERIC(14,2),                                -- 고정 금액 입력값 (결제 통화)
    PRIMARY KEY (expense_id, user_id)
);

-- 정산 내역 (실제 송금은 하지 않고 기록만)
CREATE TABLE settlements (
    settlement_id SERIAL PRIMARY KEY,
    trip_id       INT NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
    from_user     INT NOT NULL REFERENCES users(user_id),
    to_user       INT NOT NULL REFERENCES users(user_id),
    amount        NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    status        VARCHAR(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','completed')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at  TIMESTAMPTZ,
    CHECK (from_user <> to_user)
);

-- 개인별 결제액 / 부담액 VIEW (정산 계산의 기초)
CREATE OR REPLACE VIEW member_balances AS
SELECT tm.trip_id,
       u.user_id,
       u.name,
       COALESCE((SELECT SUM(e.amount_base) FROM expenses e
                  WHERE e.trip_id = tm.trip_id AND e.paid_by = u.user_id), 0)       AS paid,
       COALESCE((SELECT SUM(s.share_amount) FROM expense_splits s
                  JOIN expenses e ON e.expense_id = s.expense_id
                  WHERE e.trip_id = tm.trip_id AND s.user_id = u.user_id), 0)        AS owed,
       COALESCE((SELECT SUM(st.amount) FROM settlements st
                  WHERE st.trip_id = tm.trip_id AND st.from_user = u.user_id
                    AND st.status = 'completed'), 0)                                 AS sent,
       COALESCE((SELECT SUM(st.amount) FROM settlements st
                  WHERE st.trip_id = tm.trip_id AND st.to_user = u.user_id
                    AND st.status = 'completed'), 0)                                 AS received
FROM trip_members tm
JOIN users u ON u.user_id = tm.user_id;
