#!/usr/bin/env python3
"""한국 IP 수집기 - CU·세븐일레븐 목록 + 세븐 앱 카탈로그 (2026-12-12).

왜 이 파일이 따로 있나
  CU(cu.bgfretail.com)와 세븐(www.7-eleven.co.kr)은 **해외 IP에서 TCP 연결이 막힌다**.
  GitHub Actions 러너(미국)에서는 접속 자체가 안 되므로, 이 두 사이트만 한국 IP에서 받아
  research/ 아래에 JSON 으로 떨어뜨리고, 나머지(이미지 내려받기·조립·대조·배포)는
  GitHub Actions 가 한다. 한국 IP 기기는 주환님 PC(윈도우) 또는 서울 리전 무료 VM 이면 된다.

  - 이 스크립트는 **표준 라이브러리만** 쓴다(파이썬만 있으면 바로 돈다). pip 설치 불필요.
  - CU 사진은 네이버클라우드 CDN(edge.naverncp.com)에 있어 해외에서도 받히지만, 주소를
    확인해 두는 의미로 여기서 img_url 을 그대로 적어 둔다(내려받기는 Actions 의 fetch_cu_images.py).
  - 세븐 사진은 www.7-eleven.co.kr/upload/... 라 해외에서 막힌다 → 세븐 앱 카탈로그
    (new.7-elevenapp.co.kr/api/v1/product/pages)를 여기서 받아 두면, 사진 파일은
    static.7-elevenapp.co.kr(CloudFront, 해외 200)에서 Actions 가 받는다.

사용
  python collect_kr.py                 # 수집만 (research/ 에 저장)
  python collect_kr.py --push          # 수집 후 git add/commit/push (PC 에 클론이 있을 때)
  python collect_kr.py --brand cu      # 한 브랜드만 (cu|seven|catalog)
  python collect_kr.py --pages 99      # 페이지 상한(기본 200 · 빈 페이지가 나오면 거기서 멈춘다)

종료 코드
  0  두 브랜드 모두 정상
  3  한 브랜드라도 실패(부분 수집). 실패한 브랜드는 ok:false 로 남고, Actions 는 그 브랜드만
     직전 데이터를 유지한다.
"""
import argparse
import gzip
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
RES = os.path.join(ROOT, 'research')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
SLEEP = 1.2          # 요청 간격 - 사이트에 부담을 주지 않는다
RETRY = 3

CU_BASE = 'https://cu.bgfretail.com/event/plusAjax.do?pageIndex={page}&searchCondition={cond}&listType=0'
CU_CONDS = [('23', '1+1'), ('24', '2+1')]
# CU '할인' 은 여기서 못 긁는다 - 2026-12-13 확인: 웹에는 상품 단위 할인 목록이 아예 없다
#   (plusAjax 는 23·24 두 종류뿐, 특가 saleAjax·증정 presentAjax 는 빈 목록, 25·26 등 다른 값도 빈 응답).
#   CU 가 할인 라인업을 공식으로 밝히는 곳은 새소식 「N월의 쓔퍼세일」 본문 이미지 한 장이고,
#   그 이미지의 '특가할인·3+1' 구역을 사람이 옮겨 적어 research/cu_live/disc_YYYYMMDD.json 으로 둔다
#   (build_all.load_cu_disc 이 읽는다. 기간(12.1~12.15)이 지나면 자동으로 빠진다).
#   매장에서만 붙는 초코에몽 같은 점포 할인은 어느 공식 경로에도 없어 수집 대상이 아니다.
SV_BASE = 'https://www.7-eleven.co.kr/product/listMoreAjax.asp?intPageSize=100&intCurrPage={page}&pTab={tab}'
SV_TABS = [('1', '1+1'), ('2', '2+1'), ('4', '할인'), ('3', '덤증정')]
SV_CATALOG = 'https://new.7-elevenapp.co.kr/api/v1/product/pages?page={page}&size=2000'


# ───────────────────────────── HTTP ─────────────────────────────
def get(url, referer=None):
    """UA 를 붙여 GET. 3회 재시도(1.5s, 4s 백오프). 실패하면 예외."""
    hdr = {'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9',
           'Accept': 'text/html,application/json;q=0.9,*/*;q=0.8'}
    if referer:
        hdr['Referer'] = referer
    last = None
    for i in range(RETRY):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
                return raw.decode('utf-8', 'replace')
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
            last = e
            time.sleep(1.5 * (4 ** i))
    raise RuntimeError(f'{url} → {last}')


def dump_dbg(brand, key, page, html):
    """1페이지에서 상품을 하나도 못 읽었을 때 응답을 남긴다(차단 페이지인지 마크업 변경인지 구분)."""
    d = os.path.join(RES, brand + '_live' if brand == 'seven' else 'cu_live', 'debug')
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f'{brand}_{key}_p{page}.html')
    open(path, 'w', encoding='utf-8').write(html[:400000])
    head = re.sub(r'\s+', ' ', html[:200])
    print(f'  [진단] 상품 0건 - 원본 저장 {os.path.relpath(path, ROOT)} · 앞부분: {head}', flush=True)


# ───────────────────────────── CU ─────────────────────────────
class CUParser(HTMLParser):
    """CU 이벤트 목록 조각(plusAjax.do)에서 상품 카드 하나씩 뽑는다.

    카드 구조(2026-12-12 확인, 브라우저 DOM):
      <li class="prod_list"><a class="prod_item" href="javascript:view(785);">
        <div class="prod_wrap"><div class="prod_img"><img src="//.../product/8801094202606.png"></div>
          <div class="prod_text"><div class="name"><p>코카)스프라이트P500ml</p></div>
            <div class="price"><strong>2,400</strong><span class="won">원</span></div></div></div>
        <div class="badge"><span class="plus1">1+1</span></div>
        <div class="tag"><span class="best"><img src="/images/icon/tag_best.png" alt="New"></span></div>
      </a></li>

    가격은 **가격 요소 안에서 '원'이 함께 온 경우에만** 받는다(2026-12-12 사고: PDF 인쇄본에서
    이름 아래 따로 찍힌 용량 숫자 '350'을 가격으로 읽어 2,400원짜리가 350원이 됐다).
    '원' 없는 숫자는 가격이 아니라고 보고 그 카드를 버린다(no_won 카운터로 보고).
    이름 앞에 붙는 배지 조각('1 1'·'2 1')은 이름에서 뗀다.
    """

    BADGE_FRAG = re.compile(r'^\s*[123]\s*[+＋]?\s*[123]\s*')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.cur = None
        self.mode = None      # name | price | tag
        self.depth_li = 0
        self.price_won = False
        self.no_won = 0       # '원' 없이 숫자만 있던 카드 수(가격 불명 → 버림)


    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get('class') or '')
        if tag == 'li' and 'prod_list' in cls:
            self.cur = {'id': '', 'name': '', 'price': 0, 'promo': '', 'img_url': '', 'isNew': False}
            self.depth_li = 1
            self.price_won = False
            return
        if self.cur is None:
            return
        if tag == 'a' and 'prod_item' in cls:
            m = re.search(r'view\((\d+)\)', a.get('href') or '')
            if m:
                self.cur['id'] = m.group(1)
        elif tag == 'img':
            src = a.get('src') or ''
            if src and not src.startswith('/images/icon'):
                self.cur['img_url'] = ('https:' + src) if src.startswith('//') else src
            if 'new' in (a.get('alt') or '').lower():
                self.cur['isNew'] = True
        elif tag == 'div' and 'name' in cls.split():
            self.mode = 'name'
        elif tag == 'div' and 'price' in cls.split():
            self.mode = 'price'
        elif tag == 'span' and ('plus1' in cls or 'plus2' in cls):
            self.cur['promo'] = '1+1' if 'plus1' in cls else '2+1'
        elif tag == 'span' and 'tag' in cls.split():
            self.mode = 'tag'

    def handle_data(self, data):
        if self.cur is None or not self.mode:
            return
        t = data.strip()
        if not t:
            return
        if self.mode == 'name':
            self.cur['name'] += t
        elif self.mode == 'price':
            if '원' in t:
                self.price_won = True
            n = re.sub(r'[^0-9]', '', t)
            if n:
                self.cur['price'] = int(n)      # '원'이 같이 왔는지는 카드가 끝날 때 확인한다
        elif self.mode == 'tag' and 'new' in t.lower():
            self.cur['isNew'] = True

    def handle_endtag(self, tag):
        if self.cur is None:
            return
        if tag in ('div', 'span'):
            self.mode = None
        elif tag == 'li':
            self.depth_li -= 1
            if self.depth_li <= 0:
                self.cur['name'] = self.BADGE_FRAG.sub('', self.cur['name']).strip()
                if self.cur['price'] > 0 and not self.price_won:
                    self.cur['price'] = 0        # 가격 요소에 '원'이 없었다 → 숫자를 믿지 않는다
                if self.cur['name'] and self.cur['price'] > 0:
                    self.cards.append(self.cur)
                elif self.cur['name']:
                    self.no_won += 1
                self.cur = None
                self.mode = None


def collect_cu(pages_max):
    items, pages, errors = [], {}, []
    no_won = 0
    for cond, promo in CU_CONDS:
        n = 0
        for page in range(1, pages_max + 1):
            url = CU_BASE.format(page=page, cond=cond)
            try:
                html = get(url)
            except Exception as e:
                errors.append(f'CU {promo} p{page}: {e}')
                break
            p = CUParser()
            p.feed(html)
            cards = p.cards
            no_won += p.no_won
            if not cards:
                pages[promo] = page - 1
                if page == 1:
                    dump_dbg('cu', cond, page, html)
                break
            for c in cards:
                if not c['promo']:
                    c['promo'] = promo
                c.pop('tag', None)
                items.append(c)
            if len(cards) != 40:
                print(f'  WARN CU {promo} p{page}: {len(cards)}건 (보통 40건) - 마크업 변경 의심', flush=True)
            if p.no_won:
                print(f'  WARN CU {promo} p{page}: 가격 요소에 "원"이 없어 버린 카드 {p.no_won}건', flush=True)
            n += len(cards)
            pages[promo] = page
            print(f'  CU {promo} p{page}: {len(cards)}건', flush=True)
            time.sleep(SLEEP)
    # 가격 온전성 - 2026-12-12 사고(용량 숫자 350을 가격으로)가 다시 돌아오면 여기서 걸린다.
    low = [c for c in items if c['price'] < 1000]
    if low:
        sample = ', '.join(f"{c['name']} {c['price']}" for c in low[:6])
        print(f'  WARN CU 1,000원 미만 {len(low)}건 - 실제 저가 상품인지 확인: {sample}', flush=True)
    if no_won >= 5 or len(low) >= 20:
        errors.append(f'CU 가격 이상: "원" 없이 버린 카드 {no_won}건 · 1,000원 미만 {len(low)}건 - 마크업 변경/파싱 오류 의심')
    return items, pages, errors


# ───────────────────────────── 세븐일레븐 ─────────────────────────────
class SevenParser(HTMLParser):
    """세븐 목록 조각(listMoreAjax.asp)의 상품 카드.

    카드 구조(2026-12-12 확인):
      <li><ul class="tag_list_01"><li class="ico_tag_06">1+1</li></ul>
        <div class="pic_product"><img src="/upload/product/8801121/032145.1.jpg" alt="매일)두유고단백190ml">
          <div class="infowrap"><div class="name">매일)두유고단백190ml</div>
            <div class="price"><span>1,800</span></div></div></div>
        <dl class="product_content"><dt><span class="tit_product">매일)두유고단백190ml</span>…</dt>
          <dd class="price_list"><span>1,800</span></dd></dl>
        <a href="javascript: fncGoView('062567');" class="btn_product_01">…</a>
        (덤증정 탭) <a href="javascript: fncGoViewPre('135880');" class="btn_product_02">…</a>
      </li>
    할인 탭은 dd.price_list 안에 <del>할인가1,600></del><span>1,400</span> 처럼 원가가 함께 온다.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.cur = None
        self.li_depth = 0
        self.mode = None
        self.del_mode = False
        self.in_tit = False
        self.section = None      # 'main' | 'gift'  (어느 상품 링크 안인지)

    def _start_card(self):
        self.cur = {'code': '', 'name': '', 'price': 0, 'orig': None, 'gift': '',
                    'img_path': '', 'isNew': False, 'tags': []}
        self.li_depth = 1
        self.section = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get('class') or '')
        if tag == 'li':
            if self.cur is None:
                self._start_card()
            else:
                self.li_depth += 1
                if 'ico_tag' in cls or 'tag_list' in cls:
                    self.mode = 'tag'
            return
        if self.cur is None:
            return
        if tag == 'a':
            href = a.get('href') or ''
            m = re.search(r"fncGoView\('(\d+)'\)", href)
            if m:
                self.cur['code'] = self.cur['code'] or m.group(1)
                self.section = 'main'
            elif 'fncGoViewPre' in href:
                self.section = 'gift'
        elif tag == 'img':
            src = a.get('src') or ''
            alt = a.get('alt') or ''
            if self.section == 'gift':
                if alt and not re.fullmatch(r'[0-9]+', alt) and not self.cur['gift']:
                    self.cur['gift'] = alt
            elif src and '/upload/product/' in src and not self.cur['img_path']:
                self.cur['img_path'] = src
        elif tag == 'span' and 'tit_product' in cls.split():
            self.in_tit = True
        elif tag == 'div' and 'name' in cls.split():
            self.mode = 'gift_name' if self.section == 'gift' else 'name'
        elif tag == 'dd' and 'price_list' in cls.split():
            self.mode = 'price'
        elif tag == 'div' and 'price' in cls.split() and self.section != 'gift':
            self.mode = 'price'
        elif tag == 'del':
            self.del_mode = True

    def handle_data(self, data):
        if self.cur is None:
            return
        t = data.strip()
        if not t:
            return
        if self.in_tit:
            self.cur['name'] = self.cur['name'] or t
            self.in_tit = False
        elif self.mode == 'tag':
            self.cur['tags'].append(t)
        elif self.mode == 'name':
            self.cur['name'] = self.cur['name'] or t
        elif self.mode == 'gift_name':
            if not re.fullmatch(r'[0-9,원\s]+', t) and not self.cur['gift']:
                self.cur['gift'] = t
        elif self.mode == 'price':
            n = re.sub(r'[^0-9]', '', t)
            if n:
                if self.del_mode:
                    self.cur['orig'] = int(n)
                else:
                    self.cur['price'] = int(n)

    def handle_endtag(self, tag):
        if self.cur is None:
            return
        if tag == 'del':
            self.del_mode = False
        elif tag in ('dd', 'div', 'span'):
            self.mode = None
        elif tag == 'a':
            self.section = None
        elif tag == 'li':
            self.li_depth -= 1
            if self.li_depth > 0:
                return
            c = self.cur
            if c['price'] == 0 and c.get('orig'):
                c['price'], c['orig'] = c['orig'], None
            if c['name'] and c['price'] > 0:
                th = ' '.join(c['tags']).lower()
                if '신상' in th or 'new' in th:
                    c['isNew'] = True
                self.cards.append(c)
            self.cur = None
            self.mode = None


def collect_seven(pages_max):
    items, pages, errors = [], {}, []
    for tab, promo in SV_TABS:
        for page in range(1, pages_max + 1):
            url = SV_BASE.format(page=page, tab=tab)
            try:
                html = get(url, referer='https://www.7-eleven.co.kr/product/presentList.asp')
            except Exception as e:
                errors.append(f'세븐 {promo} p{page}: {e}')
                break
            p = SevenParser()
            p.feed(html)
            cards = p.cards
            if not cards:
                pages[promo] = page - 1
                if page == 1:
                    dump_dbg('seven', tab, page, html)
                break
            for c in cards:
                c.pop('tags', None)
                c['promo'] = promo
                # 덤증정은 본상품 1 + 증정품 여러 줄 - 본상품 코드로 묶고 증정품 이름을 잇는다
                if promo == '덤증정' and c['gift']:
                    same = next((x for x in items if x['code'] == c['code'] and x['promo'] == promo), None)
                    if same:
                        if c['gift'] not in same['gift']:
                            same['gift'] += (' · ' if same['gift'] else '') + c['gift']
                        continue
                    c['gift'] = c['gift']
                items.append(c)
            pages[promo] = page
            print(f'  세븐 {promo} p{page}: {len(cards)}건', flush=True)
            time.sleep(SLEEP)
    return items, pages, errors


def collect_catalog():
    """세븐 앱 카탈로그(상품명 → 사진 파일). 4장이면 끝(2026-12-12: 7,835건)."""
    cat, pages = [], 0
    for page in range(0, 30):   # 페이지당 2,000건 × 30 = 6만건까지 (빈 페이지가 나오면 멈춘다)
        try:
            raw = get(SV_CATALOG.format(page=page, size=2000))
        except Exception as e:
            return cat, pages, [f'카탈로그 p{page}: {e}']
        try:
            d = json.loads(raw)
        except Exception:
            return cat, pages, ['카탈로그: JSON 아님(차단 페이지일 수 있음)']
        rows = d if isinstance(d, list) else (d.get('content') or d.get('data') or d.get('products') or [])
        if not rows:
            break
        if isinstance(rows, dict): rows = rows.get('content') or rows.get('list') or rows.get('products') or []
        for x in rows:
            if not isinstance(x, dict): continue
            # 2026-12-18: 앱 API 실제 필드명에 맞춘다 — 이름은 itemOnm, 정가는 onlinePrice.
            # (productName·sellPrice 로 읽어 이름이 비어 사진이 하나도 안 붙던 것을 고침)
            # itemCd·cls 는 꿀조합의 세븐 재료 매칭(build_combos.py)이 쓴다.
            cat.append({'name': x.get('itemOnm') or x.get('productName') or x.get('name') or '',
                        'itemCd': x.get('itemCd') or '',
                        'imgFile': x.get('productImageFileNm') or x.get('imgFile') or '',
                        'smCd': x.get('smCd') or '',
                        'cls': x.get('dispClassNm') or '',
                        'price': x.get('onlinePrice') or x.get('sellPrice') or x.get('price')})
        pages += 1
        print(f'  카탈로그 p{page}: {len(rows)}건', flush=True)
        time.sleep(SLEEP)
    return cat, pages, []


# ───────────────────────────── 저장 ─────────────────────────────
def norm(s):
    return re.sub(r'\s+', '', s or '')


def dedupe(items, keys=('name', 'promo', 'price')):
    seen, out = set(), []
    for r in items:
        k = tuple(norm(r.get(x)) if isinstance(r.get(x), str) else r.get(x) for x in keys)
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def save(name, obj):
    if obj.get('_dry'):
        print('  (--dry) 저장하지 않음:', os.path.relpath(name, ROOT), flush=True)
        return
    os.makedirs(os.path.dirname(name), exist_ok=True)
    json.dump(obj, open(name, 'w', encoding='utf-8'), ensure_ascii=False)
    print('저장', os.path.relpath(name, ROOT), f"({obj.get('counts') or len(obj.get('items') or obj)} )", flush=True)


def _tracked(path):
    r = subprocess.run(['git', 'ls-files', '--error-unmatch', path], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


def git_push(paths):
    """수집 파일을 커밋·푸시한다. 세븐 카탈로그(1.5MB)는 저장소가 커지므로
    아직 추적 전이거나 월요일에만 함께 올린다(나머지 날은 Actions 캐시에만 쌓인다)."""
    try:
        cat_rel = os.path.relpath(os.path.join(RES, 'seven_live', 'seven_catalog.json'), ROOT)
        if cat_rel in paths and _tracked(cat_rel) and time.strftime('%w') != '1':
            paths = [p for p in paths if p != cat_rel]
            print('카탈로그는 월요일에만 커밋한다(저장소 용량) - 오늘은 건너뜀', flush=True)
        subprocess.run(['git', 'add'] + paths, cwd=ROOT, check=True)
        msg = 'data: ' + time.strftime('%Y-%m-%d %H:%M') + ' 한국 수집'
        subprocess.run(['git', 'commit', '-m', msg], cwd=ROOT, check=True)
        subprocess.run(['git', 'push'], cwd=ROOT, check=True)
        print('git push 완료 - Actions 가 이어서 빌드한다', flush=True)
        return 0
    except subprocess.CalledProcessError as e:
        print('git push 실패:', e, flush=True)
        return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--brand', choices=['cu', 'seven', 'catalog', 'all'], default='all')
    ap.add_argument('--pages', type=int, default=200)
    ap.add_argument('--push', action='store_true')
    ap.add_argument('--dry', action='store_true', help='저장하지 않고 건수만 확인(설치 후 시험용)')
    a = ap.parse_args()
    today = time.strftime('%Y-%m-%d')
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    bad = 0
    touched = []

    if a.brand in ('cu', 'all'):
        print('[CU]', flush=True)
        try:
            items, pages, errs = collect_cu(a.pages)
            items = dedupe(items, ('id', 'name', 'promo', 'price'))
            cnt1 = sum(1 for i in items if i['promo'] == '1+1')
            if cnt1 < 100 and not a.dry:
                errs.append(f'1+1이 {cnt1}건뿐 - 수집이 덜 됐다(마크업 변경 또는 차단 의심)')
            ok = bool(items) and not errs
            out = {'source': 'cu', 'collected': today, 'fetched_at': now, 'ok': ok,
                   'counts': {p: sum1 for p, sum1 in
                              ((p, sum(1 for i in items if i['promo'] == p)) for _, p in CU_CONDS)},
                   'pages': pages, 'items': items, 'errors': errs}
            if a.dry:
                out['_dry'] = True
            save(os.path.join(RES, 'cu_live', 'collect.json'), out)
            print('  CU 합계', len(items), '· 페이지', pages, '· 오류', errs, flush=True)
            bad += 0 if ok else 1
            touched.append(os.path.join(RES, 'cu_live', 'collect.json'))
        except Exception as e:
            save(os.path.join(RES, 'cu_live', 'collect.json'),
                 {'source': 'cu', 'collected': today, 'ok': False, 'items': [], 'errors': [str(e)]})
            bad += 1

    if a.brand in ('seven', 'all'):
        print('[세븐]', flush=True)
        try:
            items, pages, errs = collect_seven(a.pages)
            items = dedupe(items)
            cnt1 = sum(1 for i in items if i['promo'] == '1+1')
            if cnt1 < 100 and not a.dry:
                errs.append(f'1+1이 {cnt1}건뿐 - 수집이 덜 됐다(마크업 변경 또는 차단 의심)')
            ok = bool(items) and not errs
            out = {'source': 'seven', 'collected': today, 'fetched_at': now, 'ok': ok,
                   'counts': {p: sum(1 for i in items if i['promo'] == p) for _, p in SV_TABS},
                   'pages': pages, 'items': items, 'errors': errs}
            if a.dry:
                out['_dry'] = True
            save(os.path.join(RES, 'seven_live', 'collect.json'), out)
            print('  세븐 합계', len(items), '· 페이지', pages, '· 오류', errs, flush=True)
            bad += 0 if ok else 1
            touched.append(os.path.join(RES, 'seven_live', 'collect.json'))
        except Exception as e:
            save(os.path.join(RES, 'seven_live', 'collect.json'),
                 {'source': 'seven', 'collected': today, 'ok': False, 'items': [], 'errors': [str(e)]})
            bad += 1

    if a.brand in ('catalog', 'all'):
        print('[세븐 앱 카탈로그]', flush=True)
        cat, pages, errs = collect_catalog()
        if cat:
            save(os.path.join(RES, 'seven_live', 'seven_catalog.json'),
                 {'fetched_at': now, 'pages': pages, 'catalog': cat})
            touched.append(os.path.join(RES, 'seven_live', 'seven_catalog.json'))
        else:
            print('  카탈로그 실패 - 직전 파일을 그대로 둔다(사진 매칭만 생략됨)', errs, flush=True)

    if a.dry:
        print('(--dry) 파일을 쓰지 않았습니다.', flush=True)
        return 0 if bad == 0 else 3

    # 수집일 메타 - Actions 의 build_all 이 이 날짜를 '수집일'로 쓴다
    meta = os.path.join(RES, 'collect.json')
    try:
        old = json.load(open(meta))
    except Exception:
        old = {}
    old.update({'collected': today, 'kr_collected_at': now})
    json.dump(old, open(meta, 'w'), ensure_ascii=False, indent=1)
    touched.append(meta)

    if a.push:
        bad += git_push([os.path.relpath(p, ROOT) for p in touched])
    print('끝 - 실패 브랜드 수', bad, flush=True)
    return 0 if bad == 0 else 3


if __name__ == '__main__':
    sys.exit(main())
