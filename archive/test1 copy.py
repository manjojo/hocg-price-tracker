"""
card_master 최종 스키마 (3차):
- UNIQUE 대상을 (card_id, rarity, expansion_text)에서 official_id 하나로 변경.
  프로모 카드처럼 収録商品 텍스트가 우연히 같은 경우(예: 둘 다 'PRカード')
  서로 다른 일러스트인데 덮어써지는 문제를 근본적으로 방지.
"""

import os
import libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

STATEMENTS = [
    "DROP TABLE IF EXISTS card_master",
    """
    CREATE TABLE card_master (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      card_id TEXT NOT NULL,
      official_id INTEGER NOT NULL UNIQUE,
      name_jp TEXT,
      name_kr TEXT,
      card_type TEXT NOT NULL,
      rarity TEXT NOT NULL,
      expansion_text TEXT,
      image_url TEXT,
      color TEXT,
      bloom_stage TEXT,
      hp_or_life INTEGER,
      has_gift INTEGER DEFAULT 0,
      has_collab INTEGER DEFAULT 0,
      has_bloom_effect INTEGER DEFAULT 0,
      support_subtype TEXT,
      is_limited INTEGER DEFAULT 0,
      description_jp TEXT,
      description_kr TEXT,
      is_primary INTEGER DEFAULT 0,
      first_seen_at TEXT
    )
    """,
    "CREATE INDEX idx_card_master_type ON card_master(card_type)",
    "CREATE INDEX idx_card_master_lookup ON card_master(card_id, rarity)",
]

for stmt in STATEMENTS:
    conn.execute(stmt)

conn.commit()
print("card_master 재생성 완료 (official_id 기준 UNIQUE)")