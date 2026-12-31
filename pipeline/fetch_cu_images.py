#!/usr/bin/env python3
"""CU 상품 사진 내려받기 — collect_kr.py 가 적어 둔 img_url 을 그대로 쓴다.

CU 사진은 네이버클라우드 CDN(`tqklhszfkvzk6518638.edge.naverncp.com`)에 있어
**해외 IP(GitHub Actions 러너)에서도 정상 응답**한다(2026-12-12 셸에서 200 확인).
그래서 PDF 인쇄로 사진을 잘라내던 옛 방식을 쓰지 않는다 — 카드에서 읽은 이름과
사진 주소가 한 몸이라 사진이 다른 상품에 붙을 수 없다.

출력
  img_src/cu_<상품ID><ext>      240px 정사각 흰배경 JPEG
  research/cu_live/imgmap.json  {상품ID: 파일명}   ← build_all.load_cu 가 읽는다
  img_src/cu_imgmap.json        같은 내용의 사본 — img_src 캐시 안에 들어가 다음 빌드가 재사용한다
"""
import io
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
RES = os.path.join(ROOT, 'research')
SRC = os.path.join(ROOT, 'img_src')
COLLECT = os.path.join(RES, 'cu_live', 'collect.json')
IDX = os.path.join(RES, 'cu_live', 'imgmap.json')
SIZE = 240
UA = {'User-Agent': 'Mozilla/5.0'}


def flatten(im):
    """투명 PNG 는 흰 배경에 올린다 — 검게 나오면 상품이 안 보인다."""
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
    if min(im.size) < 40:
        return False
    s = SIZE / max(im.size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    canvas = Image.new('RGB', (SIZE, SIZE), 'white')
    canvas.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
    canvas.save(path, 'JPEG', quality=88)
    return True


def main():
    if not os.path.exists(COLLECT):
        print('CU 수집 파일 없음:', COLLECT)
        return 1
    data = json.load(open(COLLECT))
    os.makedirs(SRC, exist_ok=True)
    # 인덱스는 research/cu_live/imgmap.json (build_all 이 읽는다) + img_src/cu_imgmap.json 사본 두 곳에 쓴다.
    #   img_src 는 Actions 캐시에 통째로 저장되는 폴더라, 워크플로 캐시 path 를 안 고쳐도
    #   다음 빌드가 이 사본을 읽어 이미 받은 사진 1,600여 장을 다시 받지 않는다.
    cache_idx = os.path.join(SRC, 'cu_imgmap.json')
    idx = {}
    for p in (IDX, cache_idx):          # 사본을 먼저? 순서 무관 — 둘 다 합친다(imgmap 쪽이 더 새로울 수 있다)
        try:
            if os.path.exists(p):
                d = json.load(open(p))
                if isinstance(d, dict):
                    idx.update(d)
        except Exception:
            continue

    def save_idx():
        os.makedirs(os.path.dirname(IDX), exist_ok=True)
        json.dump(idx, open(IDX, 'w'), ensure_ascii=False)
        try:
            json.dump(idx, open(cache_idx, 'w'), ensure_ascii=False)
        except Exception as e:
            print('  [!] img_src/cu_imgmap.json 사본을 쓰지 못했습니다:', str(e)[:60], flush=True)

    jobs = []
    for it in data.get('items') or []:
        pid = str(it.get('id') or '')
        url = it.get('img_url') or ''
        if not pid or not url:
            continue
        name = f'cu_{pid}.jpg'
        if pid in idx and os.path.exists(os.path.join(SRC, idx[pid])):
            continue
        jobs.append((pid, url, name))
    print(f'CU 사진 대상 {len(jobs)}건 (이미 있음 {len(idx)})', flush=True)

    def work(job):
        pid, url, name = job
        last = None
        for attempt in range(3):            # 타임아웃·순간 오류는 백오프(1.5·3·4.5초)로 3번까지 다시 받는다
            try:
                req = urllib.request.Request(url, headers=UA)
                raw = urllib.request.urlopen(req, timeout=40).read()
            except Exception as e:
                last = f'HTTP {str(e)[:40]}'
                time.sleep(1.5 * (attempt + 1))
                continue
            try:
                tmp = os.path.join(SRC, name + '.part')
                if square(raw, tmp):
                    os.replace(tmp, os.path.join(SRC, name))
                    return pid, name, None
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            except Exception as e:
                return pid, None, f'IMG {str(e)[:40]}'
            return pid, None, 'small'
        return pid, None, last

    ok = bad = 0
    fails = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for i, (pid, name, err) in enumerate(ex.map(work, jobs), 1):
            if name:
                idx[pid] = name
                ok += 1
            else:
                bad += 1
                fails.append((pid, err))
            if i % 300 == 0:
                save_idx()
                print(f'  {i}/{len(jobs)} ok {ok} fail {bad}', flush=True)
    save_idx()
    print('CU 사진 새로 받음', ok, '· 실패', bad, '· 총', len(idx))
    for f in fails[:10]:
        print('  fail', f)
    return 0


if __name__ == '__main__':
    sys.exit(main())
