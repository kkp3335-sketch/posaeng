#!/usr/bin/env python3
"""products_full.json → site/ (data.json + 스프라이트 + index.html)

왜 이렇게 나누나
  앱(안드로이드 WebView)은 화면(HTML)과 데이터(data.json)를 따로 받아 캐시한다.
  → 데이터가 바뀌면 data.json 만 새로 받으면 되고, 앱 업데이트는 필요 없다.
  스프라이트 시트는 상품 사진을 한 장에 모아 파일 수를 줄인다(사진 6천 장 → 64장).

출력
  site/data.json        {version, collected, dateKo, grid, products, bundles, periods, counts}
  site/img/sheet_NN.jpg  GRID×GRID 타일(기본 10×10, 타일 180px)
  site/index.html       템플릿에서 데이터 부분만 fetch 로 바꾼 판
  site/privacy.html     개인정보처리방침(있으면 복사)
  site/version.txt      마지막 빌드 시각(사람이 눈으로 확인하는 용도)

  data.json 의 version = 수집일 + 빌드 시각. 앱은 이 값이 바뀌면 새로 받는다.
"""
import datetime
import json
import os
import shutil
import sys

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
RES = os.path.join(ROOT, 'research')
SRC = os.path.join(ROOT, 'img_src')
SITE = os.path.join(ROOT, 'site')
OUTIMG = os.path.join(SITE, 'img')

GRID = int(os.environ.get('POSAENG_GRID', '10'))
TILE = int(os.environ.get('POSAENG_TILE', '180'))
QUAL = int(os.environ.get('POSAENG_QUAL', '70'))
WEEK = ['월', '화', '수', '목', '금', '토', '일']


def flatten(im):
    """투명 PNG(CU 사진 등)는 흰 배경에 올린다."""
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, 'white')
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert('RGB')


def short_cond(c):
    return c.replace('개 이상 구매시 개당', '개↑ 개당').replace('개 이상 구매시', '개↑ ')


# ─────────────────────── 꿀조합 (build_combos.py 가 그날 수집분으로 계산) ───────────────────────
SEVEN_IMG = 'https://static.7-elevenapp.co.kr/products/images/'


def _norm(s):
    import re
    return re.sub(r'\s+', '', s or '').upper()


def _square_photo(path, raw, size=240):
    """받은 사진을 흰배경 정사각 JPEG 로 줄여 저장(다른 사진 파이프라인과 같은 규격)."""
    import io
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    im.thumbnail((size - 8, size - 8), Image.LANCZOS)
    canvas = Image.new('RGB', (size, size), 'white')
    canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
    canvas.save(path, 'JPEG', quality=88)


def _seven_catalog(collected):
    """그날 수집한 세븐 카탈로그(imgFile 로 재료 사진 URL 을 만든다) → {상품코드: 항목}.

    research/seven_live/seven_catalog_YYYYMMDD.json · seven_catalog.json(fetched_at 날짜 == 수집일)
    둘 다 받는다. 수집일과 다른 날짜의 카탈로그는 낡은 가격이므로 쓰지 않는다.
    """
    import glob
    import re
    seven = {}
    for p in sorted(glob.glob(os.path.join(RES, 'seven_live', 'seven_catalog*.json'))):
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        iso = None
        if isinstance(d, dict):
            fa = str(d.get('fetched_at') or '')
            if re.match(r'\d{4}-\d{2}-\d{2}', fa):
                iso = fa[:10]
            rows = d.get('catalog') or d.get('items') or []
        elif isinstance(d, list):
            rows = d
            m = re.search(r'seven_catalog_(\d{8})', os.path.basename(p))
            if m:
                ymd = m.group(1)
                iso = f'{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}'
        else:
            continue
        if iso != collected:
            continue
        for c in rows:
            if isinstance(c, dict) and c.get('itemCd'):
                seven.setdefault(c['itemCd'], c)
    return seven


def combo_ingredient_photos(combos, collected):
    """꿀조합 재료 중 스프라이트가 없는 것(주로 GS25 정가 재료)의 **공식 카탈로그 사진**을 받는다.

    - GS25: research/gs25/pool_full.json 상품 문서의 itemImageUrl (image.woodongs.com)
    - 세븐: research/seven_live/seven_catalog.json 의 imgFile (static.7-elevenapp.co.kr)
    짝짓기는 **상품코드 + 이름 일치**로만 한다(가격·순서로 맞추지 않는다 — CU 사진 사고 원인).
    이미 받아 둔 파일(img_src/combo_*.jpg)은 다시 받지 않는다.
    → {(brand, code): 파일경로}, 실패목록
    """
    import urllib.request
    pool = {}
    p = os.path.join(RES, 'gs25', 'pool_full.json')
    if os.path.exists(p):
        pool = json.load(open(p))
    seven = _seven_catalog(collected)

    got, fail = {}, []
    for c in combos:
        for i in c['ing']:
            if i.get('s') is not None:
                continue
            key = (i['b'], i['code'])
            if key in got or key in fail:
                continue
            url = None
            if i['b'] == 'GS25':
                rec = pool.get(i['code']) or {}
                f = rec.get('f') or {}
                if f and _norm(f.get('itemName')) == _norm(i['n']):
                    url = f.get('itemImageUrl')
            elif i['b'] == '7ELEVEN':
                rec = seven.get(i['code']) or {}
                if rec and _norm(rec.get('name')) == _norm(i['n']) and rec.get('imgFile'):
                    url = SEVEN_IMG + rec['imgFile']
            if not url:
                fail.append(key)
                continue
            path = os.path.join(SRC, f"combo_{i['b'].lower()}_{i['code']}.jpg")
            if not (os.path.exists(path) and os.path.getsize(path) > 2000):
                try:
                    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                    raw = urllib.request.urlopen(req, timeout=20).read()
                    if len(raw) < 800:
                        raise ValueError(f'이미지가 너무 작다({len(raw)}B)')
                    _square_photo(path, raw)
                except Exception as e:                     # 사진은 없어도 조합은 낸다(아이콘 타일)
                    print(f"   재료 사진 실패 {i['b']} {i['n']}: {e}")
                    fail.append(key)
                    continue
            got[key] = path
    return got, fail


def pack_combo_sheet(combos, first_sheet, collected):
    """사진을 받은 재료를 **시트 1장**에 모아 붙이고 재료 레코드에 좌표를 준다.

    기존 시트(상품 목록)의 좌표·파일은 건드리지 않는다 — 새 시트만 뒤에 붙는다.
    → (다음 시트 번호, 붙인 재료 수, 실패한 재료 목록)
    """
    photos, fail = combo_ingredient_photos(combos, collected)
    if not photos:
        return first_sheet, 0, fail
    refs, order = {}, []
    for c in combos:
        for i in c['ing']:
            key = (i['b'], i['code'])
            refs.setdefault(key, []).append(i)
            if key in photos and key not in order:
                order.append(key)
    for n, key in enumerate(order):
        j = n % (GRID * GRID)
        for i in refs[key]:
            i['s'], i['x'], i['y'] = first_sheet + n // (GRID * GRID), j % GRID, j // GRID
    for n in range(0, len(order), GRID * GRID):
        chunk = order[n:n + GRID * GRID]
        canvas = Image.new('RGB', (TILE * GRID, TILE * GRID), 'white')
        for j, key in enumerate(chunk):
            im = Image.open(photos[key]).convert('RGB')
            im.thumbnail((TILE - 8, TILE - 8), Image.LANCZOS)
            canvas.paste(im, ((j % GRID) * TILE + (TILE - im.width) // 2,
                              (j // GRID) * TILE + (TILE - im.height) // 2))
        idx = first_sheet + n // (GRID * GRID)
        canvas.save(os.path.join(OUTIMG, f'sheet_{idx:02d}.jpg'), 'JPEG', quality=QUAL, optimize=True)
    total = first_sheet + (len(order) + GRID * GRID - 1) // (GRID * GRID)
    return total, len(order), fail


def main():
    p = os.path.join(RES, 'products_full.json')
    if not os.path.exists(p):
        print('products_full.json 없음 — build_all.py 를 먼저 돌린다')
        return 1
    d = json.load(open(p))
    os.makedirs(OUTIMG, exist_ok=True)
    for f in os.listdir(OUTIMG):
        if f.startswith('sheet_'):
            os.remove(os.path.join(OUTIMG, f))

    # 0) 묶음(수량할인) 카드 — 조건이 같은 상품은 한 장으로(대표 이미지 2×2 합성)
    BUNDLES = d.get('bundles') or []
    bundle_rows, bundle_synth = [], []
    for bi, b in enumerate(BUNDLES):
        imgs = []
        for it in b['items']:
            f = it.get('img')
            if f and os.path.exists(os.path.join(SRC, f)) and f not in imgs:
                imgs.append(f)
        cpath = os.path.join(SRC, f'bundle_{bi:02d}.jpg')
        if len(imgs) >= 2:
            canvas = Image.new('RGB', (480, 480), (255, 255, 255))
            for k, f in enumerate(imgs[:4]):
                im = flatten(Image.open(os.path.join(SRC, f)))
                im.thumbnail((232, 232), Image.LANCZOS)
                canvas.paste(im, ((k % 2) * 240 + (240 - im.width) // 2,
                                  (k // 2) * 240 + (240 - im.height) // 2))
            canvas.save(cpath, 'JPEG', quality=88)
        elif imgs:
            im = flatten(Image.open(os.path.join(SRC, imgs[0])))
            im.thumbnail((460, 460), Image.LANCZOS)
            canvas = Image.new('RGB', (480, 480), (255, 255, 255))
            canvas.paste(im, ((480 - im.width) // 2, (480 - im.height) // 2))
            canvas.save(cpath, 'JPEG', quality=88)
        prices = [it['price'] for it in b['items']]
        bundle_synth.append(dict(brand='GS25', code=f'BUNDLE_{bi:02d}', img=f'bundle_{bi:02d}.jpg'))
        bundle_rows.append(dict(bi=bi, n=short_cond(b['cond']), c=b['cat'],
                                pmin=min(prices), pmax=max(prices), cnt=len(b['items']),
                                code=f'BUNDLE_{bi:02d}'))

    # 1) 사진이 있는 상품만 스프라이트 대상
    withphoto = []
    for row in d['products']:
        if row['img'] in d.get('placeholder', []):
            continue
        if not row.get('img') or not os.path.exists(os.path.join(SRC, row['img'])):
            continue
        withphoto.append(row)
    withphoto += [s for s in bundle_synth if os.path.exists(os.path.join(SRC, s['img']))]

    # 2) 시트
    sprite = {}
    sheets = 0
    for i in range(0, len(withphoto), GRID * GRID):
        chunk = withphoto[i:i + GRID * GRID]
        canvas = Image.new('RGB', (TILE * GRID, TILE * GRID), (255, 255, 255))
        for j, row in enumerate(chunk):
            im = flatten(Image.open(os.path.join(SRC, row['img'])))
            im.thumbnail((TILE - 8, TILE - 8), Image.LANCZOS)
            canvas.paste(im, ((j % GRID) * TILE + (TILE - im.width) // 2,
                              (j // GRID) * TILE + (TILE - im.height) // 2))
            sprite[(row['brand'], row['code'])] = (sheets, j % GRID, j // GRID)
        canvas.save(os.path.join(OUTIMG, f'sheet_{sheets:02d}.jpg'), 'JPEG', quality=QUAL, optimize=True)
        sheets += 1

    # 3) 앱 레코드
    rows = []
    for row in d['products']:
        if row.get('bgroup') is not None:
            continue
        rec = dict(b=row['brand'], n=row['disp'], p=row['price'], pr=row['promo'], c=row['cat'], tk=row['tab'])
        sp = sprite.get((row['brand'], row['code']))
        if sp:
            rec['s'], rec['x'], rec['y'] = sp
        if row.get('orig'): rec['o'] = row['orig']
        if row.get('unit'): rec['u'] = row['unit']
        if row.get('note'): rec['nt'] = row['note']
        if row.get('rate'): rec['r'] = row['rate']
        if row.get('isNew'): rec['nw'] = 1
        if row.get('likes'): rec['lk'] = row['likes']
        if row.get('rank'): rec['rk'] = row['rank']
        if row.get('gift'): rec['g'] = row['gift']
        if row.get('bundle'): rec['bu'] = short_cond(row['bundle'])
        if row.get('cross'): rec['cx'] = row['cross']['others']
        if row.get('pend'):
            rec['bs'] = row['pbegin']; rec['be'] = row['pend']; rec['bp'] = row.get('pbasis') or 'month'
        rows.append(rec)

    BUN = []
    for b, br in zip(BUNDLES, bundle_rows):
        members = []
        for it in b['items']:
            sp = sprite.get(('GS25', it['code']))
            members.append([it['name'], it['price'], it['cat']] + ([sp[0], sp[1], sp[2]] if sp else []))
        BUN.append(members)
        sp = sprite.get(('GS25', br['code']))
        rec = dict(b='GS25', n=br['n'], p=br['pmin'], pr='묶음', c=br['c'], tk='brand',
                   bg=1, bi=br['bi'], bn=br['cnt'], p2=br['pmax'])
        if sp:
            rec['s'], rec['x'], rec['y'] = sp
        rows.append(rec)

    collected = d.get('collected') or datetime.date.today().isoformat()
    dt = datetime.date.fromisoformat(collected)
    date_ko = f'{dt.month}월 {dt.day}일 {WEEK[dt.weekday()]}요일'
    collected_ko = dt.strftime('%Y.%m.%d')
    periods = d.get('periods') or {}

    # 3-1) 꿀조합 — 재료 가격·행사 여부를 **그날 수집분**에서 다시 계산한다(combos.json 은 상품 이름만 갖는다).
    #      행사가 바뀌면(예: 1월) 매일 빌드 때 그날 행사 상품·가격으로 자동으로 다시 맞춰진다.
    #      재료 하나라도 오늘 데이터에서 확인되지 않으면 그 조합은 오늘 화면에 싣지 않는다(build_combos.py).
    import build_all                      # noqa: E402  (cat_of 만 쓴다)
    import build_combos                   # noqa: E402
    combos, combo_skipped = build_combos.build(d, sprite, collected, build_all.cat_of)

    # 3-2) 꿀조합 재료 사진 — 행사 목록에 없는 정가 재료(주로 GS25·세븐 카탈로그)도 사진으로 채운다.
    #      기존 시트는 그대로 두고 **조합 재료 시트**를 뒤에 붙인다 → 파일 몇 개만 늘어난다.
    sheets_before = sheets
    sheets, combo_photos, combo_photo_fail = pack_combo_sheet(combos, sheets, collected)
    if combo_photos:
        print('꿀조합 재료 사진 %d개 → sheet_%02d~ (%s) · 사진 없음 %d개'
              % (combo_photos, sheets_before, ', '.join(f'sheet_{i:02d}' for i in range(sheets_before, sheets)),
                 len(combo_photo_fail)))
    print('꿀조합 %d개 · 지금 행사 재료가 있는 조합 %d개 · 보류 %d개'
          % (len(combos), sum(1 for c in combos if c['pm']), len(combo_skipped)))
    for cid, miss in combo_skipped:
        print('   보류', cid, '— 오늘 데이터에서 확인 안 된 재료:', ', '.join(miss))

    built_at = datetime.datetime.now().astimezone().strftime('%Y-%m-%dT%H:%M:%S%z')
    version = collected.replace('-', '') + '-' + datetime.datetime.now().strftime('%H%M')

    payload = dict(version=version, collected=collected, dateKo=date_ko, collectedKo=collected_ko,
                   builtAt=built_at, grid=GRID, tile=TILE, sheets=sheets,
                   counts=dict(total=len(rows), photo=len(sprite)),
                   products=rows, bundles=BUN, periods=periods, combos=combos)
    os.makedirs(SITE, exist_ok=True)
    json.dump(payload, open(os.path.join(SITE, 'data.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(SITE, 'version.txt'), 'w').write(f'{version} {built_at}\n')

    # 4) index.html — 템플릿의 데이터 부분만 fetch 로 바꾼다
    tpl = open(os.path.join(BASE, 'page2.template.html'), encoding='utf-8').read()
    html = (tpl.replace('__DATE_KO__', date_ko)
               .replace('__COLLECTED_KO__', collected_ko)
               .replace('const P = __PRODUCTS__;', 'let P = [];')
               .replace('const BUN = __BUNDLES__;   // 묶음 카드별 상품 목록 [[이름, 가격, 카테고리, 시트, x, y], ...]',
                        'let BUN = [];')
               .replace('const GRID = __GRID__;', f'const GRID = {GRID};')
               .replace('const PERIODS = __PERIODS__;   // 확인된 행사 기간만 들어 있다(없는 브랜드는 \'기간 미공개\')',
                        'let PERIODS = {};')
               .replace('const C = __COMBOS__;   // 꿀조합 — 재료 가격·행사는 빌드한 날 수집분에서 계산된 값',
                        'let C = [];')
               .replace('<span>상품 정보·이미지의 권리는 각 편의점 브랜드에 있으며, 매장 재고와 다를 수 있습니다.</span>',
                        '<span>상품 정보·이미지의 권리는 각 편의점 브랜드에 있으며, 매장 재고와 다를 수 있습니다.</span><br>'
                        '<span><a href="privacy.html" style="color:inherit;text-decoration:underline">개인정보처리방침</a></span>'))
    if '__PRODUCTS__' in html or '__PERIODS__' in html or '__COMBOS__' in html:
        print('WARN 템플릿 치환 누락 — 페이지가 빈 목록으로 뜰 수 있다')
    boot = '''
function boot(){
  normalizeState(); renderTabs(); renderChips(); renderGrid(); restoreViewScroll();
}
(async () => {
  try {
    const res = await fetch('data.json?v=' + Date.now(), {cache:'no-store'});
    const d = await res.json();
    P = d.products || []; BUN = d.bundles || []; PERIODS = d.periods || {}; C = d.combos || [];
    document.querySelectorAll('[data-collected]').forEach(e => e.textContent = d.collectedKo || '');
    applyMonthGuard(d.collected || '');   // 월초 재고 정리 셔터 — 지난달 데이터면 내려서 가린다(같은 달이면 안 내림)
  } catch (e) {
    const g = document.getElementById('grid');
    if (g) g.innerHTML = '<p style="padding:24px;line-height:1.7">데이터를 불러오지 못했어요.<br>' +
      '인터넷 연결을 확인한 뒤 새로고침해 주세요.<br><small>' + (e && e.message ? e.message : '') + '</small></p>';
    console.error(e);
    return;
  }
  normalizeState();
  renderTabs(); renderChips(); renderGrid();
  restoreViewScroll();   // 1.0.6 — 저장해 둔 스크롤 위치로 제자리 복원(데이터가 그려진 뒤)
})();
function inApp(){
  if (location.hash === '#app' || navigator.userAgent.indexOf('PosaengApp') >= 0) {
    document.documentElement.classList.add('in-app');
  }
}
inApp(); window.addEventListener('hashchange', inApp);
'''
    html = html.replace('normalizeState();\nrenderTabs(); renderChips(); renderGrid();\nrestoreViewScroll();\n</script>', boot + '</script>')
    if 'restoreViewScroll' not in html:
        print('WARN 템플릿 부트 치환 누락 — 데이터가 로드되지 않을 수 있다')
    # 앱 안에서는 웹 광고 자리를 숨긴다(네이티브 애드몹 배너가 대신 들어간다)
    html = html.replace('</style>',
                        '.in-app .adbar{display:none}\n'
                        '.in-app body{padding-bottom:env(safe-area-inset-bottom)}\n'
                        '</style>')
    open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8').write(html)

    # 5) 개인정보처리방침 · 아이콘
    for name in ('privacy.html', 'logo.png', 'icon-512.png', 'feature-1024x500.png'):
        src = os.path.join(ROOT, 'store', name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(SITE, name))
    size = sum(os.path.getsize(os.path.join(OUTIMG, f)) for f in os.listdir(OUTIMG))
    print(f'site: 상품 {len(rows)} · 사진 {len(sprite)} · 시트 {sheets} · 이미지 {size/1048576:.2f}MB '
          f'· 꿀조합 {len(combos)} · data.json {os.path.getsize(os.path.join(SITE, "data.json"))/1024:.0f}KB · version {version}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
