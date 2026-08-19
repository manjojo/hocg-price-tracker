# hOCG 가격 사이트 - 파이썬 스크래핑 파트 정리

## 1. 지금 필요한 핵심 파일 (계속 사용됨)

| 파일 | 역할 |
|---|---|
| `scrape.py` | yuyu-tei에서 세트 목록 + 카드/가격 정보를 긁어옴 (`scrape_all()`) |
| `save_to_db.py` | `scrape.py` 결과를 `sets`/`cards`/`price_history` 테이블에 저장 |
| `scrape_official.py` | 공식 hOCG 사이트에서 카드 마스터정보(타입/색상/이미지/효과 등) 스캔, `card_master` 테이블에 저장. `scan_new_cards()`(자동 신규 탐색), `force_recheck()`(수동 강제 재탐색) 포함 |
| `update_exchange_rate.py` | 엔화→원화 환율 조회 및 `exchange_rate` 테이블에 저장 |
| `run_pipeline.py` | **메인 실행 파일** — 위 네 개를 순서대로(스크래핑 → 저장 → 공식정보 → 환율) 한 번에 실행. 앞으로 자동화(Vercel Cron 등)도 이 파일을 호출하게 될 것 |
| `requirements.txt` | 의존 패키지 목록 (`requests`, `beautifulsoup4`, `libsql`) |

## 2. 가끔 쓰는 유틸리티 (필요할 때만 실행, 남겨둘 것)

| 파일 | 역할 | 언제 쓰는지 |
|---|---|---|
| `add_card_override.py` | 카드 일러스트 수동 매칭 등록 | 프로모 카드처럼 자동 매칭 안 되는 카드 발견 시 |
| `rescan_all_reprints.py` | 재록 의심 카드 전체 탐색 + 일괄 재스캔 | 신규 부스터팩 발매 후, 재록/다른 일러스트 카드 점검할 때 |
| `PROMO_OVERRIDE_GUIDE.md` | 위 두 개 쓰는 전체 절차 문서 | 참고용, 계속 보관 |

## 3. 이제 필요 없는 파일 (이미 적용 완료된 1회성 마이그레이션)

DB 구조를 만들거나 바꿀 때 한 번만 실행하고 끝난 스크립트들입니다. **이미 실제 DB에 반영되어 있어서 다시 실행할 일이 없어요.** 삭제하셔도 되고, 나중에 기록용으로 `archive/` 폴더 하나 만들어서 옮겨두셔도 됩니다.

- `create_tables.py`
- `recreate_schema.py`
- `recreate_card_master.py` (및 이후 버전들 — `_v2`, `_v3`, `_v4`가 있다면 전부)
- `recreate_card_master_v5.py` ← 이것만 예외로 **보관 추천** (지금 실제 스키마와 일치하는 "최종 정답"이라, 나중에 DB를 통째로 새로 만들어야 할 상황이 오면 참고용으로 유용)
- `add_is_primary.py`
- `create_overrides_table.py`
- `create_exchange_rate_table.py`
- `clean_set_names.py`
- `rebuild_all_card_master.py` (다만 나중에 카드 마스터정보를 통째로 재구축해야 할 극단적 상황이 오면 다시 쓸 수도 있으니, 지워도 되고 남겨도 무방)
- `override_hBP01-076.py` (특정 카드 하나만을 위한 1회성 스크립트 — 범용 버전인 `add_card_override.py`로 대체됨)

## 4. 디버그/테스트용 (삭제 추천)

- `test1.py`, `test_official_detail.py`, `test_parse_full.py`, `DB_ConnectTest.py` 등 — 개발 중 확인용으로 만들었던 것들

## 5. 옛날 이름의 중복 파일 (삭제 추천)

파일명을 통일하면서(하이픈/대문자 문제로) 새로 만든 것들이라, 아래 옛날 이름 파일이 남아있다면 지우셔도 됩니다:

- `yuyu-tei_Scraping.py` / `yuyutei_Scraping.py` → `scrape.py`로 대체됨
- `HOCGofficial_Scraping.py` → `scrape_official.py`로 대체됨
- `Save_To_DB.py` → `save_to_db.py`로 대체됨
- `Run_Pipeline.py` → `run_pipeline.py`로 대체됨

---

## 전체 작동 방식 요약

```
[매 실행마다: run_pipeline.py]

1단계) scrape.py
  - yuyu-tei "収録弾" 필터에서 전체 세트 목록을 매번 새로 읽어옴 (신규 부스터팩 자동 대응)
  - 각 세트 페이지에서 카드ID/레어도/이름/판매가 파싱
       ↓
2단계) save_to_db.py
  - sets 테이블: 세트 upsert
  - cards 테이블: (product_id, set_code) 조합 기준 카드 upsert
  - price_history 테이블: 이번 스크래핑 시각으로 새 가격 row 추가 (계속 누적 → 가격 추이 그래프의 원천)
       ↓
3단계) scrape_official.py
  - cards에는 있는데 card_master엔 없는 (card_id, rarity) 찾기
  - 공식 사이트를 official_id=1부터 순차 스캔하며 해당 카드 마스터정보(타입/색상/이미지/효과 등) 수집
  - card_master 테이블에 official_id 기준으로 저장 (동일 카드ID+레어도라도 일러스트가 다르면 별도 row)
       ↓
4단계) update_exchange_rate.py
  - open.er-api.com에서 엔화→원화 환율 조회, exchange_rate 테이블에 기록
```

**화면 표시 시 카드 이미지/정보를 고르는 우선순위** (Next.js `queries.ts`에서 처리):
1. `card_image_overrides`에 수동 등록된 게 있으면 그것 (프로모 등 자동 매칭 불가 예외)
2. 공식 사이트 `収録商品` 텍스트에 그 카드의 세트 이름이 포함되면 그것 (자동 매칭)
3. 그것도 없으면 `is_primary=1`인 대표 판본
