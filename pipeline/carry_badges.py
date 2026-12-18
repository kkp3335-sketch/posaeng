#!/usr/bin/env python3
"""어제 행사였던 상품의 배지를 오늘 다시 확인한다 (2026-12-12).

discover_gs25.py 의 검색어 훑기는 '지금 행사 중'인 상품을 검색어에 걸리는 대로 모은다.
그래서 행사가 끝난 상품은 자연히 빠지지만, 반대로 우리 검색어 목록(282개)에 걸리지 않는
상품은 아직 행사 중인데도 빠질 수 있다(2026-12-12 확인: 코드 개별 조회로만 잡힌 1+1/2+1 이 20여 건).

그래서 어제 pool_full.json 의 행사 상품 중 오늘 discovered.json 에 없는 코드만 골라
상품코드로 하나씩 다시 조회하고, **오늘도 배지가 있는 것만** carried.json 에 남긴다.
배지가 사라졌으면 행사 종료로 보고 버린다.

usage: python3 carry_badges.py [--budget 초]
"""
import json, os, sys, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
GS = os.path.normpath(os.path.join(BASE, '..', 'research', 'gs25'))
URL = 'https://b2c-apigw.woodongs.com/search/v3/totalSearch'
PREV = os.path.join(GS, 'pool_full.json')
OUT = os.path.join(GS, 'carried.json')


def badge(f):
    if (f.get('itemName') or '').startswith('[번들]'):
        return None
    b = int(float(f.get('prmByQty') or 0))
    g = int(float(f.get('prmGtQty') or 0))
    cond = (f.get('discountConditionContent') or '').strip()
    if g > 0:
        return f'{b}+{g}'
    if b > 1 and cond:
        return '묶음'
    if float(f.get('discountRate') or 0) > 0 and int(float(f.get('discountPrice') or 0)) > 0:
        return '할인'
    return None


def ask(code):
    req = urllib.request.Request(URL, data=json.dumps({'query': code}).encode(),
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main():
    budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else 240
    t0 = time.time()
    # 첫 실행(어제 병합본이 아직 없을 때)에는 재확인할 '어제 행사'가 없으므로 빈 값으로 시작한다
    prev = json.load(open(PREV)) if os.path.exists(PREV) else {}
    disc = json.load(open(os.path.join(GS, 'discovered.json')))
    pl = json.load(open(os.path.join(GS, 'pool_live.json')))
    today = set(disc) | set(pl)

    cand = [c for c, v in prev.items() if v.get('f') and badge(v['f']) and c not in today]
    print(f'어제 행사 {sum(1 for v in prev.values() if v.get("f") and badge(v["f"]))} · '
          f'오늘 검색에 없음 {len(cand)}', flush=True)

    out = {}
    for i, code in enumerate(cand):
        if time.time() - t0 > budget:
            print(f'예산 종료 {i}/{len(cand)} — 남은 코드는 다음 실행에서', flush=True)
            break
        try:
            d = ask(code)
        except Exception as e:
            print('  실패', code, e, flush=True)
            time.sleep(3)
            continue
        hit = None
        for c in d['SearchQueryResult']['Collection']:
            if c['CollectionId'] not in ('woodel_gs', 'woodel_gs_pick'):
                continue
            for x in c['Documentset'].get('Document') or []:
                if str(x['field'].get('itemCode')) == str(code):
                    hit = x['field']
        if hit and badge(hit):
            out[code] = {'f': hit, 'queries': ['carry'], 'colls': ['woodel_gs']}
        time.sleep(1.0)

    json.dump(out, open(OUT, 'w'), ensure_ascii=False)
    print(f'유지 {len(out)}건 → {OUT}', flush=True)


if __name__ == '__main__':
    main()
