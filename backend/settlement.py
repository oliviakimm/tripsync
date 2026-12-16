"""경비 분할 · 정산 로직 (DB와 독립적인 순수 함수 → 단위 테스트 가능)."""
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN

CENT = Decimal("0.01")


def q(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


# 보조 단위가 없는 통화 (원, 엔) 는 1 단위로 계산
WHOLE_UNIT_CURRENCIES = {"KRW", "JPY", "HUF"}


def unit_for(currency: str) -> Decimal:
    return Decimal(1) if currency in WHOLE_UNIT_CURRENCIES else CENT


def round_to(x, unit: Decimal = CENT) -> Decimal:
    return Decimal(str(x)).quantize(unit, rounding=ROUND_HALF_UP)


def _distribute(total: Decimal, raw: dict, unit: Decimal = CENT, avoid=None) -> dict:
    """raw 몫을 최소 단위(0.01 또는 1)로 내림한 뒤, 남은 끝전을 소수부가 큰 사람부터 1단위씩 배분.
    → 분담액의 합이 결제 금액과 항상 정확히 일치한다.
    avoid(결제자)에게는 끝전을 가장 나중에 준다 (Splitser 방식)."""
    floored = {u: v.quantize(unit, rounding=ROUND_DOWN) for u, v in raw.items()}
    remainder = int(((total - sum(floored.values())) / unit).to_integral_value())
    order = sorted(raw, key=lambda u: (u != avoid, raw[u] - floored[u]), reverse=True)
    for u in order[:remainder]:
        floored[u] += unit
    return floored


def split_expense(total, split_type: str, members: list, values: dict | None = None,
                  unit: Decimal = CENT) -> dict:
    """기준 통화 금액 total 을 split_type 에 따라 나눈다.

    equal  : members 균등 분할
    amount : values = {user_id: 기준통화 금액}  (합계 == total 이어야 함)
    ratio  : values = {user_id: 비율(가중치)}   (예: 2:1:1 또는 50:30:20)
    반환: {user_id: Decimal 분담액}
    """
    total = round_to(total, unit)
    values = {int(k): Decimal(str(v)) for k, v in (values or {}).items()}

    if split_type == "equal":
        if not members:
            raise ValueError("분담할 인원이 없습니다.")
        raw = {int(u): total / len(members) for u in members}
        return _distribute(total, raw, unit)

    if split_type == "amount":
        shares = {u: round_to(v, unit) for u, v in values.items() if v > 0}
        if sum(shares.values()) != total:
            raise ValueError(f"금액 분할 합계({sum(shares.values())})가 결제 금액({total})과 다릅니다.")
        return shares

    if split_type == "ratio":
        weights = {u: v for u, v in values.items() if v > 0}
        wsum = sum(weights.values())
        if wsum <= 0:
            raise ValueError("비율의 합이 0 입니다.")
        raw = {u: total * w / wsum for u, w in weights.items()}
        return _distribute(total, raw, unit)

    raise ValueError(f"알 수 없는 분할 방식: {split_type}")


def split_shares(total, weights: dict, fixed: dict | None = None,
                 unit: Decimal = CENT, avoid=None) -> dict:
    """Splitser 방식 입력: 일부는 '고정 금액', 나머지는 배수(1x, 2x …)로 나눈다.

    fixed   = {user_id: 고정 금액}         예) 기념품을 혼자 산 사람
    weights = {user_id: 배수(가중치)}      예) 1x, 1x, 2x
    남은 금액(total − 고정 합계)을 배수 비율로 나누고, 끝전은 결제자(avoid)가 아닌 사람에게 먼저 준다.
    """
    total = round_to(total, unit)
    fixed = {int(k): round_to(v, unit) for k, v in (fixed or {}).items() if Decimal(str(v)) > 0}
    weights = {int(k): Decimal(str(v)) for k, v in weights.items() if Decimal(str(v)) > 0}
    fsum = sum(fixed.values(), Decimal(0))
    if fsum > total:
        raise ValueError(f"고정 금액 합계({fsum})가 결제 금액({total})보다 큽니다.")
    rest = total - fsum
    shares = dict(fixed)
    if rest > 0:
        if not weights:
            raise ValueError(f"고정 금액 합계({fsum})가 결제 금액({total})과 다릅니다. 남은 {rest}을(를) 나눌 사람을 선택하세요.")
        wsum = sum(weights.values())
        part = _distribute(rest, {u: rest * w / wsum for u, w in weights.items()}, unit, avoid)
        for u, v in part.items():
            shares[u] = shares.get(u, Decimal(0)) + v
    if not shares:
        raise ValueError("분담할 사람을 한 명 이상 선택하세요.")
    return shares


def convert_shares(shares: dict, total_base, unit: Decimal = CENT, avoid=None) -> dict:
    """결제 통화 기준 분담액을 기준 통화로 바꿀 때, 합계가 환산 총액과 정확히 같도록 비율로 재분배."""
    total_base = round_to(total_base, unit)
    s = sum(shares.values())
    if s == 0:
        return {u: Decimal(0) for u in shares}
    return _distribute(total_base, {u: total_base * v / s for u, v in shares.items()}, unit, avoid)


def minimize_transfers(balances: dict) -> list:
    """balances = {user_id: 잔액(결제액-부담액)}.  + 는 받을 사람, - 는 보낼 사람.
    가장 많이 받을 사람과 가장 많이 보낼 사람을 반복해서 매칭(Greedy)
    → 송금 횟수는 최대 (인원-1) 회."""
    creditors = [[u, q(b)] for u, b in balances.items() if q(b) > 0]
    debtors = [[u, -q(b)] for u, b in balances.items() if q(b) < 0]
    transfers = []
    while creditors and debtors:
        creditors.sort(key=lambda x: x[1], reverse=True)
        debtors.sort(key=lambda x: x[1], reverse=True)
        c, d = creditors[0], debtors[0]
        amt = min(c[1], d[1])
        transfers.append({"from": d[0], "to": c[0], "amount": amt})
        c[1] -= amt
        d[1] -= amt
        if c[1] == 0:
            creditors.pop(0)
        if d[1] == 0:
            debtors.pop(0)
    return transfers


def naive_transfers(splits: list) -> list:
    """비교용: 최적화 없이 '각 경비마다 부담자가 결제자에게 직접 송금'하되,
    같은 두 사람 사이의 송금은 서로 상계한 결과.
    splits = [{"payer": id, "user": id, "share": Decimal}, ...]"""
    pair = {}
    for s in splits:
        if s["user"] == s["payer"]:
            continue
        a, b = s["user"], s["payer"]          # a → b
        key = tuple(sorted((a, b)))
        sign = 1 if (a, b) == key else -1
        pair[key] = pair.get(key, Decimal(0)) + sign * Decimal(str(s["share"]))
    out = []
    for (x, y), v in pair.items():
        v = q(v)
        if v > 0:
            out.append({"from": x, "to": y, "amount": v})
        elif v < 0:
            out.append({"from": y, "to": x, "amount": -v})
    return out
