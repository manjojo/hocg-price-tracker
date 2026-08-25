"""
'yuyu-tei엔 여러 세트(set_code)로 등록되어 있는데, card_master엔 그만큼의
일러스트(expansion_text 종류)가 없는' 카드를 찾아서 한 번에 재탐색.

신규 부스터팩 발매로 기존 카드가 재록(다른 일러스트)될 때, 자동 스캔이
'이미 있는 카드'로 착각하고 건너뛰는 문제를 해결하기 위한 용도.
"""

import os
import sys
import turso_http as libsql
from scrape_official import force_recheck

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

candidates = conn.execute("""
    SELECT c.card_id, c.rarity,
           COUNT(DISTINCT c.set_code) as yuyu_tei_variants,
           COUNT(DISTINCT cm.expansion_text) as card_master_variants
    FROM cards c
    LEFT JOIN card_master cm ON cm.card_id = c.card_id AND cm.rarity = c.rarity
    GROUP BY c.card_id, c.rarity
    HAVING COUNT(DISTINCT c.set_code) > COUNT(DISTINCT cm.expansion_text)
    ORDER BY c.card_id, c.rarity
""").fetchall()

pairs = [(row[0], row[1]) for row in candidates]

print(f"일러스트 누락 의심 카드 {len(pairs)}건 발견:")
for card_id, rarity, yuyu_count, cm_count in candidates:
    print(f"  {card_id} ({rarity}) - yuyu-tei엔 {yuyu_count}종, card_master엔 {cm_count}종")

if not pairs:
    print("추가로 확인할 카드가 없습니다.")
else:
    # 터미널(사람)이 붙어있을 때만 확인받고, 크론 등 비대화형 실행에서는 바로 진행
    if sys.stdin.isatty():
        input("\n위 목록을 전체 재탐색합니다 (official_id=1부터, 시간이 걸릴 수 있어요). Enter를 누르면 시작...")
    else:
        print("\n(비대화형 실행 감지 - 확인 없이 바로 진행합니다)")
    force_recheck(conn, pairs)