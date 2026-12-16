"""실시간 환율 — ExchangeRate-API 무료 엔드포인트 (키 필요 없음, 하루 1회 갱신).

- 마지막 갱신이 6시간보다 오래됐으면 새로 받아서 exchange_rates 테이블을 업데이트한다.
- 인터넷이 안 되거나 실패하면 저장된 환율을 그대로 쓰고, 10분 동안은 다시 시도하지 않는다.
- 화면에는 "Rates By Exchange Rate API" 출처 링크를 표시한다 (제공처 이용 조건).
"""
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal

API_URL = "https://open.er-api.com/v6/latest/KRW"
SOURCE = "ExchangeRate-API"
STALE_AFTER = timedelta(hours=6)
RETRY_AFTER_FAIL = 600  # 초

_last_fail = 0.0


def refresh_if_stale(conn, force: bool = False) -> bool:
    """필요하면 실시간 환율로 갱신. 갱신했으면 True."""
    global _last_fail
    row = conn.execute("SELECT MAX(updated_at) AS t FROM exchange_rates WHERE source=%s", (SOURCE,)).fetchone()
    fresh = row and row["t"] and datetime.now(timezone.utc) - row["t"] < STALE_AFTER
    if (fresh and not force) or time.time() - _last_fail < RETRY_AFTER_FAIL:
        return False
    try:
        with urllib.request.urlopen(API_URL, timeout=3) as res:
            data = json.load(res)
        if data.get("result") != "success":
            raise ValueError(data.get("error-type", "unknown"))
        rates = data["rates"]                       # 1 KRW = rates[cur] 단위
        codes = [r["currency"] for r in conn.execute("SELECT currency FROM exchange_rates").fetchall()]
        for cur in codes:
            if cur in rates and rates[cur] > 0:
                conn.execute(
                    "UPDATE exchange_rates SET rate_to_krw=%s, source=%s, updated_at=now() WHERE currency=%s",
                    ((Decimal(1) / Decimal(str(rates[cur]))).quantize(Decimal("0.000001")), SOURCE, cur))
        conn.commit()
        return True
    except Exception:
        _last_fail = time.time()
        return False
