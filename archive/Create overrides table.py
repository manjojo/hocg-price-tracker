"""
자동 매칭(세트 이름 포함 여부)으로 구분이 안 되는 예외 카드를 위한
수동 매칭 테이블. cards.id(yuyu-tei 상품 하나) -> card_master.official_id를
직접 지정.
"""

import os
import libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

conn.execute("""
    CREATE TABLE IF NOT EXISTS card_image_overrides (
      card_row_id INTEGER PRIMARY KEY REFERENCES cards(id),
      official_id INTEGER NOT NULL REFERENCES card_master(official_id)
    )
""")

conn.commit()
print("card_image_overrides 테이블 생성 완료")