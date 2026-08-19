"""
card_master가 비어있는 상태에서, cards(yuyu-tei)에 있는 모든 (card_id, rarity)를
official_id=1부터 끝까지 훑으며 전부 찾는다.

일반 scan_new_cards()와 달리 force_recheck()는 한 번 찾아도 needed에서
제거하지 않으므로, 같은 card_id+rarity의 여러 일러스트 버전이 있어도
전부 놓치지 않고 저장된다. (전체 재구축이라 처음부터 이 방식으로 진행)
"""

import os
import libsql
from scrape_official import force_recheck

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

rows = conn.execute("SELECT DISTINCT card_id, rarity FROM cards").fetchall()
pairs = [(r[0], r[1]) for r in rows]

print(f"전체 대상: {len(pairs)}개 (card_id, rarity) 조합")
print("official_id=1부터 전체 스캔합니다 (약 40분 이상 소요될 수 있어요)...")

force_recheck(conn, pairs)