#!/usr/bin/env python3
"""combos.json + 그날 수집분 → 앱에 넣을 꿀조합 목록 (build_page.py 가 부른다).

원칙 (2026-12-12 사용자 지시: "데이터는 반드시 실제 상품과 일치")
 1) 가격과 행사 여부는 **그날 수집분에서만** 읽는다. combos.json 에는 상품 이름만 적는다.
    → 다음 날 빌드해도 그날 행사·그날 가격으로 다시 계산된다(라이브러리는 누적, 가격은 매일 새로).
 2) 재료 하나라도 그날 데이터에서 확인되지 않으면 그 조합은 **그날 화면에 싣지 않는다**.
    (없는 상품·낡은 가격을 지어내지 않는다. 빌드 로그에 '보류'로 남긴다.)
 3) 재료는 코드(가장 정확) → 상품명 정확 일치 순으로 잇는다. 애매한 유사 매칭은 하지 않는다.

재료를 확인하는 순서
  · 그날 행사 상품(products_full.json) — 행사 배지·행사가. 3사 모두.
  · 카탈로그(정가) — **그날 수집한 것만**: GS25 research/gs25/pool_full.json(매일 갱신),
    7ELEVEN research/seven_live/seven_catalog_YYYYMMDD.json(파일 날짜 == 수집일일 때만),
    CU 는 카탈로그가 없어 행사 상품만 확인된다.
"""
import glob
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.normpath(os.path.join(BASE, '..', 'research'))
COMBOS = os.path.join(BASE, 'combos.json')

# combos.json 의 added(YYYY-MM-DD) 가 없던 초기 라이브러리(2026-12-12 첫 배포)의 날짜.
# 새 조합은 모두 added 를 적는다 — 날짜가 없으면 이 값으로 보고 최신 조합 아래에 둔다.
LEGACY_ADDED = '2026-12-12'


def sort_combos(combos):
    """최신에 추가한 조합이 맨 위(최상단) → 같은 날짜 안에서는 행사 재료 많은 순 → 싼 순.

    주인님 지시(2026-12-31): "매달 1일이 최대로 넣어 그리고 순은 최신게 최상단순".
    added 는 YYYY-MM-DD 라 문자열 사전순이 곧 날짜순이다. 같은 날짜끼리는 먼저 정렬해 둔
    기존 규칙(-행사 재료 수, 총액, 이름) 순서를 안정 정렬이 그대로 지킨다.
    """
    combos.sort(key=lambda x: (-x['pm'], x['tp'], x['nm']))
    combos.sort(key=lambda x: x.get('ad') or LEGACY_ADDED, reverse=True)
    return combos

BRAND_KO = {'CU': 'CU', 'GS25': 'GS25', '7ELEVEN': '세븐일레븐'}

# 세븐 앱 카탈로그의 분류명(dispClassNm) → 앱 카테고리. 조합 카드의 재료 아이콘을 고르는 데만 쓴다.
SEVEN_CLS = [
    ('아이스크림', '아이스크림'), ('얼음', '기타'),
    ('맥주', '주류'), ('와인', '주류'), ('위스키', '주류'), ('양주', '주류'), ('전통주', '주류'), ('주류', '주류'),
    ('우유', '유제품'), ('치즈', '유제품'), ('유제품', '유제품'),
    ('냉장', '간편식'), ('냉동', '간편식'), ('컵라면', '간편식'), ('라면', '간편식'), ('면', '간편식'),
    ('즉석', '간편식'), ('김밥', '간편식'), ('도시락', '간편식'), ('햄버거', '간편식'), ('간편', '간편식'),
    ('음료', '음료'), ('주스', '음료'), ('생수', '음료'), ('커피', '음료'), ('차', '음료'), ('드링크', '음료'),
    ('스낵', '과자'), ('비스킷', '과자'), ('초콜릿', '과자'), ('젤리', '과자'), ('껌', '과자'),
    ('과자', '과자'), ('빵', '과자'), ('안주', '과자'),
    ('헤어', '생활용품'), ('바디', '생활용품'), ('생리대', '생활용품'), ('가정용품', '생활용품'), ('의약', '생활용품'),
]


def seven_cat(cls, name, cat_of):
    for key, cat in SEVEN_CLS:
        if key in (cls or ''):
            return cat
    return cat_of(name)


def norm(s):
    return re.sub(r'\s+', '', (s or '')).upper()


def _disp_strip(n):
    """build_all.disp 와 같은 접두어 정리(제조사 ')' 떼기) — 카탈로그 상품 이름 표시용."""
    return re.sub(r'^[A-Za-z가-힣0-9&]{1,8}\)\s*', '', n or '').strip()


class Today:
    """그날 수집분 인덱스."""

    def __init__(self, products_full, collected):
        self.collected = collected
        d = products_full
        self.promo_by_code = {}
        self.promo_by_name = {}
        for p in d.get('products', []):
            key = (p['brand'], p['code'])
            self.promo_by_code.setdefault(key, p)
            for nm in (p.get('name'), p.get('disp')):
                if nm:
                    self.promo_by_name.setdefault((p['brand'], norm(nm)), p)

        # GS25 카탈로그(정가) — pool_full.json 은 매일 갱신된다
        self.gs25 = {}
        self.gs25_by_name = {}
        path = os.path.join(RES, 'gs25', 'pool_full.json')
        if os.path.exists(path):
            for code, v in json.load(open(path)).items():
                f = v.get('f') or {}
                name = f.get('itemName') or ''
                if not name:
                    continue
                rec = dict(code=code, name=name,
                           price=int(float(f.get('sellPrice') or 0)), f=f)
                self.gs25[code] = rec
                self.gs25_by_name.setdefault(norm(name), rec)

        # 세븐 카탈로그(정가) — 수집일과 같은 날짜의 카탈로그만 쓴다(낡은 가격 금지).
        #  · research/seven_live/seven_catalog_YYYYMMDD.json — 파일 이름에 날짜(옛 미니앱 파이프라인)
        #  · research/seven_live/seven_catalog.json          — PC collect_kr.py 가 매일 덮어쓰는 파일.
        #    날짜는 안에든 fetched_at('YYYY-MM-DD HH:MM:SS') 에서 읽는다.
        self.seven = {}
        self.seven_by_name = {}
        self.seven_catalog_date = None
        self.seven_ignored = []
        cands = []
        for path in sorted(glob.glob(os.path.join(RES, 'seven_live', 'seven_catalog*.json'))):
            d = _load_catalog(path)
            if d is None:
                continue
            iso, rows = d
            if iso is None:
                m = re.search(r'seven_catalog_(\d{8})', os.path.basename(path))
                if m:
                    ymd = m.group(1)
                    iso = f'{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}'
            cands.append((iso, rows))
        for iso, rows in cands:
            if iso != collected:
                if iso:
                    self.seven_ignored.append(iso)
                continue
            self.seven_catalog_date = iso
            for c in rows:
                if not isinstance(c, dict):
                    continue
                name = c.get('name') or ''
                code = c.get('itemCd') or c.get('smCd') or c.get('prdNo') or ''
                if not name or not code:
                    continue
                rec = dict(code=code, name=name, price=int(c.get('price') or 0), cls=c.get('cls'))
                self.seven[str(code)] = rec
                for alias in (c.get('itemCd'), c.get('smCd'), c.get('prdNo')):
                    if alias:
                        self.seven[str(alias)] = rec
                self.seven_by_name.setdefault(norm(name), rec)


def _row(brand, code, name, price, promo, cat, base=None):
    out = dict(b=brand, code=code, n=name, p=price, pr=promo or '', c=cat)
    if base:
        for k_src, k_dst in (('orig', 'o'), ('rate', 'r'), ('bundle', 'bu'), ('gift', 'g')):
            if base.get(k_src):
                out[k_dst] = base[k_src]
        if base.get('bundle'):
            out['bu'] = base['bundle'].replace('개 이상 구매시 개당', '개↑ 개당')
    return out


def combo_price(r):
    """조합 견적에 쓰는 재료 가격.

    GS25 '할인'의 p 는 우리동네GS 앱(픽업·배달) 할인가이고 매장 판매가와 다를 수 있다
    (2027-01-01 감사). 앱 카드와 마찬가지로 조합 총액·재료 가격도 공식 정가(o)로 계산해
    매장에서 '앱보다 비싸네'가 나오지 않게 한다.
    """
    if r.get('b') == 'GS25' and r.get('pr') == '할인' and r.get('o') and r['o'] > r['p']:
        return r['o']
    return r['p']


def resolve(today, ing, cat_of, default_brand=None):
    """재료 하나 → 표시용 레코드. 확인 안 되면 None.

    브랜드는 재료에 적힌 것 → 그 조합의 브랜드 순으로 정한다(다른 브랜드 매장 물건을
    섞지 않는다 — "한 매장에서 다 살 수 있어야 한다").
    """
    brand = ing.get('brand') or default_brand or None
    code = ing.get('code')
    name = ing.get('name') or ''
    brands = [brand] if brand else ['GS25', 'CU', '7ELEVEN']

    for b in brands:
        # 1) 그날 행사 상품 — 코드 우선, 없으면 상품명 정확 일치
        p = today.promo_by_code.get((b, code)) if code else None
        if p is None and name:
            p = today.promo_by_name.get((b, norm(name)))
        if p is not None:
            # 코드로 찾았을 때 이름이 다르면 다른 상품이다 — 쓰지 않는다
            if code and name and norm(p.get('name')) != norm(name) and norm(p.get('disp')) != norm(name):
                p = None
        if p is not None:
            cat = p.get('cat') or cat_of(p['name'])
            if b == '7ELEVEN' and code in today.seven:
                cat = seven_cat(today.seven[code].get('cls'), p['name'], cat_of)
            rec = _row(b, p['code'], p['disp'], p['price'], p['promo'], cat, p)
            rec['src'] = 'promo'
            return rec

        # 2) 카탈로그(정가) — GS25 / (같은 날 받은) 세븐
        cat = None
        if b == 'GS25':
            cat = today.gs25.get(code) if code else None
            if cat is None and name:
                cat = today.gs25_by_name.get(norm(name))
        elif b == '7ELEVEN':
            cat = today.seven.get(code) if code else None
            if cat is None and name:
                cat = today.seven_by_name.get(norm(name))
        if cat is not None:
            if code and name and norm(cat['name']) != norm(name):
                cat = None
        if cat is not None:
            if b == 'GS25':
                # GS25 문서는 자체 분류(categoryLargeName·lineNm)를 준다 — 이름 키워드 추측보다 정확하다
                import build_all
                c = build_all.gs25_cat(cat.get('f') or {}, cat['name'])
            elif b == '7ELEVEN':
                c = seven_cat(cat.get('cls'), cat['name'], cat_of)
            else:
                c = cat_of(cat['name'])
            rec = _row(b, cat['code'], cat['name'], cat['price'], '', c)
            rec['src'] = 'catalog'
            return rec
    return None


def _load_catalog(path):
    """카탈로그 파일 → (수집일 ISO 또는 None, 상품 목록). 읽을 수 없으면 None.

    두 모양을 모두 받는다: 목록 그대로([...]) · collect_kr.py 의 {'fetched_at', 'catalog'}.
    """
    try:
        d = json.load(open(path, encoding='utf-8'))
    except Exception:
        return None
    iso = None
    if isinstance(d, dict):
        fa = str(d.get('fetched_at') or '')
        if re.match(r'\d{4}-\d{2}-\d{2}', fa):
            iso = fa[:10]
        rows = d.get('catalog') or d.get('items') or []
    elif isinstance(d, list):
        rows = d
    else:
        return None
    return iso, rows


def build(products_full, sprite, collected, cat_of):
    """→ (combos, skipped). sprite: {(brand, code): (sheet, x, y)}"""
    today = Today(products_full, collected)
    if today.seven_catalog_date:
        print('세븐 카탈로그: %s (수집일과 같음 — 정가 재료 사용 가능)' % today.seven_catalog_date)
    else:
        print('세븐 카탈로그: 오늘 것 없음%s → 세븐은 행사 상품 재료만 확인된다'
              % (f" (무시: {', '.join(sorted(set(today.seven_ignored))) })" if today.seven_ignored else ''))
    lib = json.load(open(COMBOS, encoding='utf-8'))
    combos, skipped = [], []
    for c in lib.get('combos', []):
        ing_out, missing = [], []
        for ing in c.get('ing', []):
            rec = resolve(today, ing, cat_of, c.get('brand'))
            if rec is None:
                missing.append(ing.get('name') or ing.get('code') or '?')
                continue
            sp = sprite.get((rec['b'], rec['code']))
            if sp:
                rec['s'], rec['x'], rec['y'] = sp
            lb = ing.get('label')
            if lb and norm(lb) != norm(rec['n']):      # 대소문자·공백만 다른 이름은 한 줄로 끝낸다
                rec['lb'] = lb
            ing_out.append(rec)
        if missing:
            skipped.append((c['id'], missing))
            continue
        pm = sum(1 for r in ing_out if r['pr'])
        tp = sum(combo_price(r) for r in ing_out)
        combos.append(dict(id=c['id'], bn=c['brand'], nm=c['name'], ds=c['desc'], hw=c['how'],
                           src=c.get('source') or '', fr=c.get('from') or '',
                           ct=c.get('cat') or '', ing=ing_out, pm=pm, tp=tp, cnt=len(ing_out),
                           ad=c.get('added') or LEGACY_ADDED))

    # 정렬: 최신 added 조합이 최상단 → 같은 날짜 안에서는 행사 재료 많은 순 → 싼 순
    sort_combos(combos)
    return combos, skipped
