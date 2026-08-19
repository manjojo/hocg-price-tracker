"""
엔화(JPY) -> 원화(KRW) 환율을 가져와서 DB에 저장.
open.er-api.com: 무료, API 키 불필요, 하루 1회 자동 갱신.
"""

import os
import datetime
import requests
import turso_http as libsql


def fetch_jpy_krw_rate() -> float:
    res = requests.get("https://open.er-api.com/v6/latest/JPY", timeout=15)
    res.raise_for_status()
    data = res.json()
    if data.get("result") != "success":
        raise RuntimeError(f"환율 API 응답 실패: {data}")
    return data["rates"]["KRW"]


def save_exchange_rate(conn, rate: float):
    fetched_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO exchange_rate (currency_pair, rate, fetched_at) VALUES (?, ?, ?)",
        ("JPY_KRW", rate, fetched_at),
    )
    conn.commit()
    print(f"환율 저장 완료: 1엔 = {rate}원 ({fetched_at})")


if __name__ == "__main__":
    conn = libsql.connect(
        database=os.environ["TURSO_URL"],
        auth_token=os.environ["TURSO_TOKEN"],
    )
    rate = fetch_jpy_krw_rate()
    save_exchange_rate(conn, rate)
