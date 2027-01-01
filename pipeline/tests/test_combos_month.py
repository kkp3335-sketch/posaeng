#!/usr/bin/env python3
"""꿀조합 '최신순 최상단' + 2027-01 신상 조합 회귀 테스트 (2027-01-01).

    python3 pipeline/tests/test_combos_month.py

무엇을 지키나
  1) combos.json — 2027-01-01 에 추가한 신상 조합이 5~8개, CU·세븐·GS25 세 브랜드가 모두 들어 있다.
     기존 2026-12 조합은 하나도 지우지 않았다.
  2) added 필드 — 새 조합은 모두 added 를 갖고, 형식은 YYYY-MM-DD 다.
  3) 정렬(build_combos.sort_combos) — added 가 최신인 조합이 맨 위(최상단).
     같은 날짜끼리는 기존 규칙(행사 재료 많은 순 → 총액 싼 순 → 이름).
     added 가 없는 옛 조합은 LEGACY_ADDED(2026-12-12)로 보아 새 조합 아래에 둔다.
  4) build() — 라이브 data.json(2027-01-01)에서 확인한 상품(코드+표시 이름)으로
     새 조합 8개가 전부 재료 매칭에 성공하고 결과 목록의 맨 위에 온다.
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, PIPE)
import build_combos   # noqa: E402

fails = []


def check(ok, msg):
    if ok:
        print('  OK  ', msg)
    else:
        fails.append(msg)
        print('  FAIL', msg)


# 2027-01-01 라이브 data.json(버전 20270101-0752)에서 뽑은 새 조합 재료 스냅샷.
#   (brand, code, raw name, 표시 이름, price, promo)
# 표시 이름은 그대로 둬야 한다 — build_combos.resolve 가 코드와 이름을 둘 다 확인한다.
LIVE_20270101 = [
    ('CU', '27702', '치트키)진한새우탕면', '진한새우탕면', 2100, '2+1'),
    ('CU', '27421', 'CJ)들기름햇반200g', '들기름햇반 200g', 2900, '2+1'),
    ('CU', '29071', '치트키)튀김폭탄튀김우동', '튀김폭탄튀김우동', 2200, '2+1'),
    ('CU', '20115', '농심)카리야포크카레', '카리야포크카레', 4000, '2+1'),
    ('CU', '13558', '삼양)로제불닭떡볶이', '로제불닭떡볶이', 3500, '2+1'),
    ('CU', '8057', 'CJ)맥스봉빅소시지150g', '맥스봉빅소시지 150g', 3900, '1+1'),
    ('GS25', '8801045576497', '오뚜기)크림진짬뽕(대컵)', '크림진짬뽕(대컵)', 2200, '2+1'),
    ('GS25', '8801242039085', 'CJ)삼호어묵얼큰오뎅한그릇360G', '삼호어묵얼큰오뎅한그릇 360G', 3900, '2+1'),
    ('GS25', '8801045571638', '오뚜기)진라면매운맛(대컵)', '진라면매운맛(대컵)', 1600, '2+1'),
    ('GS25', '8801115691181', '서울)체다슬라이스치즈54G', '체다슬라이스치즈 54G', 1600, '할인'),
    ('GS25', '8801104666428', '빙그레)통모짜스트링치즈18G', '통모짜스트링치즈 18G', 1700, '2+1'),
    ('7ELEVEN', '102820', '롯데)빵빠레소프트바바닐라', '빵빠레소프트바바닐라', 1500, '1+1'),
    ('7ELEVEN', '135012', 'PB)초코우유300ml', '초코우유 300ml', 2100, '1+1'),
    ('7ELEVEN', '141691', '동원)매운고추참치90g', '매운고추참치 90g', 3600, '2+1'),
    ('7ELEVEN', '136032', '하림)울릉도얼큰해장국라면', '울릉도얼큰해장국라면', 2200, '2+1'),
    ('7ELEVEN', '070863', '제니코)스트링치즈24g', '스트링치즈 24g', 1800, '1+1'),
    ('7ELEVEN', '138611', '삼립)정통단팥호빵100g(1입)', '정통단팥호빵 100g(1입)', 1800, '2+1'),
    ('7ELEVEN', '810405', 'CJ)오뎅한그릇(얼큰한맛)360g', '오뎅한그릇(얼큰한맛) 360g', 3900, '2+1'),
]

# 2026-12 라이브러리의 기존 조합 20개(지우면 안 된다)
OLD_IDS = [
    'mark-jeongsik-gs25', 'jjapaguri-gs25', 'gongganchun-gs25', 'buldak-cheese-bap-gs25',
    'carbonara-risotto-gs25', 'sari-mandu-gs25', 'sari-mandu-cu', 'budae-cupnoodle-gs25',
    'oji-cheese-fry-gs25', 'cheese-pizza-tteok-gs25', 'buldak-burger-gs25', 'spam-mayo-gs25',
    'tuna-mayo-gs25', 'corn-cheese-gs25', 'samgak-bibimbap-gs25', 'banana-latte-gs25',
    'rabokki-gs25', 'eolbaksa-seven', 'mark-jeongsik-seven', 'jjapaguri-seven',
]

NEW_IDS = [
    'gireum-saewootang-bap-cu', 'curry-fried-udon-cu', 'rose-buldak-bigsausage-cu',
    'cream-odeng-jjambbong-gs25', 'cheese-waterfall-ramen-gs25',
    'bbangpare-chocoemong-seven', 'gouchu-tuna-haejang-ramen-seven', 'hobbang-odengtang-seven',
]


def main():
    lib = json.load(open(os.path.join(PIPE, 'combos.json'), encoding='utf-8'))
    combos = lib['combos']
    by_id = {c['id']: c for c in combos}

    print('[1] combos.json — 2027-01 신상 8개 · 기존 20개 유지')
    check(lib.get('updated') == '2027-01-01', f"updated = 2027-01-01 (실제 {lib.get('updated')})")
    check(len(by_id) == len(combos), 'id 중복 없음')
    for oid in OLD_IDS:
        check(oid in by_id, f'기존 조합 유지: {oid}')
    new = [c for c in combos if c.get('added') == '2027-01-01']
    check(5 <= len(new) <= 8, f'2027-01 추가 조합 5~8개 (실제 {len(new)})')
    check([c['id'] for c in new] == NEW_IDS[:len(new)], '신상 조합은 파일에서도 맨 앞')
    brands = {c['brand'] for c in new}
    check(brands == {'CU', 'GS25', '7ELEVEN'}, f'신상에 CU·GS25·세븐 모두 포함 ({sorted(brands)})')
    for b in ('CU', 'GS25', '7ELEVEN'):
        n = sum(1 for c in new if c['brand'] == b)
        check(n >= 2, f'{b} 신상 2개 이상 ({n})')
    check(any(c['brand'] == 'CU' for c in new), 'CU 꿀조합 0개 문제 해소')

    print('[2] 신상 조합 필드 — 날짜·톤·재료')
    allowed_cat = {'한끼식사', '야식', '간식·디저트', '음료'}
    for c in new:
        cid = c['id']
        for k in ('id', 'brand', 'name', 'cat', 'desc', 'how', 'from', 'source', 'added', 'ing'):
            check(bool(c.get(k)), f'{cid}: {k} 있음')
        check(c['cat'] in allowed_cat, f"{cid}: cat 은 {c['cat']} (허용값)")
        check(len(c['added']) == 10 and c['added'][4] == '-' and c['added'][7] == '-',
              f"{cid}: added 형식 YYYY-MM-DD ({c['added']})")
        check(3 <= len(c['name']) <= 20, f"{cid}: 이름 길이 적당 ({c['name']})")
        check(len(c['desc']) >= 30, f"{cid}: 한 줄 설명이 식욕 돋게 충분히 ({len(c['desc'])}자)")
        check(len(c['how']) >= 40, f"{cid}: 조리법이 따라 할 수 있을 만큼 구체적 ({len(c['how'])}자)")
        check(len(c['ing']) >= 2, f"{cid}: 재료 2개 이상")
        for ing in c['ing']:
            check(bool(ing.get('name')) and bool(ing.get('label')), f"{cid}: 재료 label·name 있음 ({ing.get('label')})")
            check(bool(ing.get('code')), f"{cid}: 재료 코드 있음 ({ing.get('label')})")
    # 기존과 이름이 겹치지 않는다(브랜드+이름)
    names_new = {(c['brand'], c['name']) for c in new}
    names_old = {(c['brand'], c['name']) for c in combos if c.get('added') is None}
    check(not (names_new & names_old), '신상 조합 이름이 기존 조합과 겹치지 않음')

    print('[3] sort_combos — 최신 added 가 최상단')
    def mk(i, ad, pm, tp, nm):
        return dict(id=i, ad=ad, pm=pm, tp=tp, nm=nm)
    arr = [
        mk('old-rich', None, 3, 1000, '가'),
        mk('jan-2', '2027-01-01', 0, 9000, '다'),
        mk('dec', '2026-12-15', 2, 2000, '나'),
        mk('jan-1', '2027-01-01', 0, 5000, '라'),
        mk('jan-pm', '2027-01-01', 2, 8000, '마'),
        mk('feb', '2027-02-01', 0, 9900, '바'),
    ]
    build_combos.sort_combos(arr)
    check([x['id'] for x in arr] == ['feb', 'jan-pm', 'jan-1', 'jan-2', 'dec', 'old-rich'],
          f"최신 날짜 → 같은 날짜는 행사 많은 순·싼 순 → 옛 조합 아래 ({[x['id'] for x in arr]})")
    legacy = [x for x in arr if x['id'] == 'old-rich'][0]
    check((legacy.get('ad') or build_combos.LEGACY_ADDED) == '2026-12-12', 'added 없는 옛 조합은 2026-12-12 로 본다')

    print('[4] build() — 2027-01-01 라이브 상품으로 8개 전부 매칭·최상단')
    products_full = {'products': [
        dict(brand=b, code=code, name=raw, disp=disp_n, price=price, promo=promo,
             cat='간편식', img='', imgurl='', orig=None, rate=None, bundle='')
        for b, code, raw, disp_n, price, promo in LIVE_20270101
    ]}
    tmp = tempfile.mkdtemp(prefix='combos_test_')
    old_res, old_combos = build_combos.RES, build_combos.COMBOS
    try:
        build_combos.RES = tmp               # 격리: 이 시험은 라이브 수집 파일을 읽지 않는다
        out, skipped = build_combos.build(products_full, {}, '2027-01-01', lambda n: '간편식')
    finally:
        build_combos.RES = old_res
        build_combos.COMBOS = old_combos
        shutil.rmtree(tmp, ignore_errors=True)
    got = [c['id'] for c in out]
    # 같은 날짜(2027-01-01) 안에서는 기존 규칙: 행사 재료 많은 순 → 총액 싼 순
    expected = [
        'cheese-waterfall-ramen-gs25',      # 행사 3개 · 4,900원
        'gouchu-tuna-haejang-ramen-seven',  # 행사 3개 · 7,600원
        'bbangpare-chocoemong-seven',       # 행사 2개 · 3,600원
        'gireum-saewootang-bap-cu',         # 5,000원
        'hobbang-odengtang-seven',          # 5,700원
        'cream-odeng-jjambbong-gs25',       # 6,100원
        'curry-fried-udon-cu',              # 6,200원
        'rose-buldak-bigsausage-cu',        # 7,400원
    ]
    check(got == expected, f'새 조합 8개 전부 재료 매칭 + 최상단, 같은 달 안은 옛 규칙 순 ({got})')
    check(all(x[0] not in NEW_IDS for x in skipped), f'신상 조합 보류 0건 (보류: {skipped})')
    check(len(out) == len(NEW_IDS), '오늘 상품이 없는 기존 조합은 지어내지 않고 빠진다')
    for c in out:
        check(c.get('ad') == '2027-01-01', f"{c['id']}: 결과에 added(ad) 실려 정렬에 쓰임")
        check(c['pm'] >= 1, f"{c['id']}: 오늘 행사 재료 {c['pm']}개")
    # 코드가 틀리면(다른 상품) 그 조합은 빠져야 한다 — 회귀 방지
    bad = {'products': [dict(p) for p in products_full['products']]}
    for p in bad['products']:
        if p['code'] == '27702':
            p['disp'] = '다른상품'; p['name'] = '다른)다른상품'
    build_combos.RES = tmp
    try:
        out2, skipped2 = build_combos.build(bad, {}, '2027-01-01', lambda n: '간편식')
    finally:
        build_combos.RES = old_res
        shutil.rmtree(tmp, ignore_errors=True)
    check('gireum-saewootang-bap-cu' in [s[0] for s in skipped2], '코드가 다른 상품을 가리키면 그 조합은 보류(지어내지 않음)')

    print()
    if fails:
        print(f'실패 {len(fails)}건')
        return 1
    print('전부 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
