#!/usr/bin/env python3
"""GS25 검색어 훑기 — 카탈로그에 있으나 아직 못 본 상품을 찾는다 (2026-12-12).

totalSearch 상위 50건 상한 때문에 한 검색어로 다 볼 수는 없지만, 검색어를 잘게
쪼개면 서로 다른 상위 50건이 쌓인다. 이 스크립트는 검색어 목록을 받아 돌면서
woodel_gs/woodel_gs_pick 문서를 research/gs25/discovered.json 에 모으고,
'이미 아는 코드(pool_live ∪ verified)'에 없는 새 코드 수를 센다.

usage:
  python3 discover_gs25.py --list category        # 기본 카테고리·브랜드 목록
  python3 discover_gs25.py --words "가,나,다"     # 직접 지정(쉼표)
  python3 discover_gs25.py --syllables 200        # 아는 상품명에서 흔한 글자 200개
"""
import json, os, sys, time, urllib.request, collections

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.normpath(os.path.join(BASE, '..', 'research'))
GS = os.path.join(RES, 'gs25')
URL = 'https://b2c-apigw.woodongs.com/search/v3/totalSearch'
OUT = os.path.join(GS, 'discovered.json')
STATE = os.path.join(GS, 'discover_state.json')

CATEGORIES = """
라면 컵라면 봉지라면 사발면 큰사발 용기면 짬뽕 우동 쌀국수 파스타 스파게티
김밥 삼각김밥 주먹밥 도시락 덮밥 볶음밥 죽 컵밥 핫도그 샌드위치 햄버거 버거
만두 냉동만두 찐만두 군만두 떡볶이 치킨 통닭 닭강정 치즈스틱 핫바 소시지 햄
피자 파스타 스테이크 함박 떡 꼬치 어묵 오뎅 찌개 국탕 미역국 육개장 곰탕 설렁탕
샐러드 닭가슴살 두부 계란 삶은계란 김 스팸 참치 통조림 반찬 김치 장조림
과자 스낵 감자칩 포테토칩 프링글스 칩 쿠키 크래커 비스킷 빼빼로 초콜릿 젤리 캔디
껌 츄잉껌 마쉬멜로우 양갱 푸딩 카스테라 마들렌 도넛 와플 파이 케이크 호빵 찐빵
빵 식빵 베이글 크로와상 소보로
아이스크림 빙수 아이스바 바 콘 아이스크림케이크 파인트 튜브 젤라또
음료 탄산 콜라 사이다 환타 스프라이트 펩시 주스 오렌지주스 포도주스 토마토주스
이온음료 스포츠음료 에너지드링크 커피 캔커피 컵커피 아메리카노 라떼 카푸치노
차 녹차 홍차 보리차 옥수수수염차 헛개차 유자차 생수 미네랄워터 두유 우유
요구르트 요거트 발효유 치즈 버터 크림
맥주 소주 와인 하이볼 막걸리 사케 위스키 논알콜 무알콜
생활용품 세제 세탁세제 섬유유연제 주방세제 샴푸 린스 치약 칫솔 비누 바디워시
핸드워시 마스크 물티슈 화장지 휴지 기저귀 생리대 면도기 밴드 상비약 영양제
비타민 유산균 홍삼 건전지 배터리 우산 라이터
디저트 아이스 디저트 컵빙수 마카롱 타르트 스무디
안주 야식 술안주 마른안주 육포 쥐포 오징어땅콩
프로틴 단백질 단백질바 그래놀라 시리얼
신상품 신제품 NEW 행사 1+1 2+1 3+1 덤증정 증정 할인 특가 균일가 초특가
GSPay 팝할인 다다익선 묶음할인 콤보 세트 기획
유어스 유어스) 프라이스 리얼프라이스 혜자 든든 간편식품 즉석식품
농심 롯데 오뚜기 삼양 빙그레 해태 크라운 오리온 삼립 SPC 파리바게뜨 뚜레쥬르
동원 CJ제일제당 풀무원 대상 청정원 매일 남양 서울우유 hy 한국야쿠르트
코카콜라 펩시 칠성 동아오츠카 광동 제주개발공사 롯데칠성 웅진 동서
몬스터 핫식스 레드불 박카스 비타500 컨디션
롯데아사히 오비 하이트 하이트진로 무학 보해 금복주
먼작귀 춘식이 짱구 뽀로로 산리오 카카오프렌즈 디즈니
맥심 칸타타 조지아 레쓰비 티오피 바리스타 루카스나인
아이시스 삼다수 백산수 제주용암수
"""


def ask(q):
    req = urllib.request.Request(URL, data=json.dumps({'query': q}).encode(),
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def known_codes():
    k = set()
    for fn in ('pool_live.json', 'pool.json'):
        p = os.path.join(GS, fn)
        if os.path.exists(p):
            k |= set(json.load(open(p)))
    for fn in ('verified.json',):
        p = os.path.join(GS, fn)
        if os.path.exists(p):
            k |= set(json.load(open(p)))
    return k


def syllables(n, minc=2):
    """아는 GS25 상품명에서 두 글자 이상 나오는 한글 음절 빈도 상위 n개."""
    names = []
    for fn in ('pool_live.json', 'pool.json', 'verified.json'):
        p = os.path.join(GS, fn)
        if not os.path.exists(p):
            continue
        d = json.load(open(p))
        for v in d.values():
            f = v.get('f') if isinstance(v, dict) else None
            if f and f.get('itemName'):
                names.append(f['itemName'])
    c = collections.Counter()
    for nm in names:
        for ch in set(nm):
            if '가' <= ch <= '힣':
                c[ch] += 1
    return [ch for ch, k in c.most_common(n) if k >= minc]


def main():
    st = json.load(open(STATE)) if os.path.exists(STATE) else {'done': []}
    done = set() if '--fresh' in sys.argv else set(st['done'])   # --fresh: 오늘 다시 전부 훑는다
    disc = json.load(open(OUT)) if os.path.exists(OUT) else {}
    if '--words' in sys.argv:
        qs = [w.strip() for w in sys.argv[sys.argv.index('--words') + 1].split(',') if w.strip()]
    elif '--syllables' in sys.argv:
        n = int(sys.argv[sys.argv.index('--syllables') + 1])
        mc = int(sys.argv[sys.argv.index('--min-count') + 1]) if '--min-count' in sys.argv else 2
        qs = syllables(n, mc)
    elif '--promo-matrix' in sys.argv:
        # 행사어 × 카테고리어 — '1+1 과자' 처럼 좁히면 상위 50건이 서로 다른 상품으로 갈린다
        # (2026-12-12 확인: '1+1' 50건 중 '1+1 과자'가 49건을 새로 준다).
        words = CATEGORIES.split()
        qs = [f'{p} {w}' for p in ('1+1', '2+1', '3+1') for w in words]
    elif '--promo-syllables' in sys.argv:
        n = int(sys.argv[sys.argv.index('--promo-syllables') + 1])
        qs = [f'{p} {w}' for p in ('1+1', '2+1') for w in syllables(n)]
    elif '--promo-words' in sys.argv:
        words = sys.argv[sys.argv.index('--promo-words') + 1].split(',')
        qs = [f'{p} {w}' for p in ('1+1', '2+1', '3+1') for w in words if w.strip()]
    else:
        qs = CATEGORIES.split()
    qs = [q for q in dict.fromkeys(qs) if q not in done]
    budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else 240
    t0 = time.time()
    print(f'검색어 {len(qs)}개 · 이미 아는 코드 {len(known_codes())} · 저장된 발견 {len(disc)}', flush=True)

    for i, q in enumerate(qs):
        if time.time() - t0 > budget:
            print(f'예산 종료 {i}/{len(qs)}', flush=True)
            break
        try:
            d = ask(q)
        except Exception as e:
            print('  실패', q, e, flush=True)
            time.sleep(3)
            continue
        new = 0
        for c in d['SearchQueryResult']['Collection']:
            if c['CollectionId'] not in ('woodel_gs', 'woodel_gs_pick'):
                continue
            for x in c['Documentset'].get('Document') or []:
                f = x['field']
                code = f.get('itemCode')
                if not code:
                    continue
                rec = disc.setdefault(code, {'f': f, 'queries': []})
                if q not in rec['queries']:
                    rec['queries'].append(q)
        done.add(q)
        if (i + 1) % 20 == 0:
            json.dump(disc, open(OUT, 'w'), ensure_ascii=False)
            json.dump({'done': sorted(done)}, open(STATE, 'w'))
            kn = known_codes()
            print(f'  {i + 1}/{len(qs)} · 발견 {len(disc)} · 아는 코드 밖 {len(set(disc) - kn)}', flush=True)
        time.sleep(1.1)

    json.dump(disc, open(OUT, 'w'), ensure_ascii=False)
    json.dump({'done': sorted(done)}, open(STATE, 'w'))
    kn = known_codes()
    print(f'끝 · 발견 {len(disc)} · 아는 코드 밖 {len(set(disc) - kn)}', flush=True)


if __name__ == '__main__':
    main()
