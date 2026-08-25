"""
(card_id, rarity)당 is_primary=1이 2개 이상인 경우를 찾아서,
official_id가 가장 작은(=가장 먼저 발견된) 것 하나만 남기고 나머지는 0으로 정리.
"""

import os
import turso_http as libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

dupes = conn.execute("""
    SELECT card_id, rarity, COUNT(*) as cnt
    FROM card_master
    WHERE is_primary = 1
    GROUP BY card_id, rarity
    HAVING COUNT(*) > 1
""").fetchall()

print(f"is_primary 중복 그룹 {len(dupes)}개 발견")

fixed = 0
for card_id, rarity, cnt in dupes:
    rows = conn.execute(
        "SELECT official_id FROM card_master WHERE card_id = ? AND rarity = ? AND is_primary = 1 ORDER BY official_id ASC",
        (card_id, rarity),
    ).fetchall()
    keep_id = rows[0][0]
    for (official_id,) in rows[1:]:
        conn.execute(
            "UPDATE card_master SET is_primary = 0 WHERE official_id = ?",
            (official_id,),
        )
        fixed += 1
    print(f"  {card_id} ({rarity}): official_id={keep_id}만 유지, 나머지 {len(rows)-1}개 해제")

conn.commit()
print(f"정리 완료: {fixed}건 수정")
