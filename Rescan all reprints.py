"""
'같은 card_id+rarity인데 yuyu-tei엔 여러 세트(set_code)로 등록되어 있고,
card_master엔 아직 그만큼의 일러스트(expansion_code) 종류가 없는' 카드를
전부 찾아서 한 번의 전체 스캔으로 같이 처리한다.

force_recheck는 목록이 몇 개든 official_id=1부터 한 번만 훑으면서 전부 찾으므로,
카드 하나씩 따로 돌리는 것보다 훨씬 효율적.
"""

import os
import turso_http as libsql
from scrape_official import force_recheck

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

candidates = conn.execute("""
    SELECT c.card_id, c.rarity,
           COUNT(DISTINCT c.set_code) as yuyu_tei_variants,
           COUNT(DISTINCT cm.expansion_code) as card_master_variants
    FROM cards c
    LEFT JOIN card_master cm ON cm.card_id = c.card_id AND cm.rarity = c.rarity
    GROUP BY c.card_id, c.rarity
    HAVING COUNT(DISTINCT c.set_code) > COUNT(DISTINCT cm.expansion_code)
    ORDER BY c.card_id, c.rarity
""").fetchall()

pairs = [(row[0], row[1]) for row in candidates]

print(f"재록 의심 카드 {len(pairs)}건 발견:")
for card_id, rarity, yuyu_count, cm_count in candidates:
    print(f"  {card_id} ({rarity}) - yuyu-tei엔 {yuyu_count}종, card_master엔 {cm_count}종")

if not pairs:
    print("추가로 확인할 카드가 없습니다.")
else:
    input("\n위 목록을 전체 재탐색합니다 (official_id=1부터, ~40분). Enter를 누르면 시작...")
    force_recheck(conn, pairs)