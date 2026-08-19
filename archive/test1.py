"""
기존 sets.set_name이 '[hBP08]バウンサーバウンド' 형태로 저장돼 있던 걸,
대괄호 코드 부분을 떼고 순수 이름만 남기도록 갱신.
(공식 사이트 収録商品 텍스트와의 부분 문자열 매칭에 사용)
"""

import os
import re
import libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

rows = conn.execute("SELECT set_code, set_name FROM sets").fetchall()

updated = 0
for set_code, set_name in rows:
    clean_name = re.sub(r"^\[[^\]]+\]", "", set_name or "").strip()
    if clean_name and clean_name != set_name:
        conn.execute(
            "UPDATE sets SET set_name = ? WHERE set_code = ?",
            (clean_name, set_code),
        )
        updated += 1

conn.commit()
print(f"sets 이름 정리 완료: {updated}건 갱신")