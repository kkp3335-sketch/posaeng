#!/usr/bin/env python3
"""GS25(우리동네GS) 앱 검색 API 수집기 — 셸에서 바로 돈다(미국 IP에서도 200).

  python3 collect_gs25.py                 # research/gs25/pool.json 덮어쓰기
  python3 collect_gs25.py --out x.json    # 다른 파일로 저장(비교/테스트용)

검색어마다 POST https://b2c-apigw.woodongs.com/search/v3/totalSearch {"query": q}
응답의 Collection 안에서 상품 문서(itemCode 있음)만 모아 pool 을 만든다.

pool 구조 (build_full.py 가 읽는 형식 그대로)
  { "<itemCode>": {"f": <상품 필드 원본>, "queries": [...검색어], "colls": [...컬렉션]} }

주의
- 'woodel_gs' = GS25 매장 상품, 'woodel_mart' = GS더프레시(마트) 상품, 'offlineItem' = 오프라인 전용.
  build_full.py 는 셋을 구분하지 않고 모두 GS25 로 넣는다. 그래서 colls 를 함께 저장해 두고
  검증 단계에서 mart/offline 출신을 따로 볼 수 있게 한다.
- 상품 문서에는 행사 시작/종료일(eventBeginDttm/eventEndDttm)이 없다. 그 필드는 응답의
  'event' 컬렉션(행사 공지 문서)에만 있고, 2026-12-12 확인 시점에는 GS더프레시 1+1 공지
  1건(20261209~20261215)뿐이었다. 즉 GS25 상품별 기간은 앱 API로도 얻을 수 없다.
- 요청 사이 1.2초 간격, 검색어 15개 고정. 429/403 이 나오면 즉시 중단하고 그 사실을 출력한다.
"""
import json, os, sys, time, urllib.request, urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.normpath(os.path.join(BASE, '..', 'research', 'gs25'))
URL = 'https://b2c-apigw.woodongs.com/search/v3/totalSearch'
QUERIES = ['1+1', '2+1', '3+1', '할인', '인기', '간편식', '과자', '라면', '맥주',
           '아이스크림', '안주', '유제품', '음료', '커피', 'NEW']
PRODUCT_COLLS = ('woodel_gs', 'woodel_gs_pick')   # GS25 매장 상품만. woodel_mart/offlineItem 은 GS더프레시·오프라인 전용이라 제외.
PER_QUERY = 50          # 검색어당 상위 50건만 (원래 수집과 같은 범위 — 페이지 분량을 유지한다)


def ask(query):
    req = urllib.request.Request(
        URL, data=json.dumps({'query': query}).encode(),
        headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main():
    out_path = os.path.join(RES, 'pool.json')
    args = sys.argv[1:]
    if '--out' in args:
        out_path = args[args.index('--out') + 1]
    per_query = int(args[args.index('--per-query') + 1]) if '--per-query' in args else PER_QUERY

    pool = {}
    events = []
    for i, q in enumerate(QUERIES):
        d = ask(q)
        taken = 0
        for c in d['SearchQueryResult']['Collection']:
            cid = c['CollectionId']
            docs = c['Documentset'].get('Document') or []
            if cid == 'event':
                for doc in docs:
                    f = doc['field']
                    events.append({'eventName': f.get('eventName'), 'begin': f.get('eventBeginDttm'),
                                   'end': f.get('eventEndDttm'), 'brand': f.get('brandDivisionCode')})
                continue
            if cid not in PRODUCT_COLLS:
                continue
            for doc in docs:
                if taken >= per_query:
                    break
                f = doc['field']
                code = f.get('itemCode')
                if not code:
                    continue
                taken += 1
                rec = pool.setdefault(code, {'f': f, 'queries': [], 'colls': []})
                if q not in rec['queries']:
                    rec['queries'].append(q)
                if cid not in rec['colls']:
                    rec['colls'].append(cid)
        print(f'{q}: 누적 {len(pool)}', flush=True)
        time.sleep(1.2)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(pool, open(out_path, 'w'), ensure_ascii=False)
    ev_path = os.path.join(os.path.dirname(out_path), 'events.json')
    json.dump(events, open(ev_path, 'w'), ensure_ascii=False, indent=1)
    print(f'저장 {out_path} · 상품 {len(pool)} · 행사 공지 {len(events)}')
    for e in events:
        print('  행사:', e['eventName'], e['begin'], '~', e['end'])


if __name__ == '__main__':
    main()
