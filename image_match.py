"""
이미지 유사도 매칭 (선택 기능, Pillow 필요: pip install pillow)

카드샵 시스템 collectors/common/imagehash.py + matcher.assign 이식.
유유테이 사진은 실물 홀로 사진이라 어둡거나 번들거려서, 카드 전체가 아니라 '그림 영역'만 잘라
밝기에 영향받지 않는 상관계수(NCC)로 비교한다. 같은 그림 0.5~0.9 / 다른 그림 -0.3~0.35.
확실한 쌍부터 1:1로 고정하고, 마지막에 하나씩 남으면 연결(남은 후보).
"""

import io
from itertools import permutations

import requests

BASE = "https://hololive-official-cardgame.com"
ART_BOX = (0.06, 0.10, 0.94, 0.60)
SIG_W, SIG_H = 24, 32
MIN_SCORE, MIN_MARGIN, PERM_MARGIN, PERM_MAX = 0.4, 0.2, 0.25, 7


def signature(data: bytes) -> bytes:
    from PIL import Image
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    w, h = img.size
    box = (round(w * ART_BOX[0]), round(h * ART_BOX[1]), round(w * ART_BOX[2]), round(h * ART_BOX[3]))
    return img.convert("RGB").crop(box).convert("L").resize((SIG_W, SIG_H), Image.LANCZOS, reducing_gap=2.0).tobytes()


def _ncc(a, b) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    s = sa = sb = 0.0
    for x, y in zip(a, b):
        x -= ma
        y -= mb
        s += x * y
        sa += x * x
        sb += y * y
    return s / ((sa * sb) ** 0.5 + 1e-9)


def _gradient(sig: bytes) -> list:
    out = []
    for y in range(SIG_H - 1):
        for x in range(SIG_W - 1):
            i = y * SIG_W + x
            out.append(((sig[i + 1] - sig[i]) ** 2 + (sig[i + SIG_W] - sig[i]) ** 2) ** 0.5)
    return out


def similarity(a: bytes, b: bytes) -> float:
    return round((_ncc(a, b) + _ncc(_gradient(a), _gradient(b))) / 2, 3)


def assign(sims: dict, rids: list, pids: list, already_linked: int = 0) -> dict:
    """sims[(카드id, 판본id)] → {카드id: 판본id}. 확실한 쌍부터, 마지막은 소거/전체 짝짓기."""
    rest_r, rest_p, out = list(rids), list(pids), {}
    while True:
        best = None
        for r in rest_r:
            for p in rest_p:
                s = sims.get((r, p))
                if s is None or s < MIN_SCORE:
                    continue
                row = max((sims[(r, q)] for q in rest_p if q != p and (r, q) in sims), default=-1.0)
                col = max((sims[(q, p)] for q in rest_r if q != r and (q, p) in sims), default=-1.0)
                if s - row >= MIN_MARGIN and s - col >= MIN_MARGIN and (best is None or s > best[0]):
                    best = (s, r, p)
        if best is None:
            break
        _, r, p = best
        out[r] = p
        rest_r.remove(r)
        rest_p.remove(p)
    same = len(rids) == len(pids)
    if same and len(rids) + already_linked >= 2 and len(rest_r) == 1 and len(rest_p) == 1:
        out[rest_r[0]] = rest_p[0]
    elif same and 2 <= len(rest_r) <= PERM_MAX and all((r, p) in sims for r in rest_r for p in rest_p):
        totals = sorted(((sum(sims[(r, p)] for r, p in zip(rest_r, perm)), perm) for perm in permutations(rest_p)),
                        key=lambda t: -t[0])
        if totals[0][0] - totals[1][0] >= PERM_MARGIN:
            for r, p in zip(rest_r, totals[0][1]):
                out[r] = p
    return out


def make_image_fn():
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    cache = {}

    def sig_of(url):
        if url not in cache:
            try:
                res = session.get(url, timeout=30)
                res.raise_for_status()
                cache[url] = signature(res.content)
            except Exception as e:
                print(f"  이미지 읽기 실패 {url}: {e}")
                cache[url] = None
        return cache[url]

    def image_fn(cards, masters):
        sims = {}
        for c in cards:
            cs = sig_of(c["image_url"]) if c.get("image_url") else None
            for m in masters:
                url = m["image_url"] or ""
                ms = sig_of(url if url.startswith("http") else BASE + url) if url else None
                if cs is not None and ms is not None:
                    sims[(c["id"], m["official_id"])] = similarity(cs, ms)
        return assign(sims, [c["id"] for c in cards], [m["official_id"] for m in masters])

    return image_fn
