#!/usr/bin/env python3
"""전체 목록 빌더 — 3사 행사 상품을 '있는 대로 전부' 모아 products_full.json 을 만든다.

입력
  research/gs25/pool_live.json      GS25 앱 API 재수집분(collect_gs25.py 산출)
  research/cu_live/*.pdf            CU 이벤트 목록을 브라우저로 인쇄한 PDF (c23=1+1, c24=2+1)
  research/seven_live/*.pdf         세븐일레븐 목록 인쇄 PDF (t1=1+1, t2=2+1, t4=할인, t3=증정, t8=신상)
  img_src/                          상품 사진 (없으면 PDF에서 잘라 저장)

출력
  products_full.json                build_page.py 가 읽는 형식

사진
  - GS25: image.woodongs.com 에서 내려받아 img_src/gs25_live_XXXX.jpg 로 저장(셸에서 접근 가능)
  - CU·세븐: PDF에 박힌 상품 사진을 잘라 img_src/ 에 저장(호스트가 셸에서 막혀 있어 PDF 우회)
"""
import glob, json, os, re, sys, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.normpath(os.path.join(BASE, '..', 'research'))
SRC = os.path.normpath(os.path.join(BASE, '..', 'img_src'))
sys.path.insert(0, BASE)
from name_twin import TwinIndex, VolumeGuard          # noqa: E402  표기만 다른 같은 상품 잇기

COLLECTED = '2026-12-11'
_meta = os.path.join(RES, 'collect.json')
if os.path.exists(_meta):
    COLLECTED = json.load(open(_meta)).get('collected', COLLECTED)

# ─────────────────────────── 카테고리 ───────────────────────────
DRINK_KW = ['콜라', '사이다', '스프라이트', '펩시', '에이드', '주스', '차', '커피', '라떼', '드링크', '이온',
            '파워에이드', '게토레이', '비타500', '몬스터', '핫식스', '레드불', '쿨피스', '아이스티', '헛개',
            '컨디션', '상쾌환', '맥심', '칸타타', '티오피', '조지아', '레쓰비', '아메리카노', '스무디', '코코아',
            '생수', '백산수', '아이시스', '삼다수', '탄산', '링티', '미에로', '옥수수수염', '결명자', '보리',
            '웰치', '콤부차', '티젠', '바나바나', '디카페인', '쉐이크', '누룽지', '코카', '파워오투', '야채',
            '비락', '허쉬', '칠성', '오렌지', '포도', '두유', '생차', '애사비', '레모나', '분다버그', '콜드']
SNACK_KW = ['과자', '칩', '쿠키', '빼빼로', '오레오', '젤리', '캔디', '츄', '말랑', '샌드', '케이크', '오란다',
            '카스테라', '도넛', '크래커', '로아커', '누네띠네', '콘', '땅콩', '아몬드', '초코바', '가나', '맛밤',
            '호빵', '빵', '마들렌', '와플', '파이', '스틱', '포테토', '새우깡', '양갱', '젤', '푸딩', '팝콘',
            '나쵸', '육포', '쥐포', '수수깡', '요거바', '소르베', '크럼블']
MEAL_KW = ['라면', '컵면', '사발', '김밥', '삼각', '도시락', '죽', '햇반', '밥', '만두', '핫도그', '피자',
           '떡볶이', '우동', '스파게티', '파스타', '후랑크', '소시지', '핫바', '맥스봉', '치킨', '갈비탕',
           '미역국', '찌개', '육개장', '곰탕', '샐러드', '닭가슴살', '치즈스틱', '크래미', '킬바사', '오뎅',
           '어묵', '국물', '탕', '덮밥', '볶음', '튀김', '감자', '옥수수', '스팸', '햄', '두부', '계란',
           '김치', '장조림', '불고기', '떡갈비', '참치', '고추장', '고구마', '꼬치', '샌드위치', '스테이크',
           '하가우', '바오', '딤섬', '관자', '삼계탕', '설렁탕', '국', '김', '콩나물', '떠먹는', '그릭',
           '요거트', '요구르트', '푸딩', '치즈', '우유', '크림']
LIFE_KW = ['칫솔', '치약', '샴푸', '린스', '세제', '세탁', '유연제', '핸드워시', '페브리즈', '생리대', '라이너',
           '탐폰', '면도', '콘돔', '마스크', 'KF94', '물티슈', '클렌징', '바디워시', '염색', '왁스', '스프레이',
           '선크림', '선스크린', '썬스크린', '썬크림', '로션', '휴지', '키친', '섬유', '텀블러', '구강', '가그린',
           '밴드', '비누', '샤워', '헤어', '에센스', '세럼', '폼', '핸드크림', '립', '면봉', '속눈썹', '팬티',
           '기저귀', '롤', '티슈', '섬유유연제', '주방세제', '캡슐', '시트', '세정', '구미', '비타민', '영양제',
           '홍삼', '유산균', '오메가', '루테인', '젤리']
ALCOHOL_KW = ['맥주', '소주', '와인', '하이볼', '사케', '위스키', '아사히', '카스', '테라', '하이트', '클라우드',
              '버드와이저', '삿포로', '막걸리', '청주', '리큐르', '스파클링와인', '여울', '오리온맥주', '쇼쿠사이']


def cat_of(name):
    for kw in ALCOHOL_KW:
        if kw in name:
            return '주류'
    for kw in ['아이스', '빙수', '빙과', '나뚜루', '빠삐코', '구구콘', '비비빅', '쌍쌍바', '돼지바', '스크류바',
               '와샤베트', '찰떡', '빵빠레', '끌레도르', '쿠앤크바', '더위사냥', '붕어싸만코', '바밤바', '누가바',
               '요맘때', '탱크보이', '폴라포', '뽕따', '아이스볼', '설레임', '월드콘', '투게더', '메로나', '죠스바',
               '수박바', '알포', '아맛나', '하겐', '파인트', '미니컵', '소프트콘', '선데이', '아이스크림', '스키피']:
        if kw in name:
            return '아이스크림'
    for kw in LIFE_KW:
        if kw in name:
            return '생활용품'
    for kw in MEAL_KW:
        if kw in name:
            return '간편식'
    for kw in SNACK_KW:
        if kw in name:
            return '과자'
    for kw in DRINK_KW:
        if kw in name:
            return '음료'
    return '기타'


def disp(n):
    s = re.sub(r'^[A-Za-z가-힣0-9&]{1,8}\)\s*', '', n)
    s = re.sub(r'\((?:2[0-9])년\)\s*$', '', s)
    s = re.sub(r'(?<=[가-힣])P(?=\d)', '', s)
    s = re.sub(r'(?<=\d)P(?=\d)', '', s)
    s = re.sub(r'(?<=[가-힣])PET(?=\s?\d)', '', s)
    s = re.sub(r'([가-힣A-Za-z])(\d)', r'\1 \2', s)
    s = re.sub(r'\)(?=\d)', ') ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s.replace('ML', 'ml').replace('G) ', 'g ')


def unit_for(price, promo, bundle=None):
    if promo == '1+1':
        return round(price / 2)
    if promo == '2+1':
        return round(price * 2 / 3)      # 3개를 2개 값에 — 개당 2p/3 (2027-01-01 수정: 예전 p/3 은 오류)
    if promo == '3+1':
        return round(price * 3 / 4)      # 4개를 3개 값에 — 개당 3p/4 (2027-01-01 수정: 예전 p/4 은 오류)
    return None


# ─────────────────────────── GS25 ───────────────────────────
def gs25_promo(f):
    """GS25 상품 문서의 prmByQty/prmGtQty 가 곧 공식 배지다(2026-12-12 실측).

    prmByQty/prmGtQty = 사는 수/더 주는 수 → 1/1 '1+1', 2/1 '2+1', 3/1 '3+1', 3/2 '3+2',
    2/2 '2+2', 9/3 '9+3'. product.woodongs.com 상품 페이지의 ItemBadgeList 와 일치 확인
    (8801045662305 '가격할인', 2800100442483 '묶음할인', 8809856281012 '9+3', 8806002010861 '2+2').
    더 주는 수가 0이고 사는 수가 2 이상이면 'N개 이상 구매시 개당 X원' 수량할인 → '묶음',
    할인율(discountRate)만 있으면 '할인'. [번들] 상품(1/0)은 행사가 아니라 상품 자체라 제외한다.
    """
    b = int(float(f.get('prmByQty') or 0))
    g = int(float(f.get('prmGtQty') or 0))
    cond = (f.get('discountConditionContent') or '').strip()
    if (f.get('itemName') or '').startswith('[번들]'):
        return None, '', None       # 여러 개 묶음 상품 그 자체 — 행사 배지가 아니다
    if g > 0:
        return f'{b}+{g}', '', None
    if b > 1 and cond:
        return '묶음', cond, None
    rate = float(f.get('discountRate') or 0)
    if rate > 0 and int(float(f.get('discountPrice') or 0)) > 0:
        return '할인', '', round(rate)
    return None, '', None


def gs25_cat(f, name):
    """GS25 문서는 자체 분류(categoryLargeName·lineNm)를 준다 — 이름 키워드 추측보다 정확하다."""
    lg = (f.get('categoryLargeName') or '').strip()
    ln = f.get('lineNm') or ''
    m = {'음료': '음료', '유제품': '유제품', '빙과류': '아이스크림', '과자': '과자',
         '간편식품': '간편식', '냉장식품': '간편식', 'FreshFood': '간편식',
         '주류': '주류', '일상용품': '생활용품', '헬스': '생활용품', '뷰티': '생활용품'}
    if lg == '일반식품':
        if any(k in ln for k in ('즉석', '면류', '통조림', '조미료')):
            return '간편식'
        if '커피' in ln or '차' in ln:
            return '음료'
        return '기타'
    return m.get(lg) or cat_of(name)


def load_gs25():
    """pool_full.json(코드 훑기 + 검색어 훑기 합본) → GS25 행.

    totalSearch 는 검색어당 50건 상한이라 '1+1' 50건만으로는 행사 상품의 4분의 1도 못 본다.
    2026-12-12: 행사어×카테고리어 검색(discover_gs25.py) + 상품코드 개별 조회(sweep_gs25.py)로
    2,007건까지 확보 → pool_full.json. 없으면 옛 pool_live.json 으로 떨어진다.
    """
    path = os.path.join(RES, 'gs25', 'pool_full.json')
    if not os.path.exists(path):
        path = os.path.join(RES, 'gs25', 'pool_live.json')
    if not os.path.exists(path):
        return [], []
    pool = json.load(open(path))
    rows, pop = [], []
    for code, v in pool.items():
        if not any('woodel_gs' in c for c in v.get('colls', [])):
            continue
        f = v['f']
        qs = set(v['queries'])
        promo, bundle, rate = gs25_promo(f)
        is_pop = '인기' in qs
        if not promo and not is_pop:
            continue
        name = f.get('itemName') or ''
        price = int(float(f.get('sellPrice') or 0))
        orig = None
        if promo == '할인':
            dp = int(float(f.get('discountPrice') or 0))
            if dp and dp < price:
                orig, price = price, dp
        rows.append(dict(brand='GS25', code=code, name=name, price=price, promo=promo or '인기',
                         orig=orig, rate=rate,
                         img=os.path.basename(f.get('itemImageUrl') or ''),
                         imgurl=f.get('itemImageUrl') or '', cat=gs25_cat(f, name),
                         bundle=bundle, isNew=False, likes=None,
                         rank=float(f.get('rankingScore') or 0) if is_pop else None))
    return rows, []


# ─────────────────────────── CU · 세븐 (PDF) ───────────────────────────
def carry_gs25(gs):
    """GS25는 검색어 15개의 **상위 50건**만 받으므로, 오늘 결과에 없는 상품이 사라진 것이
    아니라 순위에서 밀린 것일 수 있다(2026-12-12 확인: '롯데)핫식스250ML' 은 이름 검색으로
    여전히 나온다). carry_gs25.py 가 그런 상품을 이름으로 다시 조회해 남긴 carry.json 을
    목록에 합친다 — 런북 §5 '범위 밖은 기록만' 규칙."""
    path = os.path.join(RES, 'gs25', 'carry.json')
    if not os.path.exists(path):
        return []
    try:
        old = json.load(open(path))
    except Exception:
        return []
    have = {re.sub(r'\s+', '', r['name']) for r in gs}
    out = []
    for p in old:
        k = re.sub(r'\s+', '', p['name'])
        if k in have:
            continue
        have.add(k)
        code = p.get('code') or k
        out.append(dict(brand='GS25', code=code, name=p['name'], price=p['price'], promo=p['promo'],
                        img=f'gs25_live_{code}.jpg', imgurl=p.get('imgurl') or '',
                        cat=cat_of(p['name']), bundle='', isNew=False, likes=None, rank=None))
    if out:
        print(f'GS25 범위 밖 되살림: {len(out)}건 (carry.json)')
    return out


def load_pdfs(brand, folder, prefix_promo, imgdir):
    if not os.path.exists(os.path.join(BASE, 'parse_list_pdf.py')):
        return []
    from parse_list_pdf import parse as parse_pdf
    rows = []
    for pdf in sorted(glob.glob(os.path.join(RES, folder, '*.pdf'))):
        fn = os.path.basename(pdf)
        promo = None
        for pre, pr in prefix_promo.items():
            if fn.startswith(pre):
                promo = pr
                break
        if not promo:
            continue
        items, _ = parse_pdf(pdf, brand, imgdir)
        for it in items:
            if not it['name'] or it['price'] <= 0:
                continue
            rows.append(dict(brand=brand, code=f"{brand.lower()}:{re.sub(r'[^0-9A-Za-z가-힣]', '', it['name'])[:24]}:{it['price']}",
                             name=it['name'], price=it['price'], promo=promo,
                             img=it['img'] or '', cat=cat_of(it['name']), isNew=False, likes=None))
    return rows


# ─────────────────────────── CU (자동 수집 JSON) ───────────────────────────
def load_cu():
    """collect_kr.py 가 남긴 research/cu_live/collect.json → CU 행.

    카드 하나에서 이름·가격·배지·사진URL을 함께 읽으므로 사진이 이름과 어긋날 수 없다
    (PDF 시절의 '가격 근접 매칭' 사고를 구조적으로 없앤다).
    사진은 collect_img.py 가 URL에서 내려받아 img 필드에 파일명을 넣어 둔다.
    """
    path = os.path.join(RES, 'cu_live', 'collect.json')
    if not os.path.exists(path):
        return []
    data = json.load(open(path))
    imgmap_p = os.path.join(RES, 'cu_live', 'imgmap.json')
    imgmap = json.load(open(imgmap_p)) if os.path.exists(imgmap_p) else {}
    rows = []
    for it in data.get('items') or []:
        name = (it.get('name') or '').strip()
        price = int(it.get('price') or 0)
        if not name or price <= 0:
            continue
        rows.append(dict(brand='CU', code=it.get('id') or f"cu:{re.sub(r'[^0-9A-Za-z가-힣]', '', name)[:24]}:{price}",
                         name=name, price=price, promo=it.get('promo') or '',
                         img=imgmap.get(str(it.get('id'))) or it.get('img') or '', cat=cat_of(name),
                         isNew=bool(it.get('isNew')), likes=None))
    return rows


def load_cu_disc():
    """CU 할인·3+1 — research/cu_live/disc_*.json (쓔퍼세일 공식 이미지에서 옮긴 것).

    CU 웹에는 상품 단위 할인 목록이 없다(2026-12-13 확인). 새소식 「N월의 쓔퍼세일」 이미지의
    특가할인·3+1 구역을 옮겨 적은 JSON 만 읽는다. 기간이 지난 파일은 넣지 않는다.
    """
    import collections
    rows = []
    for path in sorted(glob.glob(os.path.join(RES, 'cu_live', 'disc_*.json'))):
        try:
            d = json.load(open(path))
        except Exception:
            continue
        per = d.get('period') or {}
        end = per.get('end')
        if end and end < COLLECTED:
            print(f'CU 할인: {os.path.basename(path)} 기간 종료({end}) → 건너뜀')
            continue
        for it in d.get('items', []):
            if not it.get('name') or not it.get('price'):
                continue
            rows.append(dict(brand='CU',
                             code=f"cu_disc:{re.sub(r'[^0-9A-Za-z가-힣]', '', it['name'])[:24]}:{it['price']}",
                             name=it['name'], price=it['price'], promo=it['promo'], orig=it.get('orig'),
                             rate=it.get('rate'), img=it.get('img') or '',
                             cat=it.get('cat') or cat_of(it['name']), isNew=False, likes=None,
                             pbegin=per.get('begin'), pend=end, pbasis='promo', note=it.get('note') or ''))
    if rows:
        print('CU 할인(쓔퍼세일 이미지):', len(rows), dict(collections.Counter(r['promo'] for r in rows)))
    return rows


def fix_cu_images(rows):
    """CU 사진은 **이름 기준**으로만 붙인다(2026-12-12 사고 재발 방지).

    parse_list_pdf 는 사진을 '가격 위에서 가장 가까운 것'으로 붙여 이름과 어긋났다
    (햇반→두유, 맛밤→해장국, 참깨라면→미역면). cu_cards.py 는 CU 목록 PDF의
    상품카드(링크 사각형) 안에서 이름·가격·사진을 함께 뽑으므로 짝이 어긋날 수 없다.
    이름이 안 맞거나 가격이 다르면 사진을 붙이지 않는다('사진 준비 중').
    """
    import cu_cards
    idx = getattr(fix_cu_images, '_idx', None)
    if idx is None:
        cards_src = os.path.join(RES, 'cu_live', 'cards')
        cards = cu_cards.build_cards(cards_src)
        json.dump(cards, open(os.path.join(RES, 'cu_live', 'cards.json'), 'w'),
                  ensure_ascii=False, indent=1)
        idx = cu_cards.image_index(cards)
        fix_cu_images._idx = idx
    got = miss = 0
    for r in rows:
        hit = cu_cards.pick_image(idx, r['name'], r['price'])
        if not hit:
            r['img'] = ''
            miss += 1
            continue
        pid, _price, fn = hit
        dst = f"cu_pid_{pid}{os.path.splitext(fn)[1]}"
        dstp = os.path.join(SRC, dst)
        if not os.path.exists(dstp):
            srcp = os.path.join(RES, 'cu_live', 'cards', fn)
            if os.path.exists(srcp):
                open(dstp, 'wb').write(open(srcp, 'rb').read())
        r['img'] = dst if os.path.exists(dstp) else ''
        got += 1 if r['img'] else 0
    print(f'CU 사진 이름 기준 재매칭: 사진 {got}건 / 이름 불일치·사진 없음 {miss}건')
    return rows


def dedupe(rows):
    seen, out = set(), []
    for r in rows:
        key = (r['brand'], re.sub(r'\s+', '', r['name']), r['price'])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def fetch_gs25_images(rows, limit=None):
    """GS25 사진 내려받기 — 2026-12-12 부터 행사 상품이 2천 건이라 6개씩 병렬로 받는다."""
    os.makedirs(SRC, exist_ok=True)
    todo = []
    for r in rows:
        if not r.get('imgurl'):
            continue
        out = os.path.join(SRC, r['img'])
        if os.path.exists(out):
            continue
        todo.append((r['imgurl'], out))
    if limit:
        todo = todo[:limit]
    from concurrent.futures import ThreadPoolExecutor
    def one(t):
        url, out = t
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            raw = urllib.request.urlopen(req, timeout=15).read()
            if len(raw) < 200:
                return 0
            open(out, 'wb').write(raw)
            return 1
        except Exception:
            return 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        n = sum(ex.map(one, todo))
    return n


# ─────────────────────── 교차증정 (GS25 공식 공지) ───────────────────────
CROSS_TABLE = os.path.join(RES, 'cross-promo', 'cross_groups_2026-12.json')

# 공지 문구의 상품명과 앱 상품명이 다른 것만 손으로 잇는다(2026-12-12 확인).
CROSS_ALIAS = {
    # 공지(12월 이달의 추천상품): "매콤불고기맛바" — 앱: CJ)매콤불고기핫바65G(2,500원 1+1).
    # 10월 이달의 추천상품 전단도 같은 3종(맥스봉진한풍미후랑크·매콤불고기핫바·고소치즈후랑크)을 2,500원으로 묶어 적었다.
    'CJ)매콤불고기맛바': 'CJ)매콤불고기핫바65G',
    # 공지는 제품 표기 그대로 "소화가잘되는", 앱 상품명은 "소화잘되는"으로 들어온다.
    '덴마크)소화가잘되는카페라떼250ML': '덴마크소화잘되는카페라떼250ML',
    '덴마크)소화가잘되는카라멜라떼250ML': '덴마크소화잘되는카라멜라떼250ML',
    '덴마크)소화가잘되는바닐라라떼250ML': '덴마크소화잘되는바닐라라떼250',
    # 공지는 용량 없이 "고소치즈후랑크", 앱은 "CJ)고소치즈후랑크65G".
    'CJ)고소치즈후랑크': 'CJ)고소치즈후랑크65G',
}


def _xnorm(s):
    """공지 상품명과 앱 상품명 비교용 — 공백·괄호(제조사 접두어의 ')')를 무시한다."""
    return re.sub(r'[\s()]', '', s or '').upper()


def _period_end(p):
    """'2026-12-01~2026-12-15' → '2026-12-15' / '2026-12-03~' → None(종료일 미공개)."""
    if not p or '~' not in p:
        return None
    e = p.split('~', 1)[1].strip()
    return e if re.fullmatch(r'\d{4}-\d{2}-\d{2}', e) else None


def load_cross(rows):
    """research/cross-promo/cross_groups_2026-12.json → 상품코드별 교차 상대 목록.

    원문 확인(2026-12-12): GS25 12월 전단(교차증정가능 표기, k-cart 블로그가 옮긴 전단) +
    @gs25_official 인스타그램 12-02('이달의 추천상품')·12-03(케바삭 치킨) 게시물 본문.
    표의 묶음 중 상품 코드가 2건 미만으로 붙는 묶음은 싣지 않는다.
    같은 달·같은 브랜드에도 '교차 불가' 행사가 있으므로(pop 티머니 로쉐 2종) 이 표에 있는
    묶음만 표시하고, 표에 없는 상품에는 아무 표시도 하지 않는다.
    """
    if not os.path.exists(CROSS_TABLE):
        return {}
    table = json.load(open(CROSS_TABLE))
    by = {}
    for r in rows:
        if r['brand'] == 'GS25' and r['promo'] == '1+1':
            by.setdefault(_xnorm(r['name']), []).append(r)
    built = (table.get('built') or '2026-12')[:7]
    if built != COLLECTED[:7]:
        # 행사는 매월 1일 갱신된다 — 지난 달 공지를 이번 달 상품에 붙이지 않는다(틀린 표시보다 표시 없음).
        print(f'교차 표가 {built} 스냅샷이다 — 이번 달 공지에서 새 묶음을 확인해 표를 갱신할 것(표시 생략)')
        return {}
    out, applied, skipped = {}, [], []
    for i, g in enumerate((table.get('brands') or {}).get('GS25', {}).get('groups') or [], 1):
        gid = f'GS25-{built}-x{i:02d}'
        end = _period_end(g.get('period'))
        if end and end < COLLECTED:            # 행사가 끝난 묶음은 표시하지 않는다(표가 낡았을 때의 안전장치)
            skipped.append((g.get('event'), g.get('period')))
            continue
        uniq = {}
        for m in g.get('members') or []:
            hit = by.get(_xnorm(CROSS_ALIAS.get(m['name'], m['name'])))
            if hit:
                uniq.setdefault(hit[0]['code'], hit[0])      # 공지에 적힌 순서 유지
        if len(uniq) < 2:
            skipped.append((g.get('event'), g.get('period')))
            continue
        applied.append(gid)
        for code, r in uniq.items():
            others = [[disp(o['name']), o['price']] for c, o in uniq.items() if c != code]
            if code in out:
                for o in others:
                    if o not in out[code]['others']:
                        out[code]['others'].append(o)
            else:
                out[code] = {'group': gid, 'event': g.get('event'), 'period': g.get('period'),
                             'others': others}
    print(f'교차 묶음 {len(applied)}개 적용 · 대상 상품 {len(out)}건'
          + (f' · 건너뜀 {len(skipped)}개' if skipped else ''))
    return out


def month_bounds(d):
    import calendar
    y, m = int(d[:4]), int(d[5:7])
    return f'{y:04d}-{m:02d}-01', f'{y:04d}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}'


def prev_likes():
    """직전 빌드의 좋아요 수를 이름으로 이어받는다(세븐 인기 탭 유지)."""
    path = os.path.join(RES, 'products_full.json')
    if not os.path.exists(path):
        return {}
    try:
        old = json.load(open(path))
    except Exception:
        return {}
    return {(p['brand'], re.sub(r'\s+', '', p['name'])): p.get('likes')
            for p in old.get('products', []) if p.get('likes')}


def load_seven_rows():
    """seven_pages.py 가 만든 세븐 목록(브라우저 목록 + PDF 사진)을 읽는다."""
    path = os.path.join(RES, 'seven_live', 'seven_rows.json')
    if not os.path.exists(path):
        return []
    rows = []
    for r in json.load(open(path)):
        orig = r.get('orig')
        price = r['price']
        rate = r.get('rate')
        if orig and price and orig > price and not rate:
            # 취소선 정가가 있으면 할인율을 함께 싣는다(GS25 할인율과 같은 반올림)
            rate = int((orig - price) * 100 / orig + 0.5)
        rows.append(dict(brand='7ELEVEN', code=r.get('code') or f"7eleven:{r['name']}:{price}",
                         name=r['name'], price=price, promo=r['promo'], orig=orig,
                         rate=rate,
                         gift=r.get('gift') or '',
                         img=r.get('img') or '', cat=cat_of(r['name']),
                         isNew=r.get('isNew', False), likes=r.get('likes')))
    return rows


def _cross_norm(s):
    """교차 브랜드 사진 매칭용 이름 키 — 전각→반각(NFKC), 대문자, 공백 제거.

    용량·숫자·맛 구분은 그대로 남긴다 → 500ml 와 1.5L, 딸기와 초코, 4입과 낱개는 절대 같아지지 않는다.
    괄호 안 내용(예: (1입), (조앤프렌즈))도 지우지 않는다 — 빼빼로 조앤프렌즈를 다른 팀 에디션과 섞지 않기 위해서다.
    """
    import unicodedata
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s or '').upper())


def cross_match_rows(targets, sources, guard_names, src=None):
    """targets 중 사진이 빈 상품만, sources(사진이 있는 행) 중 **같은 상품**의 사진을 빌려 쓴다.

    사진을 지어내지 않는다 — 파일이 img_src 에 실제로 있는 행만 후보로 삼는다(깨진 사진 방지).
    같은 상품인지 보는 두 단계:
      1) 표기까지 같은 이름(NFKC·대문자·공백 제거)
      2) 표기만 다른 이름 — name_twin 규칙(등급 1~8).
         등급 2~8 은 가격까지 같을 때만 쓴다. 등급 5·6(어순만 다름), 7·8(한쪽만 용량/숫자 빠짐).
         등급 7·8 은 같은 핵심 단어에 용량이 다른 후보가 여럿이면(VolumeGuard) 애매하므로 쓰지 않는다.
    후보가 여럿이면 근거가 가장 강한 등급만 남기고, 같은 가격 → CU → GS25 → 파일명 순으로 결정적으로 고른다.
    강한 등급 후보 이름이 서로 다르면 붙이지 않는다.
    """
    src = src or SRC
    by = {}
    twin = TwinIndex()
    guard = VolumeGuard(guard_names)
    for r in sources:
        img = r.get('img') or ''
        if not img or not os.path.exists(os.path.join(src, img)):
            continue
        k = _cross_norm(r.get('name'))
        if k:
            by.setdefault(k, []).append(r)
        twin.add(r.get('name'), r)
    filled = 0
    for r in targets:
        cur_img = r.get('img') or ''
        if cur_img and os.path.exists(os.path.join(src, cur_img)):
            continue                      # 사진이 이미 있다
        best = _cross_pick(by.get(_cross_norm(r.get('name')), []), r)
        if best is None:
            best = _cross_pick(_cross_twin_cands(twin, r, guard), r)
        if best is None:
            continue
        r['img'] = best['img']
        filled += 1
    return filled


def cross_match_seven(sv, cu, gs, src=None, guard_names=None):
    """세븐 사진이 빈 상품만, 같은 날 수집된 CU·GS25 상품 중 같은 상품의 사진을 빌려 쓴다.

    우선순위 seven_api → seven_web → 이 교차 매칭의 마지막 단계 — sv['img'] 가 아직 비어 있는 행만 채운다.
    """
    names = guard_names if guard_names is not None else [r.get('name') for r in sv + cu + gs]
    return cross_match_rows(sv, cu + gs, names, src)


def cross_match_cu(cu, gs, sv, src=None, guard_names=None):
    """CU 사진이 빈 상품만, 같은 날 수집된 GS25·세븐 상품 중 같은 상품의 사진을 빌려 쓴다.

    2026-12-18 추가 — CU 목록에서 사진이 빠진 상품(`정식품)검은콩베지밀팩` 1,400원 등)을
    GS25·세븐의 같은 상품(`정식품)베지밀검은콩팩190ML` 1,400원) 사진으로 잇는다.
    """
    names = guard_names if guard_names is not None else [r.get('name') for r in cu + gs + sv]
    return cross_match_rows(cu, gs + sv, names, src)


def _cross_twin_cands(twin, r, guard=None):
    """표기·어순·숫자 빠짐 차이 후보 — 등급 2 이상은 가격까지 같아야 후보로 남긴다.

    등급 7·8(한쪽만 숫자 빠짐)은 guard 가 '같은 핵심 단어에 용량이 다른 후보가 여럿'이면 뺀다.
    근거가 가장 강한(등급 숫자가 가장 작은) 후보들만 돌려준다.
    """
    got = []
    for c, lv in twin.lookup(r.get('name'), r.get('price')):
        if lv >= 2 and c.get('price') != r.get('price'):
            continue
        if lv >= 7 and guard is not None and guard.ambiguous(r.get('name')):
            continue
        got.append((c, lv))
    if not got:
        return []
    base = [x for x in got if x[1] <= 4]
    pool = base or got
    best = min(lv for _, lv in pool)
    return [c for c, lv in pool if lv == best]


def _cross_pick(cands, r):
    """후보 중 하나를 결정적으로 고른다. 후보 이름이 서로 다르면(어느 상품인지 확실치 않으면) 붙이지 않는다.

    같은 가격 후보가 먼저, 그다음 CU → GS25 → 파일명 순.
    """
    if not cands:
        return None
    same_price = [c for c in cands if c.get('price') == r.get('price')]
    pool = same_price or cands
    if len({_cross_norm(c.get('name')) for c in pool}) > 1:
        return None
    return sorted(pool, key=lambda c: (c.get('price') != r.get('price'),
                                       0 if c.get('brand') == 'CU' else 1,
                                       c.get('img') or ''))[0]


def load_prev_seven():
    """세븐 PDF가 아직 없을 때, 지금 배포된 페이지(index.html)의 세븐 기록을 그대로 쓴다.
    (2026-12-12 대조로 '현재 목록과 일치'를 확인한 12/11 수집분)"""
    page = os.path.normpath(os.path.join(BASE, '..', 'posaeng', 'index.html'))
    if not os.path.exists(page):
        return []
    html = open(page, encoding='utf-8').read()
    m = re.search(r'const P = (\[.*?\]);\n', html, re.S)
    if not m:
        return []
    rows, seen = [], set()
    # 좋아요 수는 raw_full.json(12/11 수집 원본)에 남아 있다
    raw_likes = {}
    raw_path = os.path.join(BASE, 'raw_full.json')
    if os.path.exists(raw_path):
        try:
            for p in json.load(open(raw_path)).get('seven', []):
                raw_likes[re.sub(r'\s+', '', disp(p['name']))] = p.get('likes') or 0
        except Exception:
            pass
    imgmap_path = os.path.join(RES, 'seven_live', 'imgmap.json')
    imgmap = json.load(open(imgmap_path)) if os.path.exists(imgmap_path) else {}
    for p in json.loads(m.group(1)):
        if p['b'] != '7ELEVEN' or p['tk'] == 'pop':
            continue
        k = re.sub(r'\s+', '', p['n'])
        if k in seen:
            continue
        seen.add(k)
        rows.append(dict(brand='7ELEVEN', code=k, name=p['n'], price=p['p'], promo=p['pr'],
                         img=imgmap.get(k, ''), cat=p.get('c') or cat_of(p['n']), isNew=bool(p.get('nw')),
                         likes=p.get('lk') or raw_likes.get(k)))
    return rows


def main():
    os.makedirs(SRC, exist_ok=True)
    likes = prev_likes()
    import shutil
    OUT_JSON = os.path.join(RES, 'products_full.json')
    if os.path.exists(OUT_JSON):
        shutil.copy(OUT_JSON, os.path.join(RES, 'products_full.prev.json'))
    cu_img = os.path.join(RES, 'cu_live', 'img')
    sv_img = os.path.join(RES, 'seven_live', 'img')

    gs, _ = load_gs25()
    gs += carry_gs25(gs)
    cu = load_cu()
    if not cu:
        cu = load_pdfs('CU', 'cu_live', {'c23': '1+1', 'c24': '2+1'}, cu_img)
        if cu:
            fix_cu_images(cu)
    cu += load_cu_disc()          # 쓔퍼세일 할인·3+1 (사진은 img_src 에 이미 있다)
    sv = load_seven_rows()
    if not sv:
        sv = load_pdfs('7ELEVEN', 'seven_live', {'t1': '1+1', 't2': '2+1', 't4': '할인',
                                                't3': '덤증정', 't8': '행사없음'}, sv_img)
    if not sv:
        sv = load_prev_seven()
        print('세븐 목록 없음 → 직전 빌드의 세븐 기록 사용', len(sv))

    # PDF에서 잘라낸 사진을 img_src 로 옮긴다(파일명 충돌 방지 위해 접두어 유지)
    for rows, d in ((cu, cu_img), (sv, sv_img)):
        if not os.path.isdir(d):
            continue
        for r in rows:
            if not r['img']:
                continue
            srcp = os.path.join(d, r['img'])
            dst = os.path.join(SRC, r['img'])
            if os.path.exists(srcp) and not os.path.exists(dst):
                open(dst, 'wb').write(open(srcp, 'rb').read())

    print('GS25', len(gs), 'CU', len(cu), '7ELEVEN', len(sv))
    n = fetch_gs25_images(gs)
    print('GS25 사진 신규', n)

    # 세븐 사진 빈칸 마지막 채우기 — 같은 날 CU·GS25 상품 중 같은 상품(표기·어순·숫자 빠짐 포함)의 사진을 공유한다
    # (우선순위: seven_api → seven_web → 이 교차 매칭). 사진을 지어내지 않는다.
    guard_names = [r.get('name') for r in cu + gs + sv]
    n_cross = cross_match_seven(sv, cu, gs, guard_names=guard_names)
    if n_cross:
        print('세븐 사진 CU·GS25 교차 매칭', n_cross, '건')
    # CU 사진 빈칸도 GS25·세븐의 같은 상품 사진으로 마지막에 채운다 (CU 100%)
    n_cu = cross_match_cu(cu, gs, sv, guard_names=guard_names)
    if n_cu:
        print('CU 사진 GS25·세븐 교차 매칭', n_cu, '건')

    for r in sv:
        if r.get('likes') is None:
            r['likes'] = likes.get(('7ELEVEN', re.sub(r'\s+', '', r['name'])))
    allrows = dedupe(gs + cu + sv)
    print('합계(중복 제거)', len(allrows))

    # 교차증정 — GS25 공식 공지 표에 있는 상품에만 상대 목록을 붙인다(없으면 표시 없음)
    cross = load_cross(allrows)
    for r in allrows:
        x = cross.get(r['code']) if r['brand'] == 'GS25' else None
        if x:
            r['cross'] = x

    # 묶음(수량할인) 통합: 조건 문구(discountConditionContent)가 같은 상품은 GS25에서 한 행사다.
    # 앱은 이들을 개별 카드로 늘어놓지 않고 '묶음 카드 1장 + 안에 상품 목록'으로 보여준다(2026-12-12 사용자 요청).
    groups = {}
    for r in allrows:
        if r['brand'] == 'GS25' and r['promo'] == '묶음' and r.get('bundle'):
            groups.setdefault(re.sub(r'\s+', '', r['bundle']), []).append(r)
    bundles = []
    bindex = {}
    for key, items in groups.items():
        if len(items) < 2:          # 1건짜리 조건은 묶음 카드로 묶지 않고 개별 카드로 둔다
            continue
        items.sort(key=lambda r: r['name'])
        cats = {}
        for r in items:
            cats[r['cat']] = cats.get(r['cat'], 0) + 1
        bi = len(bundles)
        bundles.append(dict(cond=items[0]['bundle'], cat=max(cats, key=cats.get), items=items))
        for r in items:
            bindex[(r['brand'], r['code'])] = bi
    for r in allrows:
        if (r['brand'], r['code']) in bindex:
            r['bgroup'] = bindex[(r['brand'], r['code'])]
    print('묶음 그룹', len(bundles), '· 묶음 안 상품', sum(len(b['items']) for b in bundles))

    # ── 인기(POP) 탭 수집·export 중단 (2026-12-12) ────────────────────────────
    #  사용자 지시로 '인기' 탭을 '꿀조합' 탭으로 교체했다. CU 에 인기 데이터가 없고
    #  세븐은 좋아요 수뿐이라 탭이 반쪽짜리였기 때문이다.
    #  ★ 수집 로직과 코드는 지우지 않고 여기 플래그로만 끈다(다시 켜면 그대로 돈다).
    #    - GS25 '인기' 검색어 수집(collect_gs25.py QUERIES)은 pool 수집과 같이 돌아가므로 그대로 둔다.
    #    - products_full.json 에 pop 행을 더 이상 넣지 않는다 → 앱의 const P 에서도 빠진다.
    #    - 꿀조합 탭은 build_site.py 가 build_combos.py 로 그날 수집분에서 매번 새로 만든다.
    EXPORT_POP_TAB = False
    if EXPORT_POP_TAB:
        # 인기 탭: GS25 랭킹 상위 + 세븐은 좋아요 있는 기존 상품
        pop = [r for r in allrows if r['brand'] == 'GS25' and r['promo'] == '인기']
        pop.sort(key=lambda r: -(r['rank'] or 0))
        pop = pop[:20]
        for i, r in enumerate(pop, 1):
            r['pop'] = True
            r['rank'] = i
        sv_pop = [r for r in allrows if r['brand'] == '7ELEVEN' and (r.get('likes') or 0) > 0]
        sv_pop.sort(key=lambda r: -r['likes'])
        for i, r in enumerate(sv_pop[:15], 1):
            r['pop'] = True
            r['rank'] = i

    sv_begin, sv_end = month_bounds(COLLECTED)
    out = {'collected': COLLECTED, 'downloads': [], 'placeholder': [], 'products': [],
           'periods': {'7ELEVEN': {'begin': sv_begin, 'end': sv_end, 'basis': 'month'}},
           'bundles': [dict(cond=b['cond'], cat=b['cat'],
                            items=[dict(code=r['code'], name=disp(r['name']), price=r['price'],
                                        img=r.get('img') or '', cat=r['cat']) for r in b['items']])
                       for b in bundles]}

    def rec_of(r, tab):
        rec = dict(brand=r['brand'], code=r['code'], name=r['name'], disp=disp(r['name']),
                   price=r['price'], orig=r.get('orig') or None, promo=r['promo'],
                   unit=unit_for(r['price'], r['promo']),
                   rate=r.get('rate'), cat=r['cat'], img=r['img'], isNew=r.get('isNew', False),
                   likes=r.get('likes'), tab=tab,
                   rank=r.get('rank') if tab == 'pop' else None,
                   gift=r.get('gift') or None,
                   note=r.get('note') or None,
                   bundle=r.get('bundle') or None, bundleN=None,
                   bgroup=r.get('bgroup') if tab == 'brand' else None,
                   pbegin=None, pend=None, pbasis=None,
                   cross=(r.get('cross') if tab == 'brand' else None))
        if r['brand'] == '7ELEVEN':
            rec['pbegin'], rec['pend'], rec['pbasis'] = sv_begin, sv_end, 'month'
        elif r.get('pend'):
            rec['pbegin'], rec['pend'] = r['pbegin'], r['pend']
            rec['pbasis'] = r.get('pbasis') or 'promo'
        return rec

    for r in allrows:
        out['products'].append(rec_of(r, 'brand'))
    if EXPORT_POP_TAB:
        for r in allrows:
            if r.get('pop'):
                out['products'].append(rec_of(r, 'pop'))

    json.dump(out, open(OUT_JSON, 'w'), ensure_ascii=False, indent=1)
    import collections
    print(collections.Counter(p['brand'] for p in out['products']))
    print(collections.Counter(p['promo'] for p in out['products']))


if __name__ == '__main__':
    main()
