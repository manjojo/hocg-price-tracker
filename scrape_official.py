"""
hOCG 공식 사이트 카드 마스터정보 스크래퍼

전략: 사이트 검색/필터가 JS 전용이라 GET 요청으로 안 먹혀서,
      official_id를 순차적으로 스캔하며 yuyu-tei에서 발견된 신규 카드를 찾는 방식.

주의: get_field_text()의 라벨->값 추출 로직과 이미지 셀렉터는
      실제 페이지 HTML(class 구조)을 확인 후 정확히 교체 필요.
      지금은 텍스트 라벨 기반 추정 로직으로 작성됨.
"""

import os
import re
import sys
import time
import requests
from bs4 import BeautifulSoup
import turso_http as libsql

BASE = "https://hololive-official-cardgame.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
}
REQUEST_DELAY_SEC = 1.0
MAX_CONSECUTIVE_MISSES = 30  # 연속 미존재 id가 이 개수 이상이면 스캔 중단


def _normalize_card_id(card_id: str) -> str:
    """'hY01-14' -> 'hY01-014' 처럼 끝 숫자를 3자리로 맞춰서 비교용으로 정규화.
    yuyu-tei와 공식 사이트가 같은 카드를 다른 자릿수로 표기하는 경우가 있어서
    (예: hY01-14 vs hY01-014) 매칭 시 이 차이를 무시하기 위함.
    """
    m = re.match(r"^(.+-)(\d+)$", card_id)
    if not m:
        return card_id
    prefix, num = m.groups()
    return f"{prefix}{num.zfill(3)}"


def get_needed_cards(conn) -> set:
    """yuyu-tei엔 있는데 card_master엔 (card_id, rarity) 조합 자체가 전혀 없는 것들.
    (같은 card_id+rarity의 '다른 일러스트 변형'을 자동으로 찾는 건 이 스캔의 범위 밖 —
    그런 경우는 발생을 미리 알고 있을 때 rescan_specific_card()로 수동 처리)
    """
    rows = conn.execute("""
        SELECT DISTINCT c.card_id, c.rarity FROM cards c
        WHERE NOT EXISTS (
            SELECT 1 FROM card_master cm
            WHERE cm.card_id = c.card_id AND cm.rarity = c.rarity
        )
    """).fetchall()
    return {(r[0], r[1]) for r in rows}


def get_scan_start_id(conn) -> int:
    row = conn.execute("SELECT MAX(official_id) FROM card_master").fetchone()
    return (row[0] or 0) + 1


def get_field_text(soup: BeautifulSoup, label: str):
    """페이지 텍스트에서 빈 줄을 제거한 뒤, '라벨' 다음에 오는 실제 값을 추출.
    라벨과 값이 <span> 등으로 분리되어 다른 줄이 되는 경우까지 대응.
    같은 라벨이 여러 번 나와도(예: 검색 필터 쪽 빈 값) 값이 있는 걸 사용.
    """
    text = soup.get_text(separator="\n")
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for i, line in enumerate(lines):
        if line.startswith(label):
            value = line[len(label):].lstrip("：:").strip()
            if value:
                return value
            if i + 1 < len(lines):
                return lines[i + 1]
    return None


def parse_card_detail(soup: BeautifulSoup, official_id: int):
    card_id = get_field_text(soup, "カードナンバー")
    if not card_id:
        return None  # 존재하지 않는 id (빈 페이지 등) -> 스캔 miss 처리

    title_el = soup.select_one("h1.name")
    name_jp = title_el.get_text(strip=True) if title_el else None

    card_type_raw = get_field_text(soup, "カードタイプ") or ""
    parts = card_type_raw.split("・")
    card_type = parts[0] if parts else None

    data = {
        "card_id": card_id,
        "official_id": official_id,
        "name_jp": name_jp,
        "card_type": card_type,
        "rarity": get_field_text(soup, "レアリティ"),
        "expansion_text": get_field_text(soup, "収録商品"),
        "image_url": None,
        "color": None,
        "bloom_stage": None,
        "hp_or_life": None,
        "has_gift": 0,
        "has_collab": 0,
        "has_bloom_effect": 0,
        "support_subtype": None,
        "is_limited": 0,
        "description_jp": get_field_text(soup, "能力テキスト"),
    }

    # 대표 이미지 (카드 아트) - 실제 class 확인 후 더 좁혀야 함
    img = soup.select_one("img[src*='/wp-content/images/cardlist/']")
    if img:
        data["image_url"] = img.get("src")

    if card_type in ("ホロメン", "Buzzホロメン", "推しホロメン"):
        color_img = soup.select_one("img[src*='texticon/type_']")
        if color_img:
            m = re.search(r"type_(\w+)\.png", color_img.get("src", ""))
            data["color"] = m.group(1) if m else None

        data["bloom_stage"] = get_field_text(soup, "Bloomレベル")
        hp = get_field_text(soup, "HP") or get_field_text(soup, "LIFE")
        data["hp_or_life"] = int(hp) if hp and hp.isdigit() else None

        for kimg in soup.select("img[src*='texticon/']"):
            src = kimg.get("src", "")
            if "gift.png" in src:
                data["has_gift"] = 1
            elif "collabEF.png" in src:
                data["has_collab"] = 1
            elif "bloomEF.png" in src:
                data["has_bloom_effect"] = 1

    elif card_type == "サポート":
        data["support_subtype"] = parts[1] if len(parts) > 1 else None
        data["is_limited"] = 1 if "LIMITED" in parts else 0

    elif card_type == "エール":
        color_img = soup.select_one("img[src*='texticon/type_']")
        if color_img:
            m = re.search(r"type_(\w+)\.png", color_img.get("src", ""))
            data["color"] = m.group(1) if m else None

    return data


def fetch_card_detail(official_id: int):
    url = f"{BASE}/cardlist/?id={official_id}"
    res = requests.get(url, headers=HEADERS)
    if res.status_code != 200:
        return None
    soup = BeautifulSoup(res.text, "html.parser")
    return parse_card_detail(soup, official_id)


def save_card_master(conn, data: dict):
    # 같은 (card_id, rarity)인데 expansion_text가 다른(또는 프로모처럼 텍스트는 같아도
    # official_id가 다른) 기존 row가 있으면, 서로 다른 일러스트가 실제로 존재하는 것.
    existing = conn.execute(
        "SELECT expansion_text, official_id FROM card_master WHERE card_id = ? AND rarity = ?",
        (data["card_id"], data["rarity"]),
    ).fetchall()
    for exp_text, off_id in existing:
        if off_id != data["official_id"]:
            print(
                f"  ℹ 안내: {data['card_id']} ({data['rarity']}) 카드가 여러 일러스트로 "
                f"존재합니다 (official_id={off_id} / {data['official_id']}) — 별도 저장됩니다."
            )

    # 이 (card_id, rarity) 조합에 이미 대표 판본(is_primary=1)이 있는지 직접 확인.
    # (단순히 "다른 row가 있다"가 아니라 "실제로 is_primary=1인 다른 row가 있다"를 확인해야
    # 안전함 - 과거 데이터 상태와 무관하게 항상 정확히 하나만 유지되도록 자기치유됨)
    already_exact = conn.execute(
        "SELECT is_primary FROM card_master WHERE official_id = ?",
        (data["official_id"],),
    ).fetchone()
    if already_exact is not None:
        is_primary = already_exact[0]
    else:
        other_primary = conn.execute(
            "SELECT 1 FROM card_master WHERE card_id = ? AND rarity = ? AND is_primary = 1",
            (data["card_id"], data["rarity"]),
        ).fetchone()
        is_primary = 0 if other_primary else 1

    # official_id를 기준으로 upsert (텍스트가 우연히 같아도 official_id가 다르면 별개 row)
    conn.execute("""
        INSERT INTO card_master (
            card_id, official_id, name_jp, card_type, rarity, expansion_text, image_url,
            color, bloom_stage, hp_or_life, has_gift, has_collab, has_bloom_effect,
            support_subtype, is_limited, description_jp, is_primary, first_seen_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(official_id) DO UPDATE SET
            card_id=excluded.card_id,
            name_jp=excluded.name_jp,
            card_type=excluded.card_type,
            rarity=excluded.rarity,
            expansion_text=excluded.expansion_text,
            image_url=excluded.image_url,
            color=excluded.color,
            bloom_stage=excluded.bloom_stage,
            hp_or_life=excluded.hp_or_life,
            has_gift=excluded.has_gift,
            has_collab=excluded.has_collab,
            has_bloom_effect=excluded.has_bloom_effect,
            support_subtype=excluded.support_subtype,
            is_limited=excluded.is_limited,
            description_jp=excluded.description_jp
    """, (
        data["card_id"], data["official_id"], data["name_jp"], data["card_type"],
        data["rarity"], data["expansion_text"], data["image_url"], data["color"], data["bloom_stage"],
        data["hp_or_life"], data["has_gift"], data["has_collab"], data["has_bloom_effect"],
        data["support_subtype"], data["is_limited"], data["description_jp"], is_primary,
    ))


def get_connection():
    return libsql.connect(
        database=os.environ["TURSO_URL"],
        auth_token=os.environ["TURSO_TOKEN"],
    )


def force_recheck(conn, pairs: list[tuple[str, str]]):
    """이미 card_master에 있어도 강제로 다시 스캔해서, 같은 (card_id, rarity)의
    '새로운 일러스트 버전'을 찾는다. 신규 부스터팩 발매로 기존 카드가 다른 일러스트로
    재록된다는 소식을 미리 알고 있을 때, 그 card_id/rarity 목록을 넣고 실행.

    재록 카드의 official_id가 이미 지나간 스캔 범위 안에 있을 수 있으므로,
    (이어서 스캔하는 일반 스캔과 달리) 항상 official_id=1부터 전체를 다시 훑는다.
    시간이 오래 걸릴 수 있음(~전체 스캔과 비슷, 수십 분).
    """
    needed = set(pairs)
    # 정규화된 키 -> yuyu-tei 쪽 원래 card_id 표기 매핑 (저장 시 이 표기를 써야
    # cards.card_id와 정확히 일치해서 프론트엔드 조인이 됨)
    needed_lookup = {(_normalize_card_id(cid), rarity): cid for cid, rarity in pairs}
    print(f"강제 재탐색 대상 {len(needed)}개: {sorted(needed)}")
    print("전체 범위(official_id=1부터)를 다시 훑습니다 — 시간이 걸릴 수 있어요.")

    current_id = 1
    consecutive_misses = 0
    found_count = 0

    while consecutive_misses < MAX_CONSECUTIVE_MISSES:
        data = fetch_card_detail(current_id)
        if data is None:
            consecutive_misses += 1
        else:
            consecutive_misses = 0
            norm_key = (_normalize_card_id(data["card_id"]), data["rarity"])
            if norm_key in needed_lookup:
                data["card_id"] = needed_lookup[norm_key]  # yuyu-tei 표기로 맞춰서 저장
                save_card_master(conn, data)
                conn.commit()
                found_count += 1
                print(
                    f"  저장됨: {data['card_id']} ({data['rarity']}, "
                    f"수록상품={data['expansion_text']}, official_id={current_id})"
                )
                # needed에서 제거하지 않음 -> 같은 card_id+rarity로 여러 일러스트가
                # 더 있어도 끝까지 계속 찾음 (필요시 Ctrl+C로 중단)
        current_id += 1
        time.sleep(REQUEST_DELAY_SEC)

    print(f"강제 재탐색 완료: {found_count}건 저장/갱신")


def scan_new_cards(conn):
    needed = get_needed_cards(conn)
    if not needed:
        print("신규 카드 없음 (card_master가 cards와 이미 동기화됨)")
        return

    print(f"신규 카드 {len(needed)}개 탐색 시작: {sorted(needed)}")
    needed_lookup = {(_normalize_card_id(cid), rarity): cid for cid, rarity in needed}

    current_id = get_scan_start_id(conn)
    consecutive_misses = 0
    found_count = 0

    while needed and consecutive_misses < MAX_CONSECUTIVE_MISSES:
        data = fetch_card_detail(current_id)
        if data is None:
            consecutive_misses += 1
        else:
            consecutive_misses = 0
            norm_key = (_normalize_card_id(data["card_id"]), data["rarity"])
            if norm_key in needed_lookup:
                original_card_id = needed_lookup[norm_key]
                data["card_id"] = original_card_id  # yuyu-tei 표기로 맞춰서 저장
                saved = False
                for attempt in range(3):
                    try:
                        save_card_master(conn, data)
                        conn.commit()
                        saved = True
                        break
                    except Exception as e:
                        print(f"  DB 오류 (재시도 {attempt + 1}/3): {e}")
                        time.sleep(2)
                        conn = get_connection()  # 재연결
                key = (original_card_id, data["rarity"])
                if saved:
                    needed.remove(key)
                    del needed_lookup[norm_key]
                    found_count += 1
                    print(f"  저장됨: {data['card_id']} ({data['rarity']}, official_id={current_id}, type={data['card_type']})")
                else:
                    print(f"  저장 실패(3회 재시도 후 포기): {key} - 다음 실행 때 다시 시도됨")
        current_id += 1
        time.sleep(REQUEST_DELAY_SEC)

    print(f"완료: {found_count}개 저장, 못 찾은 카드 {len(needed)}개")
    if needed:
        print(f"  못 찾음: {sorted(needed)}")
        sys.exit(1)  # 자동화 환경(GitHub Actions 등)에서 실패로 표시되도록


if __name__ == "__main__":
    conn = libsql.connect(
        database=os.environ["TURSO_URL"],
        auth_token=os.environ["TURSO_TOKEN"],
    )
    scan_new_cards(conn)