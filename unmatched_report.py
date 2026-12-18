"""
아직 못 정한 카드(match_method='ambiguous')를 눈으로 비교할 수 있는 HTML 리포트로 만든다.

실행:  python unmatched_report.py      → unmatched.html 생성 (브라우저로 열기)
각 카드마다 [유유테이 썸네일] 옆에 [공식 판본 후보들]의 이미지가 나란히 나온다.
맞는 후보 밑에 있는 한 줄을 복사해서 'Add card override.py' 의 MAPPING 에 붙여 넣으면 된다.
이미 수동 지정(card_image_overrides)된 카드는 제외한다.
"""

import html
import os
from collections import defaultdict

from scrape_official import BASE, _normalize_card_id

OUT = "unmatched.html"


def build(conn):
    rows = conn.execute("""
        SELECT c.id, c.product_id, c.set_code, c.card_id, c.rarity, c.name, c.image_url
        FROM cards c
        LEFT JOIN card_image_overrides ov ON ov.card_row_id = c.id
        WHERE c.match_method = 'ambiguous' AND c.matched_official_id IS NULL AND ov.card_row_id IS NULL
        ORDER BY c.card_id, c.rarity, c.set_code, c.product_id
    """).fetchall()
    masters = defaultdict(list)
    for oid, cid, rar, exp, img in conn.execute(
            "SELECT official_id, card_id, rarity, expansion_text, image_url FROM card_master").fetchall():
        masters[(_normalize_card_id(cid), rar)].append((oid, exp, img))
    used = defaultdict(list)      # official_id → 이미 이 판본에 연결된 유유테이 상품 수 (참고용)
    for (oid,) in conn.execute("SELECT matched_official_id FROM cards WHERE matched_official_id IS NOT NULL").fetchall():
        used[oid].append(1)

    def abs_url(u):
        return u if (u or "").startswith("http") else BASE + (u or "")

    parts = [f"<meta charset='utf-8'><title>미정 카드 {len(rows)}장</title>",
             "<style>body{font-family:sans-serif;margin:16px}.card{border:1px solid #bbb;padding:10px;margin:14px 0}"
             ".row{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start}.c{width:170px;font-size:12px}"
             ".c img{width:160px;border:1px solid #ccc}code{display:block;background:#f3f3f3;padding:3px;margin-top:3px;"
             "font-size:11px;word-break:break-all}.y{background:#fff8dc;padding:4px}</style>",
             f"<h2>미정 카드 {len(rows)}장</h2><p>노란 칸 = 유유테이 상품. 오른쪽에서 같은 그림인 공식 판본 아래 한 줄을 복사해 "
             "<b>Add card override.py</b> 의 MAPPING 에 붙여 넣으세요.</p>"]
    for cid, pid, sc, card_id, rar, name, img in rows:
        parts.append(f"<div class='card'><b>{html.escape(card_id)} / {html.escape(rar)}</b> — {html.escape(name or '')} "
                     f"<small>(세트 {html.escape(sc)}, product_id {pid})</small><div class='row'>")
        parts.append(f"<div class='c y'>유유테이<br>{'<img src=%r>' % img if img else '(이미지 없음)'}</div>")
        for oid, exp, oimg in masters.get((_normalize_card_id(card_id), rar), []):
            note = f"<br><small>다른 상품 {len(used[oid])}장에 이미 연결됨</small>" if used.get(oid) else ""
            parts.append(
                f"<div class='c'>official_id {oid}<br><small>{html.escape((exp or '')[:40])}</small>{note}"
                f"<br><img src='{html.escape(abs_url(oimg))}'>"
                f"<code>({pid}, \"{sc}\", {oid}),  # {card_id} {rar}</code></div>")
        parts.append("</div></div>")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return len(rows)


if __name__ == "__main__":
    import turso_http as libsql

    conn = libsql.connect(database=os.environ["TURSO_URL"], auth_token=os.environ["TURSO_TOKEN"])
    n = build(conn)
    print(f"{n}장 → {OUT} 생성. 브라우저로 열어 보세요.")
