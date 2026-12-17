#!/usr/bin/env python3
"""세븐일레븐 목록 → seven_rows.json (+ 사진) — 자동 수집분으로 조립.

입력
  research/seven_live/collect.json        collect_kr.py: 상품코드·이름·가격·행사·원가·증정품
  research/seven_live/seven_catalog.json  collect_kr.py: 앱 카탈로그(이름 → 사진 파일)
출력
  img_src/seven_api/svapi_<정규화이름>.jpg   240px 정사각 흰배경
  research/seven_live/api_shots.json        {정규화 이름: 파일}
  research/seven_live/seven_rows.json       build_all.py / recon_site.py 가 읽는다

사진 경로
  목록 사진(/upload/product/...)은 www.7-eleven.co.kr 이라 해외에서 막힌다.
  카탈로그 사진 파일명은 static.7-elevenapp.co.kr/products/images/<파일> 로 **해외 200**.
  그래서 카탈로그(이름→파일)로 잇고, 짝이 없으면 사진 없이 둔다(지어내지 않는다).

짝짓기 규칙(옛 seven_api_shots.py 와 같다)
  정규화 이름 완전 일치 → 접두어 일치(10자 이상·후보 1개·가격까지 같을 때만)
  목록 이름이 20자에서 잘려 오므로 접두어 규칙이 필요하다.
"""
import io
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
RES = os.path.join(ROOT, 'research')
LIVE = os.path.join(RES, 'seven_live')
SRC = os.path.join(ROOT, 'img_src')
OUT = os.path.join(SRC, 'seven_api')
IDX = os.path.join(LIVE, 'api_shots.json')
ROWS = os.path.join(LIVE, 'seven_rows.json')
COLLECT = os.path.join(LIVE, 'collect.json')
CAT = os.path.join(LIVE, 'seven_catalog.json')
IMG = 'https://static.7-elevenapp.co.kr/products/images/'
SIZE = 240
MIN_SIDE = 60
UA = {'User-Agent': 'Mozilla/5.0'}


def norm(s):
    return re.sub(r'\s+', '', s or '')


def flatten(im):
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, 'white')
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert('RGB')


def square(raw, path):
    im = Image.open(io.BytesIO(raw))
    im.draft('RGB', (SIZE * 2, SIZE * 2))
    im = flatten(im)
    if min(im.size) < MIN_SIDE:
        return False
    s = SIZE / max(im.size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    canvas = Image.new('RGB', (SIZE, SIZE), 'white')
    canvas.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
    canvas.save(path, 'JPEG', quality=88)
    return True


def load_catalog():
    if not os.path.exists(CAT):
        return []
    d = json.load(open(CAT))
    if isinstance(d, dict):
        return d.get('catalog') or d.get('items') or []
    return d


def build_map(cat, names, price):
    """정규화 이름 → 카탈로그 행. 완전 일치 우선, 접두어는 유일 + 가격 같을 때만."""
    byname = {}
    for c in cat:
        k = norm(c.get('name'))
        if k:
            byname.setdefault(k, []).append(c)
    m = {}
    for k in names:
        if k in byname:
            m[k] = byname[k][0]
            continue
        hits = [ck for ck in byname if len(ck) >= 10 and (k.startswith(ck) or ck.startswith(k))]
        if len(hits) == 1:
            c = byname[hits[0]][0]
            cp = c.get('price')
            if cp and price.get(k) and int(cp) != int(price[k]):
                continue            # 4입/낱개처럼 다른 상품을 잡는다 — 사진 없이 둔다
            m[k] = c
    return m


def main():
    if not os.path.exists(COLLECT):
        print('세븐 수집 파일 없음:', COLLECT)
        return 1
    data = json.load(open(COLLECT))
    items = data.get('items') or []
    os.makedirs(OUT, exist_ok=True)
    idx = json.load(open(IDX)) if os.path.exists(IDX) else {}
    cat = load_catalog()
    names, price = {}, {}
    for it in items:
        k = norm(it.get('name'))
        if k and k not in names:
            names[k] = it
            price[k] = it.get('price')
    m = build_map(cat, set(names), price)
    print(f'세븐 카탈로그 {len(cat)}건 · 목록 이름 {len(names)}· 사진 짝 {len(m)}', flush=True)

    jobs = []
    for k, c in m.items():
        fn = c.get('imgFile') or (f"{c['smCd']}.jpg" if c.get('smCd') else '')
        if not fn:
            continue
        path = os.path.join(OUT, f'svapi_{k[:40]}.jpg')
        if os.path.exists(path):
            idx[k] = os.path.basename(path)
            continue
        jobs.append((k, fn))

    def work(job):
        k, fn = job
        path = os.path.join(OUT, f'svapi_{k[:40]}.jpg')
        try:
            req = urllib.request.Request(IMG + fn, headers=UA)
            raw = urllib.request.urlopen(req, timeout=40).read()
        except Exception as e:
            return k, None, f'HTTP {str(e)[:30]}'
        try:
            if square(raw, path):
                return k, os.path.basename(path), None
        except Exception as e:
            return k, None, f'IMG {str(e)[:30]}'
        return k, None, 'small'

    ok = bad = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for i, (k, fn, err) in enumerate(ex.map(work, jobs), 1):
            if fn:
                idx[k] = fn
                ok += 1
            else:
                bad += 1
            if i % 400 == 0:
                json.dump(idx, open(IDX, 'w'), ensure_ascii=False)
                print(f'  {i}/{len(jobs)} ok {ok} fail {bad}', flush=True)
    json.dump(idx, open(IDX, 'w'), ensure_ascii=False)
    print('세븐 사진 새로 받음', ok, '· 실패', bad, '· 인덱스', len(idx))

    rows, withimg = [], 0
    for it in items:
        k = norm(it.get('name'))
        img = idx.get(k, '')
        if img:
            withimg += 1
        rows.append(dict(code=it.get('code') or f"7eleven:{k}:{it.get('price')}",
                         name=(it.get('name') or '').strip(), price=int(it.get('price') or 0),
                         promo=it.get('promo') or '', orig=it.get('orig'),
                         gift=it.get('gift') or '', img=img,
                         isNew=bool(it.get('isNew')), likes=it.get('likes') or 0))
    json.dump(rows, open(ROWS, 'w'), ensure_ascii=False)
    print(f'세븐 행 {len(rows)}건 (사진 {withimg}건) → {os.path.relpath(ROWS, ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
