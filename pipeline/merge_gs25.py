#!/usr/bin/env python3
"""GS25 수집분 병합 → research/gs25/pool_full.json (build_all.py 가 읽는 파일)

입력(있으면 전부 합친다)
  research/gs25/pool_live.json   collect_gs25.py 15개 검색어 재수집분(인기 탭 랭킹 포함)
  research/gs25/verified.json    sweep_gs25.py 상품코드 개별 조회분
  research/gs25/discovered.json  discover_gs25.py 검색어 훑기분
출력
  research/gs25/pool_full.json   {코드: {"f": 상품필드, "queries": [...], "colls": ["woodel_gs"]}}

우선순위: 먼저 들어온 소스의 문서를 남긴다(pool_live → verified → discovered).
queries 는 합집합이라 '인기' 랭킹 정보가 보존된다.
"""
import json, os

BASE = os.path.dirname(os.path.abspath(__file__))
GS = os.path.normpath(os.path.join(BASE, '..', 'research', 'gs25'))
SOURCES = ('pool_live.json', 'discovered.json', 'carried.json')   # verified 는 최초 1회 카탈로그 훑기용


def main():
    import shutil
    prev = os.path.join(GS, 'pool_full.json')
    if os.path.exists(prev):
        shutil.copy(prev, os.path.join(GS, 'pool_full.prev.json'))
    merged = {}
    counts = {}
    for fn in SOURCES:
        p = os.path.join(GS, fn)
        if not os.path.exists(p):
            counts[fn] = 0
            continue
        d = json.load(open(p))
        counts[fn] = len(d)
        for code, rec in d.items():
            f = rec.get('f')
            if not f:
                continue
            colls = rec.get('colls') or ['woodel_gs']
            if not any('woodel_gs' in c for c in colls):
                continue
            cur = merged.setdefault(str(code), {'f': f, 'queries': [], 'colls': ['woodel_gs']})
            for q in rec.get('queries') or []:
                if q not in cur['queries']:
                    cur['queries'].append(q)

    def promo(f):
        b = int(float(f.get('prmByQty') or 0))
        g = int(float(f.get('prmGtQty') or 0))
        cond = (f.get('discountConditionContent') or '').strip()
        if (f.get('itemName') or '').startswith('[번들]'):
            return None
        if g > 0:
            return f'{b}+{g}'
        if b > 1 and cond:
            return '묶음'
        if float(f.get('discountRate') or 0) > 0 and int(float(f.get('discountPrice') or 0)) > 0:
            return '할인'
        return None

    import collections
    c = collections.Counter(promo(v['f']) for v in merged.values())
    out = os.path.join(GS, 'pool_full.json')
    json.dump(merged, open(out, 'w'), ensure_ascii=False)
    print('소스', counts)
    print(f'병합 {len(merged)}건 → {out}')
    print('행사', sum(v for k, v in c.items() if k), dict(c.most_common()))


if __name__ == '__main__':
    main()
