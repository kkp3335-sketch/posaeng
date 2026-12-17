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
    built_at = datetime.datetime.now().astimezone().strftime('%Y-%m-%dT%H:%M:%S%z')
    version = collected.replace('-', '') + '-' + datetime.datetime.now().strftime('%H%M')

    payload = dict(version=version, collected=collected, dateKo=date_ko, collectedKo=collected_ko,
                   builtAt=built_at, grid=GRID, tile=TILE, sheets=sheets,
                   counts=dict(total=len(rows), photo=len(sprite)),
                   products=rows, bundles=BUN, periods=periods)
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
               .replace('<span>상품 정보·이미지의 권리는 각 편의점 브랜드에 있으며, 매장 재고와 다를 수 있습니다.</span>',
                        '<span>상품 정보·이미지의 권리는 각 편의점 브랜드에 있으며, 매장 재고와 다를 수 있습니다.</span><br>'
                        '<span><a href="privacy.html" style="color:inherit;text-decoration:underline">개인정보처리방침</a></span>'))
    if '__PRODUCTS__' in html or '__PERIODS__' in html:
        print('WARN 템플릿 치환 누락 — 페이지가 빈 목록으로 뜬다')
    boot = '''
function boot(){
  renderTabs(); renderChips(); renderGrid();
}
(async () => {
  try {
    const res = await fetch('data.json?v=' + Date.now(), {cache:'no-store'});
    const d = await res.json();
    P = d.products || []; BUN = d.bundles || []; PERIODS = d.periods || {};
    document.querySelectorAll('[data-collected]').forEach(e => e.textContent = d.collectedKo || '');
  } catch (e) {
    const g = document.getElementById('grid');
    if (g) g.innerHTML = '<p style="padding:24px;line-height:1.7">데이터를 불러오지 못했어요.<br>' +
      '인터넷 연결을 확인한 뒤 새로고침해 주세요.<br><small>' + (e && e.message ? e.message : '') + '</small></p>';
    console.error(e);
    return;
  }
  renderTabs(); renderChips(); renderGrid();
})();
function inApp(){
  if (location.hash === '#app' || navigator.userAgent.indexOf('PosaengApp') >= 0) {
    document.documentElement.classList.add('in-app');
  }
}
inApp(); window.addEventListener('hashchange', inApp);
'''
    html = html.replace('renderTabs(); renderChips(); renderGrid();\n</script>', boot + '</script>')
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
          f'· data.json {os.path.getsize(os.path.join(SITE, "data.json"))/1024:.0f}KB · version {version}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
