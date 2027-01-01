# 오늘의 편의점 — 백엔드(자동 갱신) 설계

매일 한국 시간 자정 직후(00:05·00:30·01:00·06:00 4회, 절전 깨우기 포함) 주환님 PC 가 CU·세븐 목록을 모아 GitHub 에 올리고,
06:00 트리거에서는 그날 수집분이 이미 있어도 **오전 재수집을 한 번**(가격 인상분이 오전에 반영되는 CU·세븐 최신가 확인, `pc/logs/morning-<날짜>.done` 마커로 중복 방지) 더 받는다.
GitHub Actions(무료)가 나머지를 이어서 해 **손 대지 않고** 사이트를 갱신한다.

```
[주환님 PC · 한국 IP]                    [GitHub Actions · 미국 IP]
 collect_kr.py                            check_kr_data.py  ← 오늘 수집분 확인
   CU 목록 (25p) ──┐                       collect_gs25.py + gs25_daily.py (GS25 앱 API)
   세븐 목록 (27p) ─┤  git push            fetch_cu_images.py   (CU 사진 CDN)
   세븐 카탈로그    ┘  ───────────────▶    build_seven_rows.py  (세븐 사진 CDN)
                                          build_all.py    → products_full.json
                                          build_site.py   → site/ (data.json+스프라이트)
                                          recon_site.py   → 불일치면 여기서 중단
                                          deploy-pages    → https://kkp3335-sketch.github.io/posaeng/
```

## 1. 왜 이렇게 나눴나 — 한국 IP 문제 (2026-12-12 실측)

미국 IP(우리 작업 셸 52.35.80.80, AWS us-west)에서 직접 확인한 결과:

| 주소 | 결과 | 뜻 |
|---|---|---|
| `cu.bgfretail.com` | **연결 실패**(TCP 6초 타임아웃, DNS는 정상) | 해외에서 막힘 |
| `www.7-eleven.co.kr`, `m.7-eleven.co.kr` | **연결 실패**(같음) | 해외에서 막힘 |
| `new.7-elevenapp.co.kr` (세븐 앱 API) | **403 Imperva**(`cip=52.35.80.80`) | 데이터센터 IP 차단 |
| `b2c-apigw.woodongs.com` (GS25 API) | 200 | **여기서 가능** |
| `image.woodongs.com` (GS25 사진) | 200 | **여기서 가능** |
| `tqklhszfkvzk6518638.edge.naverncp.com` (CU 사진) | 200 | **여기서 가능** |
| `static.7-elevenapp.co.kr/products/images` (세븐 앱 사진) | **403 Imperva** (2026-12-31부터) | 해외에서 막힘 → **PC(한국 IP)가 받아 커밋** |

→ 목록(텍스트)과 세븐 앱 카탈로그 사진은 한국 IP가 필요하고, CU·GS25 사진은 미국에서 받힌다. 그래서 한국 쪽 일은
`collect_kr.py` 하나로 줄었고, 그 덕에 옛 PDF 인쇄·사진 잘라내기(사진이 다른 상품에 붙던 사고의 원인)를
통째로 없앴다. CU 사진 주소는 카드에서 읽은 상품 ID와 한 몸이고, 세븐은 앱 카탈로그(이름→사진파일)로 잇는다.
세븐 앱 사진은 PC 가 `img_src/seven_api/` 에 받아 커밋해 두면 Actions 의 `build_seven_rows.py` 가
이미 있는 파일을 그대로 재사용한다(다운로드 없음 — 해외 IP 403 과 무관).

### 대안 비교 (결정 근거)
| 방안 | 비용 | 한국 IP | 판정 |
|---|---|---|---|
| **주환님 PC (채택)** | 0원 | 집 IP = 확실 | PC 가 켜져 있어야 함 → 부팅 시 따라잡기 + 실패 시 이슈로 보완 |
| Oracle Cloud Always Free 서울 | 0원(카드 인증 필요) | 서울 데이터센터 IP — CU가 받아주는지 **검증 불가** | 사용자가 PC 쪽을 택함(2026-12-12) |
| 한국 리전 유료 VPS | 월 5,000~10,000원 | 가능 | '비용 0원' 조건 위반 |
| GitHub Actions 만 | 0원 | 불가(위 표) | CU·세븐 수집 불가 |
| Cloudflare Workers | 0원 | egress IP가 한국이라는 보장 없음 | 후보 제외 |

## 2. 파일

| 파일 | 어디서 도나 | 하는 일 |
|---|---|---|
| `pipeline/collect_kr.py` | **PC(한국)** | CU·세븐 목록 + 세븐 앱 카탈로그 → `research/*/collect.json` (표준 라이브러리만). `--fetch-seven-api-images` 는 앱 카탈로그 사진(`static.7-elevenapp.co.kr`)을 `img_src/seven_api/` 에, `--fetch-seven-images` 는 앱 사진이 실제로 없는 상품의 **공식 사이트 사진**(`/upload/product/...`)을 `img_src/seven_web/` 에 240px JPG 로 천천히(동시 3) 받는다 — 이미 있으면 건너뜀, Actions 에서는 실행 안 함 |
| `pc/설치_윈도우.bat` | PC | 파이썬·깃 확인 → 저장소 준비(빈 저장소면 설치 폴더를 첫 커밋으로 push) → 예약 작업 등록 → 시험 수집 |
| `pc/install_task.ps1` | PC | 작업 스케줄러 등록(매일 00:05·00:30·01:00·06:00 4회 + WakeToRun · 로그온 시) |
| `pc/collect_daily.ps1` | PC | 저장소 최신화 → 오늘 했으면 종료(단 **06:00 이후 첫 실행은 오전 재수집 1회** — 마커 `pc/logs/morning-<날짜>.done`) → 수집 → **세븐 앱 사진**(`--fetch-seven-api-images`) → **세븐 공식 사진**(`--fetch-seven-images`) → commit/push(`img_src/seven_api`·`img_src/seven_web` 포함) → 로그. `-ImagesOnly` 는 사진만 받아 올린다 |
| `pipeline/check_kr_data.py` | Actions | 오늘 수집분·건수 확인. 없으면 **25분짜리 GS25 수집을 시작하지 않는다** |
| `pipeline/collect_gs25.py`, `gs25_daily.py`, `carry_badges.py`, `merge_gs25.py` | Actions | GS25 행사 상품(2,800여 건) 수집·병합 |
| `pipeline/fetch_cu_images.py` | Actions | CU 사진 CDN → `img_src/cu_<ID>.jpg` (투명 PNG는 흰 배경). 인덱스 사본(`img_src/cu_imgmap.json`)이 캐시되는 img_src 폴더 안에 있어 이미 있는 사진은 다시 안 받는다(타임아웃 3회 재시도) |
| `pipeline/build_seven_rows.py` | Actions | 세븐 사진 연결: `seven_api`(앱 카탈로그 — PC 가 커밋한 파일·캐시의 파일을 다운로드 없이 재사용) → `seven_web`(PC 가 받아 둔 공식 사이트 사진) → `seven_rows.json` |
| `pipeline/build_all.py` | Actions | 3사 조립 → `research/products_full.json` (묶음·교차증정·인기 포함). 세븐 사진이 아직 빈 상품은 같은 날 CU·GS25 중 정규화 이름이 정확히 같은 상품의 사진을 빌려 쓴다(우선순위 마지막) |
| `pipeline/build_site.py` | Actions | `site/data.json` + 스프라이트 + `index.html` (+ 개인정보처리방침 복사). 꿀조합은 `build_combos.py` 가 그날 수집분으로 매번 새로 계산한다 |
| `pipeline/build_combos.py`, `pipeline/combos.json` | Actions | 꿀조합 레시피(이름만) ↔ 그날 행사 상품·카탈로그를 맞춰 가격·행사 배지 갱신(안 맞는 재료는 그날 보류). `added`(YYYY-MM-DD)가 최신인 조합을 맨 위(최상단)에 놓는다 — 매달 1일 새 조합을 맨 앞에 추가 |
| `pipeline/recon_site.py` | Actions | 공식 목록 ↔ 배포 목록 대조. **불일치면 exit 2 → 배포 안 함** |
| `pipeline/check_site.py` | 개발용 | 헤드리스로 사이트를 열어 카드 수·깨진 이미지·콘솔 오류 확인 |
| `pipeline/tests/test_parsers.py` | 개발용 | CU·세븐 파서를 실제 마크업 픽스처로 검증(사이트가 바뀌면 여기서 먼저 깨진다) |
| `pipeline/tests/test_accuracy_patch.py` | 개발용 | GS25 앱할인 표시 규칙·세븐 할인 정가/할인율 복원·꿀조합 정가 견적·unit_for·PC 06:00 오전 재수집 회귀 |
| `pipeline/tests/test_combos_month.py` | 개발용 | 꿀조합 `added` 최신순 최상단 정렬 + 2027-01 신상 8개 재료 매칭·필드 검증 |
| `.github/workflows/daily.yml` | GitHub | 위를 순서대로 실행, 실패 시 이슈 생성, Pages 배포 |

## 3. 실패했을 때 (안전장치)
1. **PC 가 꺼져 있었다** → `check_kr_data.py` 가 "오늘 수집분 없음"으로 멈춘다. GS25 25분을 낭비하지 않고,
   **직전 배포가 그대로** 남으며 이슈가 하나 생긴다. PC 를 켜면 `collect_daily.ps1`(로그온 트리거)이
   같은 날 수집을 따라잡아 push 하고, 그 push 로 Actions 가 다시 돈다.
2. **한 브랜드만 실패** → `collect_kr.py` 가 `ok:false` 로 남기고 나머지를 올린다. 확인 단계가 멈추므로
   배포는 안 되고 이슈가 남는다(반쪽 데이터를 '오늘 것'으로 올리지 않는다).
3. **대조 불일치**(가격 변동·누락·과잉) → `recon_site.py` 가 exit 2. 사이트는 배포되지 않고 이전 판이 유지된다.
   `research/recon/recon-*.json` 에 차이 목록이 남는다.
4. **사진 일부 실패** → 그 상품만 아이콘 타일로 보인다(틀린 사진을 붙이지 않는다).

## 4. 운영 메모
- **GS25 '할인' 표시 규칙(2027-01-01)**: GS25 `할인`(discountTag=4)의 API `discountPrice` 는 우리동네GS(픽업·배달) **앱 할인가**이고 매장 판매가·혜택가와 다르다. 카드 큰 금액은 공식 정가(`o`)만 보여주고 앱가는 `앱할인` 배지 + 작은 보조 줄(`우리동네GS 앱가 … (…%)`)로만 병기한다. 상세 시트는 정가와 앱 할인가를 둘 다 적고 "오프라인 매장 판매가·혜택가는 앱과 다를 수 있으며, 매장에서는 정가 이하로 판매됩니다." 안내를 붙인다. `data.json` 필드(`p`=앱가, `o`=정가, `r`=할인율)는 그대로라 앱 재빌드 없이 템플릿만으로 반영된다. 꿀조합 재료·총액도 같은 원칙(정가)으로 계산한다.
- **수집일 표기**: `research/collect.json` 의 `collected`. 앱 화면 위 날짜가 이 값이다.
- **세븐 카탈로그**(이름→사진·정가)는 PC 가 `research/seven_live/seven_catalog.json` 으로 매일 올리고(2026-12-18부터),
  그날 것이 `seven_catalog_YYYYMMDD.json` 으로도 남는다. 둘 중 수집일이 가장 새 것 하나를 쓴다.
  캐시가 방금 푸시한 카탈로그를 덮어써도 `build_seven_rows.py` 가 git HEAD 쪽이 더 새로우면 그걸로 되돌린다.
  꿀조합의 세븐 정가 재료는 수집일과 **같은 날**의 카탈로그만 쓴다(낡은 가격 금지).
- **저장소 크기**: PC 가 하루 약 0.5MB(CU 300KB + 세븐 400KB) 커밋한다 → 1년 180MB 남짓.
  부담되면 `pc` 커밋을 주 1회로 바꾸거나(그만큼 신선도 손해) `research/` 를 압축해 올린다.
- **GS25 는 미국 IP에서 20~25분** 걸린다. Actions 무료 한도(비공개 저장소 2,000분/월)로 한 달 약 750분.
  공개 저장소면 분 제한이 없다.
- **CU·세븐은 상품별 행사 기간을 공개하지 않는다** → '기간 미공개'. 세븐은 월 단위(12.01~12.31)만 공개.
  GS25 도 상품별 기간 필드가 없다. 추정값을 넣지 않는다.
- **이마트24는 제외**(이용약관이 크롤링·자동수집 금지). GS25 는 공식 홈페이지가 없어 앱 API 를 쓰므로
  출시 전에 약관을 한 번 더 확인한다(2026-12-11 기록).

## 5. 로컬에서 한 번 돌려 보기
```bash
python3 pipeline/tests/test_parsers.py       # 파서(픽스처)
python3 pipeline/collect_kr.py --brand cu --pages 2   # 한국 IP에서만
python3 pipeline/collect_kr.py --fetch-seven-images  # 한국 IP PC에서만(세븐 공식 사진 → img_src/seven_web/)
python3 pipeline/collect_kr.py --fetch-seven-api-images  # 한국 IP PC에서만(세븐 앱 사진 → img_src/seven_api/)
python3 pipeline/fetch_cu_images.py
python3 pipeline/build_seven_rows.py
python3 pipeline/build_all.py
python3 pipeline/build_site.py
python3 pipeline/recon_site.py               # 0 이면 배포 가능
python3 pipeline/check_site.py --shot /tmp/site.png   # playwright 필요
```

**검증 기록 (2026-12-12)**: 실제 사진으로 위 순서를 끝까지 돌려 대조 `누락 0 · 과잉 0`,
헤드리스 렌더 `콘솔 오류 0 · 깨진 이미지 0` 확인. 실제 데이터 전체(6,445행·사진 6,359장)로
`site/` 21.3MB·`data.json` 904KB 생성 확인.
