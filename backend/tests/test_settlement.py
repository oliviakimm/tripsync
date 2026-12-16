"""정산 로직 단위 테스트.   실행: (backend 폴더에서)  python -m pytest -q"""
import random
import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from settlement import minimize_transfers, naive_transfers, split_expense  # noqa: E402


def test_proposal_example_50_50():
    """제안서 예시: 숙소 2,400(A) · 식비 800(B) · 교통 400(A), 50:50 → B → A 1,000 HKD"""
    A, B = 1, 2
    paid = {A: D(0), B: D(0)}
    owed = {A: D(0), B: D(0)}
    for amount, payer in [(2400, A), (800, B), (400, A)]:
        paid[payer] += amount
        for u, s in split_expense(amount, "equal", [A, B]).items():
            owed[u] += s
    assert (paid[A], owed[A]) == (2800, 1800)
    assert (paid[B], owed[B]) == (800, 1800)
    t = minimize_transfers({u: paid[u] - owed[u] for u in paid})
    assert t == [{"from": B, "to": A, "amount": D("1000.00")}]


def test_equal_split_remainder_is_exact():
    s = split_expense(100, "equal", [1, 2, 3])
    assert sum(s.values()) == D("100.00")
    assert sorted(s.values()) == [D("33.33"), D("33.33"), D("33.34")]


def test_whole_unit_currency():
    s = split_expense(100, "equal", [1, 2, 3], unit=D(1))
    assert sum(s.values()) == 100 and set(s.values()) == {D(33), D(34)}


def test_ratio_split():
    s = split_expense(1480, "ratio", [], {1: 1, 2: 1, 3: 2, 4: 1})
    assert s == {1: D("296.00"), 2: D("296.00"), 3: D("592.00"), 4: D("296.00")}


def test_amount_split_must_match_total():
    try:
        split_expense(100, "amount", [], {1: 50, 2: 30})
        assert False, "합계가 다르면 오류"
    except ValueError:
        pass


def test_random_trips_settle_to_zero():
    """무작위 여행 500개: 분담 합계 = 결제액, 송금 후 모든 잔액 0, 송금 횟수 ≤ 인원-1, 단순 방식보다 적거나 같음"""
    rnd = random.Random(7)
    for _ in range(500):
        people = list(range(rnd.randint(2, 7)))
        bal = {p: D(0) for p in people}
        rows = []
        for _ in range(rnd.randint(1, 15)):
            amount = D(rnd.randint(100, 500000)) / 100
            payer = rnd.choice(people)
            kind = rnd.choice(["equal", "ratio"])
            parts = rnd.sample(people, rnd.randint(1, len(people)))
            shares = (split_expense(amount, "equal", parts) if kind == "equal"
                      else split_expense(amount, "ratio", [], {p: rnd.randint(1, 5) for p in parts}))
            assert sum(shares.values()) == amount.quantize(D("0.01"))
            bal[payer] += amount
            for u, s in shares.items():
                bal[u] -= s
                rows.append({"payer": payer, "user": u, "share": s})
        assert sum(bal.values()) == 0
        transfers = minimize_transfers(bal)
        assert len(transfers) <= len(people) - 1
        assert len(transfers) <= len(naive_transfers(rows))
        for t in transfers:
            bal[t["from"]] += t["amount"]
            bal[t["to"]] -= t["amount"]
        assert all(v == 0 for v in bal.values())


def test_splitser_style_shares_and_fixed():
    """Splitser 방식: 고정 금액 + 배수. 100 중 30은 1번 고정, 남은 70을 1x·1x·2x"""
    from settlement import split_shares
    s = split_shares(100, {2: 1, 3: 1, 4: 2}, {1: 30})
    assert s == {1: D("30.00"), 2: D("17.50"), 3: D("17.50"), 4: D("35.00")}
    assert sum(s.values()) == 100


def test_leftover_cent_never_goes_to_payer():
    """10을 3명이 나누면 3.34 하나 + 3.33 둘. 결제자(1번)는 3.34를 받지 않는다."""
    from settlement import split_shares
    for payer in (1, 2, 3):
        s = split_shares(10, {1: 1, 2: 1, 3: 1}, avoid=payer)
        assert s[payer] == D("3.33") and sum(s.values()) == 10


def test_fixed_more_than_total_is_error():
    from settlement import split_shares
    try:
        split_shares(50, {}, {1: 60})
        assert False
    except ValueError:
        pass
