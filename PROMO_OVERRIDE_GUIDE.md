# 카드 일러스트 불일치 대응 가이드

같은 카드ID+레어도인데 여러 일러스트가 존재하는 카드(재록판, 프로모 등)를
발견했을 때 처리하는 전체 절차입니다.

## 배경

- 부스터팩 재록 카드: 공식 사이트의 `収録商品`(수록상품) 필드에 정확한 상품명이 있어서
  `sets.set_name`과 부분 문자열 매칭으로 **자동으로 올바른 일러스트가 매칭됩니다.**
  → 이 경우는 아무것도 안 해도 됩니다.
- 프로모 카드끼리 겹치는 경우: 공식 사이트가 전부 `PRカード`라는 같은 카테고리로만
  분류해둬서, 자동 매칭이 불가능합니다. → 아래 절차로 **수동 등록**이 필요합니다.

## 1단계 — 문제 있는 카드 찾기

```sql
-- 같은 card_id+rarity인데 yuyu-tei엔 여러 세트로 등록되어 있고
-- card_master엔 일러스트가 부족한 카드 목록
SELECT c.card_id, c.rarity,
       COUNT(DISTINCT c.set_code) as yuyu_tei_variants,
       COUNT(DISTINCT cm.expansion_text) as card_master_variants
FROM cards c
LEFT JOIN card_master cm ON cm.card_id = c.card_id AND cm.rarity = c.rarity
GROUP BY c.card_id, c.rarity
HAVING COUNT(DISTINCT c.set_code) > 1
ORDER BY c.card_id, c.rarity;
```

또는 `rescan_all_reprints.py`를 실행하면 이 목록을 자동으로 뽑아서
공식 사이트 재탐색까지 한 번에 처리합니다.

## 2단계 — 실제로 그림이 다른지 확인

`card_master`에 이미 여러 `official_id`가 있는지 확인:

```sql
SELECT official_id, expansion_text, image_url
FROM card_master
WHERE card_id = '카드ID' AND rarity = '레어도';
```

- **1건만 나옴**: 아직 재탐색 전. `force_recheck()`로 새 일러스트를 찾아야 함
  (아래 3단계 전에 먼저 실행).
- **2건 이상 나옴**: 그림 자체는 이미 잘 저장돼 있음. 화면에 뭐가 나오는지만 문제.

## 3단계 — 아직 못 찾았다면: 공식 사이트에서 강제 재탐색

```python
import os, libsql
from scrape_official import force_recheck

conn = libsql.connect(database=os.environ["TURSO_URL"], auth_token=os.environ["TURSO_TOKEN"])
force_recheck(conn, [("카드ID", "레어도")])
```

- `official_id=1`부터 전체를 다시 훑으므로 시간이 걸림(~40분).
- 여러 카드를 한 번에 넣어도 스캔은 한 번만 돌면 되므로, 발견된 문제 카드들을
  리스트로 모아서 한 번에 처리하는 게 효율적.

## 4단계 — yuyu-tei 상품과 공식 일러스트를 눈으로 매칭

```sql
-- yuyu-tei 쪽 상품 정보
SELECT id, product_id, set_code, card_id, rarity, name
FROM cards WHERE card_id = '카드ID' AND rarity = '레어도';

-- 공식 사이트 쪽 일러스트 후보들
SELECT official_id, expansion_text, image_url
FROM card_master WHERE card_id = '카드ID' AND rarity = '레어도';
```

- yuyu-tei 상품 사진: `https://card.yuyu-tei.jp/hocg/front/{set_code}/{product_id}.jpg`
- 공식 사이트 사진: `https://hololive-official-cardgame.com{image_url}`

두 사진을 직접 열어서 비교 → 어느 `product_id`가 어느 `official_id`와
같은 그림인지 확인.

## 5단계 — 매칭 등록

`add_card_override.py`의 `MAPPING` 리스트에 추가:

```python
MAPPING = [
    (product_id, "set_code", official_id),
    # 여러 개 추가 가능
]
```

실행:
```powershell
python add_card_override.py
```

`INSERT OR REPLACE`라서 여러 번 실행해도 안전하고, 기존 매칭을 덮어쓰고 싶을 때도
같은 방식으로 다시 실행하면 됩니다.

## 6단계 — 확인

사이트(`npm run dev`)에서 해당 카드가 올바른 일러스트로 나오는지 확인.

---

## 참고: 매칭 우선순위 (queries.ts)

화면에 카드를 보여줄 때 이 순서로 이미지/정보를 고릅니다:

1. `card_image_overrides`에 수동 등록된 게 있으면 그것 (최우선)
2. 없으면 `収録商品`에 그 카드의 세트 이름이 포함된 것 (자동 매칭)
3. 그것도 없으면 `is_primary=1`로 지정된 대표 판본 (기본값)
