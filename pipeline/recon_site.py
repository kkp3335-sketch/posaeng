#!/usr/bin/env python3
"""배포 전 대조 — site/data.json ↔ 그날 수집한 공식 목록 (실패하면 배포하지 않는다).

무엇을 보나
  1) 누락   : 공식 목록에는 있는데 data.json 에 없는 상품
  2) 과잉   : data.json 에는 있는데 공식 목록에 없는 상품
  3) 가격차 : 같은 상품인데 가격이 다름
  4) 스프라이트: 카드가 가리키는 시트 파일이 실제로 있는지(깨진 이미지 방지)

비교 기준
  공식: GS25 research/gs25/pool_full.json(+carry.json), CU research/cu_live/collect.json,
        세븐 research/seven_live/collect.json
  앱  : site/data.json 의 products + bundles 안 상품(BUN)
  이름은 앱이 표시용으로 줄인 이름(disp)을 공식 이름에도 똑같이 적용해 맞춘다.

종료 코드
  0 일치   2 불일치(배포 중단)   1 파일 없음 등 실행 불가
"""
import collections
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
RES = os.path.join(ROOT, 'research')
SITE = os.path.join(ROOT, 'site')
sys.path.insert(0, BASE)
from build_all import disp, load_gs25, carry_gs25   # noqa: E402


def norm(s):
    return re.sub(r'\s+', '', (s or '')).replace('ML', 'ml')


def official():
    """(브랜드, 정규화 이름, 가격) 다중집합 — build_all.dedupe 와 같은 규칙으로 중복을 한 번만 센다.

    (세븐 1+1·2+1 목록에 같은 이름·가격이 두 번 오는 상품이 있어, build_all 이 하나만 남긴다.
     여기서 중복을 세면 그 차이만큼 '누락'으로 잘못 잡힌다.)
    """
    c = collections.Counter()
    gs, _ = load_gs25()
    gs += carry_gs25(gs)
    rows_by_brand = [('GS25', gs)]
    for brand, fn in (('CU', 'cu_live/collect.json'), ('7ELEVEN', 'seven_live/collect.json')):
        p = os.path.join(RES, fn)
        if not os.path.exists(p):
            continue
        d = json.load(open(p))
        rows_by_brand.append((brand, d.get('items') or []))
    for brand, rows in rows_by_brand:
        seen = set()
        for r in rows:
            name = (r.get('name') or '').strip()
            price = int(r.get('price') or 0)
            if not name or price <= 0:
                continue
            dk = (brand, re.sub(r'\s+', '', name), price)
            if dk in seen:
                continue
            seen.add(dk)
            c[(brand, norm(disp(name)), price)] += 1
    return c


def published():
    p = os.path.join(SITE, 'data.json')
    if not os.path.exists(p):
        raise SystemExit('data.json 없음 — build_site.py 를 먼저 돌린다')
    d = json.load(open(p))
    c = collections.Counter()
    for r in d.get('products') or []:
        if r.get('tk') == 'pop':
            continue          # 인기 탭은 같은 상품의 복제 카드 — 대조는 브랜드 탭 기준
        if r.get('bg'):
            continue          # 묶음 대표 카드(조건 문구)는 상품이 아니다 — 묶음 안 상품은 아래 bundles 에서 센다
        c[(r['b'], norm(r['n']), r['p'])] += 1
    for group in d.get('bundles') or []:
        for m in group:
            c[('GS25', norm(m[0]), m[1])] += 1
    return d, c


def main():
    d, pub = published()
    off = official()
    missing = off - pub
    extra = pub - off
    print(f'공식 {sum(off.values())} · 앱 {sum(pub.values())} · 누락 {sum(missing.values())} '
          f'· 과잉 {sum(extra.values())}')

    # 이름은 같고 가격만 다른 것(위 다중집합 차이를 사람이 읽을 수 있게)
    gaps = []
    for (b, n) in {(b, n) for (b, n, _p) in list(missing) + list(extra)}:
        op = sorted({p for (bb, nn, p) in off if bb == b and nn == n})
        pp = sorted({p for (bb, nn, p) in pub if bb == b and nn == n})
        if op and pp and op != pp:
            gaps.append((b, n, op, pp))

    # 스프라이트 참조 확인
    sheets = d.get('sheets', 0)
    broken = 0
    for r in (d.get('products') or []) + [x for g in (d.get('bundles') or []) for x in g]:
        if isinstance(r, dict) and 's' in r:
            if not os.path.exists(os.path.join(SITE, 'img', f"sheet_{r['s']:02d}.jpg")):
                broken += 1
    if broken:
        print(f'깨진 스프라이트 참조 {broken}건')

    out = dict(version=d.get('version'), collected=d.get('collected'),
               official=sum(off.values()), published=sum(pub.values()),
               missing=[list(k) for k in missing.elements()][:200],
               extra=[list(k) for k in extra.elements()][:200],
               price_gaps=[list(g) for g in gaps][:200],
               broken_sprites=broken)
    os.makedirs(os.path.join(RES, 'recon'), exist_ok=True)
    stamp = __import__('time').strftime('%Y%m%d-%H%M')
    path = os.path.join(RES, 'recon', f'recon-{stamp}.json')
    json.dump(out, open(path, 'w'), ensure_ascii=False, indent=1)
    print('결과', os.path.relpath(path, ROOT))

    if missing:
        print('누락 예:', [list(k) for k in missing.elements()][:8])
    if extra:
        print('과잉 예:', [list(k) for k in extra.elements()][:8])
    if gaps:
        print('가격차 예:', gaps[:8])
    if missing or extra or gaps or broken:
        return 2
    print('전부 일치 — 배포 가능')
    return 0


if __name__ == '__main__':
    sys.exit(main())
