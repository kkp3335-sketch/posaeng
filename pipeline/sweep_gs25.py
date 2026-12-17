#!/usr/bin/env python3
"""GS25 전 카탈로그 코드 훑기 (2026-12-12) — 검색어 상위 50건 상한 우회용.

totalSearch 는 검색어당 컬렉션별 50건만 준다. 그래서 이름/카테고리 검색만으로는
카탈로그 전체를 볼 수 없다. 대신 상품 코드로 하나씩 조회하면 그 상품 문서가
정확히 돌아온다(응답 1건당 15~30만 바이트). 코드 목록은 다음의 합집합:

  research/gs25/pool_live.json      오늘 재수집분
  research/gs25/pool.json           12/11 수집분
  research/gs25/carry.json          되살린 상품
  proto-data/products_full*.json    직전 두 빌드의 GS25 행
  research/gs25/web/si0.xml         product.woodongs.com 상품사이트맵(526코드, 내부코드 2700…포함)

각 코드 응답에서 woodel_gs/woodel_gs_pick 문서 중 itemCode 가 일치하는 것만 남긴다.
promo 는 문서의 prmByQty/prmGtQty 로 정한다(1/1→1+1, 2/1→2+1, 3/1→3+1, 3/2→3+2,
n/0 + discountConditionContent→수량할인, 1/0 [번들]은 상품 자체라 제외).

usage: python3 sweep_gs25.py [--budget 초]   # 시간 예산만큼 돌고 저장하고 끝난다(재개 가능)
"""
import json, os, re, sys, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.normpath(os.path.join(BASE, '..', 'research'))
GS = os.path.join(RES, 'gs25')
URL = 'https://b2c-apigw.woodongs.com/search/v3/totalSearch'
OUT = os.path.join(GS, 'verified.json')          # 코드 → 상품 필드(원본 field 그대로 축약 저장)
STATE = os.path.join(GS, 'sweep_state.json')


def ask(query):
    req = urllib.request.Request(URL, data=json.dumps({'query': query}).encode(),
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def product_colls(d):
    for c in d['SearchQueryResult']['Collection']:
        if c['CollectionId'] in ('woodel_gs', 'woodel_gs_pick'):
            yield c['CollectionId'], c['Documentset'].get('Document') or []


def find_code(d, code):
    """정확히 그 코드의 문서만. 없으면 None."""
    best = None
    for cid, docs in product_colls(d):
        for x in docs:
            f = x['field']
            if str(f.get('itemCode')) == str(code):
                if best is None or cid == 'woodel_gs':
                    best = (cid, f)
    return best


def candidates():
    codes = {}
    def add(c, src):
        if c and re.fullmatch(r'\d{8,14}', str(c)):
            codes.setdefault(str(c), set()).add(src)
    for fn in ('pool.json', 'pool_live.json'):
        p = os.path.join(GS, fn)
        if os.path.exists(p):
            for k in json.load(open(p)):
                add(k, fn)
    for p in json.load(open(os.path.join(GS, 'carry.json'))):
        add(p.get('code'), 'carry')
    for fn in ('products_full.json', 'products_full.prev.json'):
        p = os.path.join(BASE, fn)
        if os.path.exists(p):
            try:
                for r in json.load(open(p))['products']:
                    if r['brand'] == 'GS25':
                        add(r.get('code'), fn)
            except Exception:
                pass
    sm = os.path.join(GS, 'web', 'si0.xml')
    if os.path.exists(sm):
        for c in re.findall(r'/item/gs25/(\d+)', open(sm).read()):
            add(c, 'sitemap')
    return codes


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {'done': [], 'cursor': 0}


def main():
    budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else 240
    t0 = time.time()
    verified = json.load(open(OUT)) if os.path.exists(OUT) else {}
    st = load_state()
    done = set(st['done'])

    pool_live = json.load(open(os.path.join(GS, 'pool_live.json')))
    have = {c for c, v in pool_live.items() if any('woodel_gs' in x for x in v['colls'])}

    cand = candidates()
    todo = [c for c in sorted(cand) if c not in have and c not in done]
    print(f'후보 {len(cand)} · 오늘 풀에 있음 {len(have)} · 남은 조회 {len(todo)} · 이미 확인 {len(verified)}', flush=True)

    n_new = 0
    for i, code in enumerate(todo):
        if time.time() - t0 > budget:
            print(f'예산 종료 · {i}/{len(todo)} 처리', flush=True)
            break
        try:
            d = ask(code)
        except Exception as e:
            print('  실패', code, e, flush=True)
            time.sleep(3)
            continue
        hit = find_code(d, code)
        if hit:
            cid, f = hit
            verified[code] = {
                'f': f, 'colls': [cid], 'queries': ['code'],
            }
            n_new += 1
        else:
            verified[code] = {'f': None}      # 카탈로그에 없음(삭제·코드변경)
        done.add(code)
        if (i + 1) % 25 == 0:
            json.dump(verified, open(OUT, 'w'), ensure_ascii=False)
            json.dump({'done': sorted(done)}, open(STATE, 'w'))
            print(f'  {i + 1}/{len(todo)} · 매칭 {n_new} · 저장', flush=True)
        time.sleep(1.1)

    json.dump(verified, open(OUT, 'w'), ensure_ascii=False)
    json.dump({'done': sorted(done)}, open(STATE, 'w'))
    hit = [v for v in verified.values() if v['f']]
    miss = len(verified) - len(hit)
    print(f'끝 · 확인 {len(verified)} (매칭 {len(hit)} · 없음 {miss}) · 이번 신규 {n_new}', flush=True)


if __name__ == '__main__':
    main()
