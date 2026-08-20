import os
import turso_http as libsql
from scrape_official import force_recheck

conn = turso_http_conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

# 아직 card_master에 없는 (card_id, rarity) 전부를 한 번에 처리
rows = conn.execute("""
    SELECT DISTINCT c.card_id, c.rarity FROM cards c
    WHERE NOT EXISTS (
        SELECT 1 FROM card_master cm
        WHERE cm.card_id = c.card_id AND cm.rarity = c.rarity
    )
""").fetchall()

pairs = [(r[0], r[1]) for r in rows]
print(f"아직 못 찾은 카드 {len(pairs)}개: {pairs}")

if pairs:
    force_recheck(conn, pairs)
else:
    print("전부 이미 찾은 상태입니다.")