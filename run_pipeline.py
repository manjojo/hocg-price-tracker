"""
전체 파이프라인 실행 스크립트

1단계: yuyu-tei 스크래핑 -> sets/cards/price_history 저장
2단계: 신규 카드 감지 -> 공식 사이트에서 마스터정보 수집 -> card_master 저장

GitHub Actions 등 자동화 환경에서 이 파일 하나만 실행하면 됩니다.
"""

import os
import sys
import turso_http as libsql

from scrape import scrape_all
from save_to_db import save_scrape_result
from scrape_official import scan_new_cards
from update_exchange_rate import fetch_jpy_krw_rate, save_exchange_rate


def get_connection():
    return libsql.connect(
        database=os.environ["TURSO_URL"],
        auth_token=os.environ["TURSO_TOKEN"],
    )


if __name__ == "__main__":
    conn = get_connection()

    print("=== 1단계: yuyu-tei 스크래핑 ===")
    data = scrape_all()
    print(f"스크래핑 완료: 세트 {len(data['sets'])}개, 카드 {len(data['cards'])}건")
    save_scrape_result(conn, data)

    print("=== 2단계: 공식 사이트 신규 카드 마스터정보 수집 ===")
    try:
        scan_new_cards(conn)
    except SystemExit:
        print("경고: 일부 신규 카드를 못 찾았습니다 (위 로그 참고). 다음 단계는 계속 진행합니다.")

    print("=== 3단계: 환율 갱신 ===")
    try:
        rate = fetch_jpy_krw_rate()
        save_exchange_rate(conn, rate)
    except Exception as e:
        print(f"환율 갱신 실패 (건너뜀): {e}")

    print("=== 파이프라인 전체 완료 ===")