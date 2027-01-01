#!/usr/bin/env python3
"""세븐일레븐 목록 → seven_rows.json (+ 사진) — 자동 수집분으로 조립.

입력
  research/seven_live/collect.json        collect_kr.py: 상품코드·이름·가격·행사·원가·증정품
  research/seven_live/seven_catalog.json  collect_kr.py: 앱 카탈로그(이름 → 사진 파일)
출력
  img_src/seven_api/svapi_<정규화이름앞40>.jpg   240px 정사각 흰배경 (없는 것만 새로 내려받는다)
  research/seven_live/api_shots.json        {정규화 이름: 파일}
  research/seven_live/seven_rows.json       build_all.py / recon_site.py 가 읽는다

사진 경로
  목록 사진(/upload/product/...)은 www.7-eleven.co.kr 이라 해외에서 막힌다.
  카탈로그 사진은 static.7-elevenapp.co.kr/products/images/<파일> 인데, 2026-12-31부터 이 CDN 도
  해외 IP 에는 403(Imperva)을 돌려준다 → 한국 IP PC 가 collect_kr.py --fetch-seven-api-images 로
  img_src/seven_api/ 에 미리 받아 커밋해 둔다. 여기서는 **이미 있는 파일(캐시 또는 커밋본)을
  그대로 인덱스로 재사용**하고, 없는 것만 내려받아 본다(실패하면 사진 없이 둔다 — 지어내지 않는다).
  우선순위: seven_api(앱 카탈로그) → seven_web(PC 가 한국 IP 로 받아 둔 공식 사이트 사진, img_src/seven_web/)
            → 나중에 build_all 이 CU·GS25 사진 교차 매칭으로 빈칸만 마지막에 채운다.

짝짓기 규칙(옛 seven_api_shots.py 와 같다)
  정규화 이름 완전 일치 → 접두어 일치(10자 이상·후보 1개·가격까지 같을 때만)
  목록 이름이 20자에서 잘려 오므로 접두어 규칙이 필요하다.
"""
import glob
import io
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from collect_kr import seven_web_name, seven_api_name
from name_twin import TwinIndex, VolumeGuard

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


def discount_rate(orig, price):
    """취소선 정가(orig)와 할인가(price) → 할인율(%). GS25 처럼 반올림(half-up) 한다.

    세븐 '할인' 탭은 2027-01-01 전까지 파서 버그로 orig 가 전건 null 이라 할인율이 없었다 —
    파서를 고친 뒤에도 이 계산이 있어야 앱에 '% 할인' 배지·할인율이 뜬다.
    """
    try:
        orig, price = int(orig or 0), int(price or 0)
    except Exception:
        return None
    if orig > price > 0:
        return int((orig - price) * 100 / orig + 0.5)
    return None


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


def _api_path(k):
    """img_src/seven_api/ 사진 파일 경로 — 새 이름(윈도우 안전: seven_api_name) 먼저, 옛 이름 그대로도 찾는다.

    PC(윈도우)가 이름에 `*` 가 든 상품을 받을 때는 `_` 로 바꿔 저장하므로 두 이름을 다 본다.
    있으면 그 파일을 그대로 인덱스에 재사용한다(다시 안 받는다 — 해외 IP 403 회피).
    """
    p = os.path.join(OUT, seven_api_name(k))
    if os.path.exists(p):
        return p
    legacy = os.path.join(OUT, f'svapi_{str(k or "")[:40]}.jpg')
    return legacy if os.path.exists(legacy) else p


def _fetched_at(d):
    """카탈로그 파일의 수집 시각 문자열('YYYY-MM-DD HH:MM:SS'). 없으면 ''. """
    if isinstance(d, dict):
        return str(d.get('fetched_at') or '')
    return ''


def _cat_date(path, d):
    """카탈로그의 수집일(YYYY-MM-DD): fetched_at(있으면) → 파일 이름의 _YYYYMMDD → ''. """
    if isinstance(d, dict):
        fa = _fetched_at(d)
        if re.match(r'\d{4}-\d{2}-\d{2}', fa):
            return fa[:10]
    m = re.search(r'seven_catalog_(\d{8})', os.path.basename(path))
    if m:
        y = m.group(1)
        return f'{y[:4]}-{y[4:6]}-{y[6:]}'
    return ''


def _read_json(path, raw=None):
    try:
        if raw is None:
            raw = open(path, encoding='utf-8').read()
        return json.loads(raw), raw
    except Exception:
        return None, None


def load_catalog():
    """research/seven_live/seven_catalog*.json 중 가장 새 수집일의 카탈로그 → 항목 목록.

    · seven_catalog.json          — PC collect_kr.py 가 매일 덮어쓰는 파일(수집일은 fetched_at)
    · seven_catalog_YYYYMMDD.json — 파일 이름에 수집일이 박힌 저장분(2026-12-18 추가)
    Actions 는 체크아웃 뒤 캐시(actions/cache)를 덮어쓰는데, 캐시에 든 seven_catalog.json 이
    방금 PC 가 푸시한 것보다 낡을 수 있다. 그래서 git HEAD 의 것과 비교해 더 새 쪽을 쓰고,
    HEAD 가 새로우면 그 내용으로 되돌려 둔다.
    """
    cur, cur_raw = _read_json(CAT)
    head, head_raw = None, None
    try:
        import subprocess
        rel = os.path.relpath(CAT, ROOT).replace(os.sep, '/')
        r = subprocess.run(['git', '-C', ROOT, 'show', f'HEAD:{rel}'],
                           capture_output=True, timeout=20)
        if r.returncode == 0 and r.stdout:
            head_raw = r.stdout.decode('utf-8')
            head, head_raw = _read_json(CAT, head_raw)
    except Exception:
        head, head_raw = None, None
    if head is not None and (cur is None or _fetched_at(head) > _fetched_at(cur)):
        os.makedirs(os.path.dirname(CAT), exist_ok=True)
        open(CAT, 'w', encoding='utf-8').write(head_raw)
        print(f'세븐 카탈로그: 캐시본({_fetched_at(cur) or "날짜 없음"})보다 저장소본({_fetched_at(head)})이 새로워 저장소본을 쓴다', flush=True)
        cur = head

    cands = []
    if cur is not None:
        cands.append((_cat_date(CAT, cur), 1, cur))
    for p in sorted(glob.glob(os.path.join(LIVE, 'seven_catalog_*.json'))):
        d, _ = _read_json(p)
        if d is not None:
            cands.append((_cat_date(p, d), 0, d))
    if not cands:
        return []
    best = max(cands, key=lambda x: (x[0], x[1]))
    d = best[2]
    if isinstance(d, dict):
        return d.get('catalog') or d.get('items') or []
    return d


def build_map(cat, names, price):
    """정규화 이름 → 카탈로그 행. 완전 일치 → 표기만 다른 이름 → 접두어(유일 + 가격 같을 때만).

    표기만 다른 이름(name_twin 1등급: `컵티라미수 100ml` ↔ `하겐)컵티라미수100ml`,
    `New비비고…` ↔ `CJ)비비고…`)까지 잇는다. 2등급 이상(캔·병 표기, 어순만 다름, 한쪽만 숫자 빠짐)은
    가격까지 같을 때만. 한쪽만 숫자가 빠진 경우(7·8등급)는 같은 핵심 단어에 용량이 다른 후보가 여럿이면
    (VolumeGuard) 애매하므로 잇지 않는다. 후보 이름이 서로 다르면 잇지 않는다.
    """
    byname = {}
    for c in cat:
        k = norm(c.get('name'))
        if k:
            byname.setdefault(k, []).append(c)
    twin = TwinIndex()
    for c in cat:
        if c.get('name'):
            twin.add(c['name'], c)
    guard = VolumeGuard([c.get('name') for c in cat if c.get('name')] + list(names))
    m = {}
    for k in names:
        if k in byname:
            m[k] = byname[k][0]
            continue
        got = []
        for c, lv in twin.lookup(k, price.get(k)):
            if lv >= 2 and (c.get('price') is None or price.get(k) is None
                            or int(c['price']) != int(price[k])):
                continue            # 캔·병·어순·숫자 빠짐은 가격까지 같아야 같은 상품으로 본다
            if lv >= 7 and guard.ambiguous(k):
                continue            # 같은 핵심 단어의 다른 용량 후보가 여럿이면 어느 것인지 애매하다
            got.append((c, lv))
        if got:
            base = [x for x in got if x[1] <= 4]
            pool = base or got
            best = min(lv for _, lv in pool)
            pick = _pick_same([c for c, lv in pool if lv == best], price.get(k))
            if pick is not None:
                m[k] = pick
                continue
        hits = [ck for ck in byname if len(ck) >= 10 and (k.startswith(ck) or ck.startswith(k))]
        if len(hits) == 1:
            c = byname[hits[0]][0]
            cp = c.get('price')
            if cp and price.get(k) and int(cp) != int(price[k]):
                continue            # 4입/낱개처럼 다른 상품을 잡는다 — 사진 없이 둔다
            m[k] = c
    return m


def _pick_same(cands, pr):
    """표기만 다른 후보 중 하나 — 같은 가격이 먼저, 후보 이름이 서로 다르면 잇지 않는다."""
    if not cands:
        return None
    same_price = [c for c in cands if pr is not None and c.get('price') is not None
                  and int(c['price']) == int(pr)]
    pool = same_price or cands
    if len({norm(c.get('name')) for c in pool}) > 1:
        return None
    return sorted(pool, key=lambda c: (c.get('price') != pr, c.get('imgFile') or '',
                                       c.get('name') or ''))[0]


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
        path = _api_path(k)
        if os.path.exists(path):
            idx[k] = os.path.basename(path)      # 이미 있는 파일(캐시 또는 PC 가 커밋한 것) — 그대로 재사용, 다운로드 안 함
            continue
        jobs.append((k, fn))

    def work(job):
        k, fn = job
        path = os.path.join(OUT, seven_api_name(k))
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

    webdir = os.path.join(SRC, 'seven_web')
    rows, withimg, withweb, withtwin = [], 0, 0, 0
    for it in items:
        k = norm(it.get('name'))
        img = idx.get(k, '')
        cand = m.get(k)
        # 카탈로그 이름이 목록 이름과 '표기까지' 같은지 — 다르면(표기 차이로 이은 짝) 공식 사이트 사진이 더 정확하다
        exact = cand is not None and norm(cand.get('name') or '') == k
        wfn = seven_web_name(it)
        web = os.path.join(webdir, wfn)
        has_web = os.path.exists(web) and os.path.getsize(web) > 0
        if img and exact:
            img = 'seven_api/' + img      # 파일은 img_src/seven_api/ 에 있다 — build_site 가 img_src 기준으로 읽는다
            withimg += 1
        elif has_web:
            # PC(한국 IP)가 받아 둔 세븐 공식 사진 — 그 상품코드의 사진이라 표기 차이 짝보다 정확하다
            img = 'seven_web/' + wfn
            withimg += 1
            withweb += 1
        elif img:
            img = 'seven_api/' + img
            withimg += 1
            withtwin += 1
        rows.append(dict(code=it.get('code') or f"7eleven:{k}:{it.get('price')}",
                         name=(it.get('name') or '').strip(), price=int(it.get('price') or 0),
                         promo=it.get('promo') or '', orig=it.get('orig'),
                         rate=discount_rate(it.get('orig'), it.get('price')),
                         gift=it.get('gift') or '', img=img,
                         isNew=bool(it.get('isNew')), likes=it.get('likes') or 0))
    json.dump(rows, open(ROWS, 'w'), ensure_ascii=False)
    print(f'세븐 행 {len(rows)}건 (사진 {withimg}건 · 공식웹 {withweb}건 · 표기차이 짝 {withtwin}건) → {os.path.relpath(ROWS, ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
