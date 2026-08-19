import os
import libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)

conn.execute("""
    CREATE TABLE IF NOT EXISTS exchange_rate (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      currency_pair TEXT NOT NULL,
      rate REAL NOT NULL,
      fetched_at TEXT NOT NULL
    )
""")
conn.execute("""
    CREATE INDEX IF NOT EXISTS idx_exchange_rate_pair_date
    ON exchange_rate(currency_pair, fetched_at)
""")

conn.commit()
print("exchange_rate 테이블 생성 완료")
