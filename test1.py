"""
price_history에 stock_raw(재고 원문, 예: '2 点', '×', '◯') 컬럼 추가.
기존 데이터는 그대로 유지, 새 컬럼은 과거 row엔 NULL로 남음(정상).
"""

import os
import turso_http as libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

conn.execute("ALTER TABLE price_history ADD COLUMN stock_raw TEXT")
conn.commit()
print("stock_raw 컬럼 추가 완료")