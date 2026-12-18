"""
카드 일러스트 수동 매칭 등록 스크립트 (범용)

사용법: 아래 MAPPING 리스트에 (product_id, set_code, official_id)를 추가하고 실행.
- product_id, set_code: yuyu-tei URL에서 확인 (예: .../card/promo-hbp10/10009 -> set_code=promo-hbp10, product_id=10009)
- official_id: 공식 사이트에서 이 상품과 일러스트가 일치하는 카드의 id (?id=182 의 182)

실행할 때마다 MAPPING을 필요한 것만 남기고 지우거나, 계속 누적해서 추가해도 됨
(INSERT OR REPLACE라 중복 실행해도 안전).
"""

import os
import turso_http as libsql

conn = libsql.connect(
    database=os.environ["TURSO_URL"],
    auth_token=os.environ["TURSO_TOKEN"],
)


def get_card_row_id(product_id: int, set_code: str):
    row = conn.execute(
        "SELECT id FROM cards WHERE product_id = ? AND set_code = ?",
        (product_id, set_code),
    ).fetchone()
    return row[0] if row else None


# ===== 여기에 새로 확인한 매칭을 추가 =====
# (product_id, set_code, official_id)
MAPPING = [
    (10009, "promo-hbp10", 198),  # hBP01-076 P Vジャンプ2024年11月
    (10016, "promo-hbp10", 182),  # hBP01-076 P ベーシックPRパック vol.1
    (10276, "promo-hbp10", 2686), # hBP01-104 P
    (10277, "promo-hbp10", 2687), # hBP01-104 P
    (10278, "promo-hbp10", 2688), # hBP01-104 P
    (10279, "promo-hbp10", 2689), # hBP01-104 P
    (10280, "promo-hbp10", 2690), # hBP01-104 P
    (10281, "promo-hbp10", 2691), # hBP01-104 P
    (10062, "promo-hbp10", 504), # hBP02-054 P
    (10167, "promo-hbp10", 1737), # hBP02-054 P
    (10081, "promo-hbp10", 853), # hBP03-057 P
    (10091, "promo-hbp10", 1110), # hBP04-008 P
    (10067, "promo-hsd10", 2202), # hSD14-010 P
    (10071, "promo-hsd10", 2470), # hSD14-010 P
]
# ==========================================

for product_id, set_code, official_id in MAPPING:
    card_row_id = get_card_row_id(product_id, set_code)
    if card_row_id is None:
        print(f"경고: product_id={product_id} ({set_code})를 cards 테이블에서 못 찾음")
        continue
    conn.execute(
        "INSERT OR REPLACE INTO card_image_overrides (card_row_id, official_id) VALUES (?, ?)",
        (card_row_id, official_id),
    )
    print(f"저장됨: cards.id={card_row_id} (product_id={product_id}) -> official_id={official_id}")

conn.commit()
print("완료")