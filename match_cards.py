"""
유유테이 상품(cards) → 공식 판본(card_master) 연결 (카드샵 시스템의 matcher.py 이식)

결과를 cards.matched_official_id / cards.match_method 에 저장한다. 사이트(queries.ts)는 이 값을 우선 사용하고,
비어 있으면(연결 못 한 카드) 기존 방식(수록상품 글자 매칭 → 대표판)으로 폴백한다.

연결 순서 (카드 하나씩이 아니라 같은 번호+레어도 묶음 단위로 처리)
  1) number      : 같은 번호+레어도의 공식 판본이 1개뿐 → 그것
  2) set         : 여러 개면, 이 카드의 세트(cards.set_code)에 수록된 판본으로 좁힘 (card_master_sets)
                   수록 여부 = 공식 세트 코드가 같거나(hbp01 = hBP01), 세트 이름이 수록상품에 포함
  3) elimination : 세트로 못 정한 카드가 묶음에 딱 1장이고 아직 안 쓰인 판본이 딱 1개 → 그 둘
                   (예: 프로모 SR — heb01 SR 은 hEB01 판, 남은 hCS01 판이 프로모)
  4) image       : (선택, --images) 유유테이 썸네일과 공식 이미지의 그림 영역 유사도로 1:1 배정
  못 정하면 비워 둔다 → 사이트가 기존 방식으로 표시. 억지로 추측하지 않는다.

같은 세트 안에서 유유테이 상품이 2개(エラッタ前/後)여도 공식 판본이 1개면 둘 다 그 판본에 연결한다 (화면용이라 중복 허용).
"""

import os
import sys
from collections import defaultdict

from scrape_official import _normalize_card_id


def ensure_columns(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(cards)").fetchall()}
    if "matched_official_id" not in cols:
        conn.execute("ALTER TABLE cards ADD COLUMN matched_official_id INTEGER")
    if "match_method" not in cols:
        conn.execute("ALTER TABLE cards ADD COLUMN match_method TEXT")


def compute_matches(cards, masters, members, set_names, use_images=False, image_fn=None):
    """
    cards:   [{"id", "card_id", "rarity", "set_code", "image_url"}]
    masters: [{"official_id", "card_id", "rarity", "expansion_text", "image_url"}]
    members: {official_id: [(official_set, set_name), ...]}
    set_names: {set_code: set_name}   (유유테이 세트 이름)
    image_fn: (cards_unresolved, candidate_masters) -> {card id: official_id}   (선택)
    반환: {cards.id: (official_id 또는 None, method)}
    """
    by_key = defaultdict(list)
    for m in masters:
        by_key[(_normalize_card_id(m["card_id"]), m["rarity"])].append(m)

    groups = defaultdict(list)
    for c in cards:
        groups[(_normalize_card_id(c["card_id"]), c["rarity"])].append(c)

    def in_set(m, c):
        code = (c["set_code"] or "").lower()
        mem = members.get(m["official_id"], [])
        if any((oset or "").lower() == code for oset, _ in mem):
            return True
        name = set_names.get(c["set_code"]) or ""
        if len(name) >= 2:
            if name in (m["expansion_text"] or ""):
                return True
            if any(name in (n or "") for _, n in mem):
                return True
        return False

    out = {}
    for key, group in groups.items():
        cands = by_key.get(key, [])
        if not cands:
            for c in group:
                out[c["id"]] = (None, "no_master")
            continue
        if len(cands) == 1:
            for c in group:
                out[c["id"]] = (cands[0]["official_id"], "number")
            continue

        claimed = set()
        unresolved = []                         # (카드, 세트로 좁힌 후보)
        for c in group:
            hits = [m for m in cands if in_set(m, c)]
            if len(hits) == 1:
                out[c["id"]] = (hits[0]["official_id"], "set")
                claimed.add(hits[0]["official_id"])
            else:
                unresolved.append((c, hits))

        no_hit = [c for c, hits in unresolved if not hits]
        remaining = [m for m in cands if m["official_id"] not in claimed]
        for c, hits in unresolved:
            if hits:                            # 세트로는 2개 이상 남음 → 이미지로만 가능
                out[c["id"]] = (None, "ambiguous")
            elif len(no_hit) == 1 and len(remaining) == 1:
                out[c["id"]] = (remaining[0]["official_id"], "elimination")
            else:
                out[c["id"]] = (None, "ambiguous")

        if use_images and image_fn:
            todo = [c for c, _ in unresolved if out[c["id"]][0] is None]
            pool = remaining if no_hit else [m for _, hits in unresolved for m in hits]
            pool = list({m["official_id"]: m for m in pool}.values())
            if todo and pool:
                for cid, oid in image_fn(todo, pool).items():
                    out[cid] = (oid, "image")
    return out


def run_matching(conn, use_images=False):
    ensure_columns(conn)
    cards = [
        dict(id=r[0], card_id=r[1], rarity=r[2], set_code=r[3], image_url=r[4], cur=r[5], cur_m=r[6])
        for r in conn.execute(
            "SELECT id, card_id, rarity, set_code, image_url, matched_official_id, match_method FROM cards"
        ).fetchall()
    ]
    masters = [
        dict(official_id=r[0], card_id=r[1], rarity=r[2], expansion_text=r[3], image_url=r[4])
        for r in conn.execute(
            "SELECT official_id, card_id, rarity, expansion_text, image_url FROM card_master"
        ).fetchall()
    ]
    members = defaultdict(list)
    try:
        for oid, oset, sname in conn.execute("SELECT official_id, official_set, set_name FROM card_master_sets").fetchall():
            members[oid].append((oset, sname))
    except Exception:
        print("  card_master_sets 가 아직 없습니다 (official_sets.py 먼저 실행). 세트 이름 매칭만 사용합니다.")
    set_names = {r[0]: r[1] for r in conn.execute("SELECT set_code, set_name FROM sets").fetchall()}

    image_fn = None
    if use_images:
        from image_match import make_image_fn
        image_fn = make_image_fn()

    result = compute_matches(cards, masters, members, set_names, use_images, image_fn)

    changed = 0
    stats = defaultdict(int)
    valid_ids = {m["official_id"] for m in masters}
    for c in cards:
        oid, method = result.get(c["id"], (None, None))
        # 이전에 이미지 유사도로 정한 연결은, 이번 실행에서 못 정했다고 지우지 않는다
        # (태블릿 파이프라인은 이미지 매칭을 안 하므로, 지우면 PC에서 한 작업이 매번 사라진다)
        if oid is None and c["cur_m"] == "image" and c["cur"] in valid_ids:
            oid, method = c["cur"], "image"
        stats[method] += 1
        if (oid, method) != (c["cur"], c["cur_m"]):
            conn.execute("UPDATE cards SET matched_official_id = ?, match_method = ? WHERE id = ?", (oid, method, c["id"]))
            changed += 1
    conn.commit()
    print(f"매칭 결과: {dict(stats)} / 갱신 {changed}행")
    unmatched = [c for c in cards
                 if result.get(c["id"], (None,))[0] is None and not (c["cur_m"] == "image" and c["cur"] in valid_ids)]
    if unmatched:
        print(f"  연결 못 한 카드 {len(unmatched)}장 (사이트는 기존 방식으로 표시). 예: " +
              ", ".join(f"{c['card_id']}/{c['rarity']}/{c['set_code']}" for c in unmatched[:8]))
    return result


if __name__ == "__main__":
    import turso_http as libsql

    conn = libsql.connect(database=os.environ["TURSO_URL"], auth_token=os.environ["TURSO_TOKEN"])
    run_matching(conn, use_images="--images" in sys.argv)
