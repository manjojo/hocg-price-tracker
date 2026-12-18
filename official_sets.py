"""
공식 사이트 '세트별 목록' 수집 (카드샵 시스템의 개편 방식을 이식)

기존(scrape_official.py): official_id 를 1번부터 순차 스캔 → 오래 걸리고, 어떤 판본이 어느 세트에 수록됐는지는
                          수록상품 글자(expansion_text)를 set_name 에 부분일치시켜 '추측'했다.
이 모듈:   공식 사이트의 세트별 목록(cardsearch)을 직접 읽어서
           1) 판본(official_id)이 어느 공식 세트에 속하는지를 card_master_sets 에 그대로 기록하고
           2) card_master 에 아직 없는 판본만 상세 페이지를 열어 저장하고
           3) 이미지 파일명에서 일러스트 구분값(illust_variant)을 뽑아 저장한다.

사이트 구조 (카드샵 코드 / 2026-11 샘플로 확인)
  세트 목록   /cardlist/ 의 <select name="expansion_name"> 선택지
  세트 1쪽    /cardlist/cardsearch/?expansion=<코드>   (+ "var max_page = N;")
  2쪽 이후    /cardlist/cardsearch_ex?expansion=<코드>&view=image&page=<N>   (<li> 조각)
  판본 링크   <a href="/cardlist/?id=22&expansion=hBP01..."><img src="이미지">
"""

import re
import sys
import time
from pathlib import PurePosixPath
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from scrape_official import (
    BASE, HEADERS, REQUEST_DELAY_SEC, fetch_card_detail, save_card_master, _normalize_card_id,
)

MAX_PAGE_RE = re.compile(r"var\s+max_page\s*=\s*(\d+)")
GALLERY_SELECTOR = "ul.cardlist-Result_List_Gallery li a"

_session = None


def get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(HEADERS)
    return _session


def get_text(url: str, retries: int = 3) -> str:
    last = None
    for attempt in range(retries):
        try:
            res = get_session().get(url, timeout=30)
            res.raise_for_status()
            return res.text
        except requests.RequestException as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise last


# ---------------------------------------------------------------- 순수 파싱 (네트워크 없음)

def parse_set_options(html: str) -> list[dict]:
    """/cardlist/ → [{"code": "hBP01", "name": "ブースターパック「ブルーミングレディアンス」"}, ...]"""
    soup = BeautifulSoup(html, "html.parser")
    select = soup.find("select", attrs={"name": "expansion_name"})
    if select is None:
        raise RuntimeError("공식 사이트 세트 선택 목록(select[name=expansion_name])을 찾지 못했습니다. 사이트 구조 변경 가능성.")
    return [
        {"code": o["value"].strip(), "name": o.get_text(strip=True)}
        for o in select.find_all("option") if o.get("value", "").strip()
    ]


def parse_gallery(html: str, fragment: bool = False) -> list[dict]:
    """세트 목록 페이지(또는 2쪽 이후 조각) → [{"official_id": 22, "image": "/wp-content/..."}]"""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for a in soup.select("li a" if fragment else GALLERY_SELECTOR):
        ids = parse_qs(urlparse(a.get("href", "")).query).get("id")
        if not ids or not ids[0].isdigit():
            continue
        img = a.find("img")
        out.append({"official_id": int(ids[0]), "image": img.get("src") if img else None})
    return out


def illust_variant_from_image(image_url: str, card_number: str, rarity: str) -> str:
    """
    이미지 파일명에서 카드번호·레어도를 빼고 남은 부분 = 일러스트 구분값.
      hBP01-001_OSR → ""   hBP01-072_C_02 → "02"   hBP04-050_02_C → "02"   hBP01-007_P_01 → "01"
    """
    if not image_url:
        return ""
    stem = PurePosixPath(urlparse(image_url).path).stem
    if card_number and stem.startswith(card_number):
        stem = stem[len(card_number):]
    tokens = [t for t in stem.split("_") if t]
    if rarity in tokens:
        tokens.remove(rarity)
    return "_".join(tokens)


# ---------------------------------------------------------------- 네트워크

def fetch_official_sets() -> list[dict]:
    return parse_set_options(get_text(f"{BASE}/cardlist/"))


def fetch_set_entries(code: str) -> list[dict]:
    first = get_text(f"{BASE}/cardlist/cardsearch/?expansion={code}")
    m = MAX_PAGE_RE.search(first)
    max_page = int(m.group(1)) if m else 1
    entries = parse_gallery(first)
    for page in range(2, max_page + 1):
        time.sleep(REQUEST_DELAY_SEC)
        entries += parse_gallery(
            get_text(f"{BASE}/cardlist/cardsearch_ex?expansion={code}&view=image&page={page}"), fragment=True)
    seen, unique = set(), []
    for e in entries:
        if e["official_id"] not in seen:
            seen.add(e["official_id"])
            unique.append(e)
    return unique


# ---------------------------------------------------------------- DB

def ensure_schema(conn):
    """없으면 만든다 (여러 번 실행해도 안전)."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS card_master_sets (
            official_id   INTEGER NOT NULL,
            official_set  TEXT    NOT NULL,
            set_name      TEXT,
            PRIMARY KEY (official_id, official_set)
        )
    """)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(card_master)").fetchall()}
    if "illust_variant" not in cols:
        conn.execute("ALTER TABLE card_master ADD COLUMN illust_variant TEXT")


def _yuyu_card_id_lookup(conn) -> dict:
    """정규화한 카드번호 → yuyu-tei 표기 (hY01-014 → hY01-14). cards.card_id 와 조인되도록 저장할 때 쓴다."""
    rows = conn.execute("SELECT DISTINCT card_id FROM cards").fetchall()
    return {_normalize_card_id(r[0]): r[0] for r in rows if r[0]}


def sync_official_sets(conn, only_sets: list[str] | None = None, max_new: int | None = None):
    """
    공식 사이트의 세트별 목록을 읽어 card_master_sets 를 채우고, card_master 에 없는 판본만 새로 저장.
    max_new: 한 번에 저장할 새 판본 수 상한 (None 이면 제한 없음). 남은 건 다음 실행 때 이어서.
    """
    ensure_schema(conn)
    known = {r[0] for r in conn.execute("SELECT official_id FROM card_master").fetchall()}
    lookup = _yuyu_card_id_lookup(conn)

    sets = fetch_official_sets()
    if only_sets:
        sets = [s for s in sets if s["code"] in only_sets]
    print(f"공식 세트 {len(sets)}개 확인")

    new_saved = failed = linked = 0
    pending: dict[int, str | None] = {}      # 새로 저장해야 할 official_id

    for s in sets:
        try:
            entries = fetch_set_entries(s["code"])
        except Exception as e:
            print(f"  [WARN] {s['code']} 목록 읽기 실패: {e}")
            continue
        for e in entries:
            conn.execute(
                "INSERT OR IGNORE INTO card_master_sets (official_id, official_set, set_name) VALUES (?, ?, ?)",
                (e["official_id"], s["code"], s["name"]),
            )
            linked += 1
            if e["official_id"] not in known:
                pending[e["official_id"]] = e["image"]
        conn.commit()
        time.sleep(REQUEST_DELAY_SEC)

    print(f"세트 소속 기록 {linked}건, 새 판본 {len(pending)}개")

    for official_id in sorted(pending):
        if max_new is not None and new_saved >= max_new:
            print(f"  (상한 {max_new}개에 도달 — 나머지는 다음 실행 때 이어서)")
            break
        data = None
        for attempt in range(3):
            try:
                data = fetch_card_detail(official_id)
                break
            except Exception as e:
                print(f"  상세 읽기 오류 id={official_id} ({attempt + 1}/3): {e}")
                time.sleep(2)
        time.sleep(REQUEST_DELAY_SEC)
        if data is None:
            failed += 1
            continue
        data["card_id"] = lookup.get(_normalize_card_id(data["card_id"]), data["card_id"])
        try:
            save_card_master(conn, data)
            conn.execute(
                "UPDATE card_master SET illust_variant = ? WHERE official_id = ?",
                (illust_variant_from_image(data["image_url"], data["card_id"], data["rarity"]), official_id),
            )
            conn.commit()
            new_saved += 1
            print(f"  저장: {data['card_id']} ({data['rarity']}) official_id={official_id}")
        except Exception as e:
            failed += 1
            print(f"  저장 실패 id={official_id}: {e}")

    backfill_illust_variant(conn)
    print(f"완료: 새 판본 {new_saved}개 저장, 실패 {failed}개")
    return new_saved, failed


def backfill_illust_variant(conn):
    """illust_variant 가 비어 있는(NULL) 기존 행을 image_url 에서 채운다. 이미 값이 있으면 건드리지 않음."""
    rows = conn.execute(
        "SELECT official_id, card_id, rarity, image_url FROM card_master WHERE illust_variant IS NULL"
    ).fetchall()
    for official_id, card_id, rarity, image_url in rows:
        # 이미지 파일명은 공식 카드번호(자릿수 정규화 전)를 쓰므로 카드번호는 파일명 앞부분에서 직접 자른다
        stem = PurePosixPath(urlparse(image_url or "").path).stem
        number = stem.split("_")[0] if stem else ""
        conn.execute(
            "UPDATE card_master SET illust_variant = ? WHERE official_id = ?",
            (illust_variant_from_image(image_url, number, rarity), official_id),
        )
    conn.commit()
    if rows:
        print(f"illust_variant 채움: {len(rows)}행")


if __name__ == "__main__":
    import os
    import turso_http as libsql

    conn = libsql.connect(database=os.environ["TURSO_URL"], auth_token=os.environ["TURSO_TOKEN"])
    only = sys.argv[1:] or None          # 예: python official_sets.py hBP09 hEB01
    sync_official_sets(conn, only_sets=only)
