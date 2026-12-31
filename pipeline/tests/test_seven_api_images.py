#!/usr/bin/env python3
"""세븐 사진 한국 IP PC 수집 + CU 캐시 + 셔터 로프 회귀 테스트 (2027-01-01).

    python3 pipeline/tests/test_seven_api_images.py

무엇을 지키나
  1) collect_kr.py --fetch-seven-api-images
     · static.7-elevenapp.co.kr(앱 CDN)에서 img_src/seven_api/ 로 천천히 받는다(동시 3, 실패 시 백오프 3회 재시도)
     · 짝짓기는 build_seven_rows.build_map 그대로 — 억지 매칭·가격 불일치 금지(캔 표기 차이 + 가격 다르면 안 받는다)
     · 이미 있는 파일은 다시 받지 않는다 · GITHUB_ACTIONS 에서는 스스로 건너뛴다
     · 파일명은 build_seven_rows 와 같은 seven_api_name() — 윈도우에서 못 쓰는 '*' 는 '_' 로 바꾼다
  2) collect_kr.py --fetch-seven-images
     · 카탈로그 짝이 있어도 img_src/seven_api/ 에 사진 파일이 '실제로' 없으면 공식 사이트 사진(img_path)을 받는다
     · 사진 파일이 실제로 있으면(카탈로그 사진으로 충분) 건너뛴다
  3) build_seven_rows.py
     · img_src/seven_api/ 에 이미 커밋된 파일은 내려받지 않고 그대로 인덱스로 재사용한다
     · 옛 이름(svapi_<이름40>, '*' 그대로) 파일도 찾는다
     · actions/cache restore·save 양쪽 path 에 img_src 폴더가 들어가고, 그 안의 cu_imgmap.json 사본을
       fetch_cu_images.py 가 읽고 쓴다(워크플로 캐시 path 를 안 고쳐도 CU 사진을 재사용한다)
  5) pipeline/fetch_cu_images.py
     · 이미 있는 파일(idx + 파일 실존)은 다시 안 받는다 · 타임아웃은 3회까지 재시도한다
  6) pc/collect_daily.ps1
     · -ImagesOnly 스위치 · --fetch-seven-api-images 단계가 --fetch-seven-images 보다 먼저
     · img_src/seven_api 를 git add 경로에 포함
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time as _time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.normpath(os.path.join(HERE, '..'))
ROOT = os.path.normpath(os.path.join(PIPE, '..'))
sys.path.insert(0, PIPE)

from PIL import Image  # noqa: E402

import collect_kr        # noqa: E402
import build_seven_rows as bs   # noqa: E402
import fetch_cu_images   # noqa: E402

fails = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        fails.append(msg)


def jpeg_bytes(color=(200, 80, 40), size=(300, 300)):
    buf = io.BytesIO()
    Image.new('RGB', size, color).save(buf, 'JPEG')
    return buf.getvalue()


GOOD_JPG = jpeg_bytes()


class FakeResp:
    def __init__(self, raw):
        self.raw = raw
        self.headers = {}

    def read(self):
        return self.raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeTime:
    def __init__(self):
        self.sleeps = []

    def sleep(self, s):
        self.sleeps.append(s)


def item(name, price, code, img_path='', promo='1+1'):
    return {'code': code, 'name': name, 'price': price, 'orig': None, 'gift': '',
            'img_path': img_path, 'isNew': False, 'promo': promo}


# ───────────────────────── 1) seven_api_name / seven_api_file ─────────────────────────
def test_names():
    print('[1] seven_api_name — build_seven_rows 와 같은 파일명 · 윈도우 안전')
    k = '테스트사과500ml'
    check(collect_kr.seven_api_name(k) == f'svapi_{k[:40]}.jpg', '보통 이름은 svapi_<이름40>.jpg 그대로')
    check(collect_kr.seven_api_name('PB)키친타올150매*4롤') == 'svapi_PB)키친타올150매_4롤.jpg',
          "'*' 는 '_' 로 (윈도우 파일 이름)")
    check(collect_kr.seven_api_name('a/b:c*d?e"f<g>h|i') == 'svapi_a_b_c_d_e_f_g_h_i.jpg',
          '윈도우 금지 문자 전부 치환')
    check(len(collect_kr.seven_api_name('가' * 60)) == len('svapi_') + 40 + len('.jpg'),
          '이름은 앞 40자까지')


# ───────────────────────── 2) --fetch-seven-api-images ─────────────────────────
def test_fetch_api_images():
    print('[2] fetch_seven_api_images — 엄격 짝짓기·재시도·이미 있으면 건너뜀')
    tmp = tempfile.mkdtemp(prefix='posaeng-api-')
    res, api_dir = os.path.join(tmp, 'research'), os.path.join(tmp, 'img_src', 'seven_api')
    os.makedirs(os.path.join(res, 'seven_live'), exist_ok=True)
    os.makedirs(api_dir, exist_ok=True)
    items = [
        item('테스트사과500ml', 1000, '000001'),                     # 정확 일치 → 받는다
        item('테스트우유1000ml', 2500, '000002'),                     # 정확 일치지만 다운로드 실패 → 3회 재시도
        item('테스트콜라500ml', 1500, '000003'),                       # 카탈로그 '테스트콜라500ml캔' 2000원 → 가격 다름 → 금지
        item('이미받은상품300ml', 900, '000004'),                      # 파일이 이미 있다 → 안 받는다
    ]
    cat = [
        {'name': '테스트사과500ml', 'imgFile': 'apple.jpg', 'price': 1000},
        {'name': '테스트우유1000ml', 'imgFile': 'milk.jpg', 'price': 2500},
        {'name': '테스트콜라500ml캔', 'imgFile': 'cola.jpg', 'price': 2000},
        {'name': '이미받은상품300ml', 'imgFile': 'done.jpg', 'price': 900},
    ]
    json.dump({'source': 'seven', 'collected': '2027-01-01', 'ok': True, 'items': items},
              open(os.path.join(res, 'seven_live', 'collect.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    with open(os.path.join(api_dir, 'svapi_이미받은상품300ml.jpg'), 'wb') as f:
        f.write(GOOD_JPG)

    calls = []

    def fake_urlopen(req, timeout=30):
        url = req.full_url if hasattr(req, 'full_url') else str(req)
        calls.append(url)
        if url.endswith('/milk.jpg'):
            raise urllib.error.URLError('HTTP Error 403: Forbidden')
        return FakeResp(GOOD_JPG)

    orig = (collect_kr.RES, collect_kr.SV_API_DIR, collect_kr.time, collect_kr._pillow,
            bs.load_catalog, urllib.request.urlopen)
    ft = FakeTime()
    try:
        collect_kr.RES, collect_kr.SV_API_DIR = res, api_dir
        collect_kr.time = ft
        collect_kr._pillow = lambda: Image
        bs.load_catalog = lambda: cat
        urllib.request.urlopen = fake_urlopen
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = collect_kr.fetch_seven_api_images()
        out = buf.getvalue()
    finally:
        (collect_kr.RES, collect_kr.SV_API_DIR, collect_kr.time, collect_kr._pillow,
         bs.load_catalog, urllib.request.urlopen) = orig

    check(rc == 0, f'종료 코드 0 ({rc})')
    check(os.path.exists(os.path.join(api_dir, 'svapi_테스트사과500ml.jpg')),
          '정확 일치 상품은 받아서 img_src/seven_api/ 에 저장')
    check(not os.path.exists(os.path.join(api_dir, 'svapi_테스트콜라500ml.jpg')),
          "가격이 다른 '캔' 표기 상품(1500 vs 2000)은 받지 않는다 — 억지 매칭 금지")
    check(not any('cola.jpg' in u for u in calls), '  그 상품은 요청조차 하지 않는다')
    check(not os.path.exists(os.path.join(api_dir, 'svapi_이미받은상품300ml.jpg.part')),
          '이미 있는 파일은 다시 받지 않는다(요청 0)')
    check(not any('done.jpg' in u for u in calls), '  이미 있는 파일 — 요청 없음')
    milk_calls = [u for u in calls if u.endswith('/milk.jpg')]
    check(len(milk_calls) == 3, f'실패하면 3회까지 재시도 ({len(milk_calls)}회)')
    check(ft.sleeps[:2] == [1.5, 3.0], f'백오프 1.5·3초 ({ft.sleeps[:2]})')
    check('새로 받음 1 · 실패 1' in out, f'결과 요약 로그 ({out.strip().splitlines()[-2] if out.strip() else ""})')
    check(all(u.startswith('https://static.7-elevenapp.co.kr/products/images/') for u in calls),
          '요청 주소는 static.7-elevenapp.co.kr 뿐')

    # GITHUB_ACTIONS 에서는 스스로 건너뛴다
    calls.clear()
    os.environ['GITHUB_ACTIONS'] = 'true'
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc2 = collect_kr.fetch_seven_api_images()
    finally:
        os.environ.pop('GITHUB_ACTIONS', None)
    check(rc2 == 0 and not calls and 'GITHUB_ACTIONS' in buf.getvalue(),
          'GITHUB_ACTIONS 환경에서는 실행하지 않는다(요청 0)')
    shutil.rmtree(tmp, ignore_errors=True)


# ───────────────────────── 3) --fetch-seven-images 카탈로그 커버 완화 ─────────────────────────
def test_fetch_web_images():
    print('[3] fetch_seven_images — 앱 사진 파일이 실제로 없으면 공식 사진도 받는다')
    tmp = tempfile.mkdtemp(prefix='posaeng-web-')
    res = os.path.join(tmp, 'research')
    web_dir, api_dir = os.path.join(tmp, 'img_src', 'seven_web'), os.path.join(tmp, 'img_src', 'seven_api')
    os.makedirs(os.path.join(res, 'seven_live'), exist_ok=True)
    os.makedirs(web_dir, exist_ok=True)
    os.makedirs(api_dir, exist_ok=True)
    items = [
        item('카탈로그사진있음500ml', 1000, '100001', '/upload/product/1/a.jpg'),   # 카탈로그+파일 있음 → 건너뜀
        item('카탈로그짝만있음500ml', 1000, '100002', '/upload/product/1/b.jpg'),   # 짝은 있으나 파일 없음 → 공식 사진
        item('카탈로그짝경로없음500ml', 1000, '100003', ''),                        # 짝만 있고 img_path 없음 → 못 받음
        item('카탈로그밖상품500ml', 1000, '100004', '/upload/product/1/d.jpg'),     # 카탈로그 밖 → 공식 사진
    ]
    cat = [{'name': '카탈로그사진있음500ml', 'price': 1000}, {'name': '카탈로그짝만있음500ml', 'price': 1000},
           {'name': '카탈로그짝경로없음500ml', 'price': 1000}]
    json.dump({'source': 'seven', 'collected': '2027-01-01', 'ok': True, 'items': items},
              open(os.path.join(res, 'seven_live', 'collect.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    with open(os.path.join(api_dir, 'svapi_카탈로그사진있음500ml.jpg'), 'wb') as f:
        f.write(GOOD_JPG)

    calls = []

    def fake_urlopen(req, timeout=30):
        url = req.full_url if hasattr(req, 'full_url') else str(req)
        calls.append(url)
        return FakeResp(GOOD_JPG)

    orig = (collect_kr.RES, collect_kr.SV_WEB_DIR, collect_kr.SV_API_DIR, collect_kr.time,
            collect_kr._pillow, collect_kr.load_latest_catalog, urllib.request.urlopen)
    try:
        collect_kr.RES, collect_kr.SV_WEB_DIR, collect_kr.SV_API_DIR = res, web_dir, api_dir
        collect_kr.time = FakeTime()
        collect_kr._pillow = lambda: Image
        collect_kr.load_latest_catalog = lambda: cat
        urllib.request.urlopen = fake_urlopen
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            collect_kr.fetch_seven_images()
        out = buf.getvalue()
    finally:
        (collect_kr.RES, collect_kr.SV_WEB_DIR, collect_kr.SV_API_DIR, collect_kr.time,
         collect_kr._pillow, collect_kr.load_latest_catalog, urllib.request.urlopen) = orig

    check(os.path.exists(os.path.join(web_dir, 'svweb_100002.jpg')),
          '카탈로그 짝은 있으나 seven_api 파일이 없으면 공식 사이트 사진을 받는다')
    check(os.path.exists(os.path.join(web_dir, 'svweb_100004.jpg')), '카탈로그 밖 상품도 공식 사진을 받는다')
    check(not os.path.exists(os.path.join(web_dir, 'svweb_100001.jpg')),
          'seven_api 파일이 실제로 있으면 공식 사진은 건너뛴다')
    check(not any('a.jpg' in u for u in calls), '  건너뛴 상품은 요청 없음')
    check(not os.path.exists(os.path.join(web_dir, 'svweb_100003.jpg')), 'img_path 없는 상품은 못 받는다')
    check('카탈로그 짝만 있고 사진 파일 없음' in out, '로그에 "짝만 있고 파일 없음" 건수를 남긴다')
    shutil.rmtree(tmp, ignore_errors=True)


# ───────────────────────── 4) build_seven_rows — 커밋된 파일 재사용 ─────────────────────────
def test_build_reuse():
    print('[4] build_seven_rows — img_src/seven_api/ 에 있는 파일은 다운로드 없이 재사용')
    tmp = tempfile.mkdtemp(prefix='posaeng-rows-')
    out_dir = os.path.join(tmp, 'img_src', 'seven_api')
    os.makedirs(out_dir, exist_ok=True)
    web_dir = os.path.join(tmp, 'img_src', 'seven_web')
    os.makedirs(web_dir, exist_ok=True)
    items = [
        item('새이름상품100ml', 1000, '200001'),
        item('PB)키친타올150매*4롤', 1000, '200002'),
        item('사진없는상품100ml', 1000, '200003'),
    ]
    cat = [{'name': '새이름상품100ml', 'imgFile': 'new.jpg', 'price': 1000},
           {'name': 'PB)키친타올150매*4롤', 'imgFile': 'towel.jpg', 'price': 1000}]
    collect_p = os.path.join(tmp, 'collect.json')
    json.dump({'items': items}, open(collect_p, 'w', encoding='utf-8'), ensure_ascii=False)
    # 새 이름(윈도우 안전) 파일 1개 + 옛 이름('*' 그대로) 파일 1개
    with open(os.path.join(out_dir, 'svapi_새이름상품100ml.jpg'), 'wb') as f:
        f.write(GOOD_JPG)
    with open(os.path.join(out_dir, 'svapi_PB)키친타올150매*4롤.jpg'), 'wb') as f:
        f.write(GOOD_JPG)

    def no_net(*a, **k):
        raise AssertionError('이미 커밋된 파일이 있는데 네트워크로 받으려 함')

    orig = (bs.OUT, bs.IDX, bs.ROWS, bs.COLLECT, bs.load_catalog, bs.IDX, urllib.request.urlopen)
    idx_p, rows_p = os.path.join(tmp, 'api_shots.json'), os.path.join(tmp, 'seven_rows.json')
    try:
        bs.OUT, bs.IDX, bs.ROWS, bs.COLLECT = out_dir, idx_p, rows_p, collect_p
        bs.load_catalog = lambda: cat
        urllib.request.urlopen = no_net
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = bs.main()
        rows = json.load(open(rows_p, encoding='utf-8'))
    finally:
        (bs.OUT, bs.IDX, bs.ROWS, bs.COLLECT, bs.load_catalog, bs.IDX, urllib.request.urlopen) = orig

    by = {r['name']: r for r in rows}
    check(rc == 0, f'종료 코드 0 ({rc})')
    check(by['새이름상품100ml']['img'] == 'seven_api/svapi_새이름상품100ml.jpg',
          f"이미 있는 파일 재사용 — img={by['새이름상품100ml']['img']}")
    check(by['PB)키친타올150매*4롤']['img'] == 'seven_api/svapi_PB)키친타올150매*4롤.jpg',
          f"옛 이름('*' 그대로) 파일도 찾는다 — img={by['PB)키친타올150매*4롤']['img']}")
    check(by['사진없는상품100ml']['img'] == '', '짝이 없는 상품은 사진 없음(지어내지 않는다)')
    shutil.rmtree(tmp, ignore_errors=True)


# ───────────────────────── 5) daily.yml · fetch_cu_images · collect_daily.ps1 ─────────────────────────
def test_config():
    print('[5] daily.yml — 캐시에는 img_src 폴더가 통째로 들어간다(그 안의 cu_imgmap.json 사본이 CU 인덱스 캐시)')
    yml = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml'), encoding='utf-8').read()
    n = yml.count('            img_src\n')
    check(n == 2, f'restore·save 양쪽 path 에 img_src ({n}곳)')
    check('research/cu_live/imgmap.json' in open(os.path.join(PIPE, 'fetch_cu_images.py'), encoding='utf-8').read(),
          'CU 인덱스 경로는 fetch_cu_images.py 의 IDX 와 같다')

    print('[6] fetch_cu_images — 있는 파일 재사용 · 타임아웃 재시도')
    tmp = tempfile.mkdtemp(prefix='posaeng-cu-')
    os.makedirs(os.path.join(tmp, 'research', 'cu_live'), exist_ok=True)
    os.makedirs(os.path.join(tmp, 'img_src'), exist_ok=True)
    items = [{'id': '111', 'name': 'CU있는상품', 'img_url': 'https://x/111.png'},
             {'id': '222', 'name': 'CU새상품', 'img_url': 'https://x/222.png'},
             {'id': '333', 'name': 'CU계속실패', 'img_url': 'https://x/333.png'}]
    json.dump({'items': items}, open(os.path.join(tmp, 'research', 'cu_live', 'collect.json'), 'w'),
              ensure_ascii=False)
    with open(os.path.join(tmp, 'research', 'cu_live', 'imgmap.json'), 'w') as f:
        json.dump({'111': 'cu_111.jpg'}, f)
    with open(os.path.join(tmp, 'img_src', 'cu_111.jpg'), 'wb') as f:
        f.write(GOOD_JPG)
    calls = []

    def fake_urlopen(req, timeout=40):
        url = req.full_url if hasattr(req, 'full_url') else str(req)
        calls.append(url)
        if url.endswith('/222.png') and calls.count(url) == 1:
            raise TimeoutError('timed out')            # 첫 시도 타임아웃 → 재시도에서 성공
        if url.endswith('/333.png'):
            raise urllib.error.URLError('timed out')
        return FakeResp(GOOD_JPG)

    orig = (fetch_cu_images.RES, fetch_cu_images.SRC, fetch_cu_images.COLLECT, fetch_cu_images.IDX,
            fetch_cu_images.time, urllib.request.urlopen)
    ft = FakeTime()
    try:
        fetch_cu_images.RES = os.path.join(tmp, 'research')
        fetch_cu_images.SRC = os.path.join(tmp, 'img_src')
        fetch_cu_images.COLLECT = os.path.join(tmp, 'research', 'cu_live', 'collect.json')
        fetch_cu_images.IDX = os.path.join(tmp, 'research', 'cu_live', 'imgmap.json')
        fetch_cu_images.time = ft
        urllib.request.urlopen = fake_urlopen
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fetch_cu_images.main()
        idx = json.load(open(fetch_cu_images.IDX))
    finally:
        (fetch_cu_images.RES, fetch_cu_images.SRC, fetch_cu_images.COLLECT, fetch_cu_images.IDX,
         fetch_cu_images.time, urllib.request.urlopen) = orig

    check(not any('111.png' in u for u in calls), '이미 있는 파일은 다시 안 받는다(요청 0)')
    check(os.path.exists(os.path.join(tmp, 'img_src', 'cu_222.jpg')) and idx.get('222') == 'cu_222.jpg',
          '타임아웃 뒤 재시도로 받아 인덱스에 넣는다')
    check(calls.count('https://x/222.png') == 2, f'타임아웃 1번 → 두 번째 성공 ({calls.count("https://x/222.png")}회)')
    check(calls.count('https://x/333.png') == 3 and '333' not in idx, '계속 실패하면 3회에서 멈추고 인덱스에 안 넣는다')
    check(set(ft.sleeps) == {1.5, 3.0, 4.5} and len(ft.sleeps) == 4,
          f'백오프 1.5·3·4.5초 ({ft.sleeps})')
    # 인덱스 사본이 img_src 안에 있어(통째로 캐시되는 폴더) imgmap 이 없어도 다음 빌드가 재사용한다
    mirror = os.path.join(tmp, 'img_src', 'cu_imgmap.json')
    check(os.path.exists(mirror) and json.load(open(mirror)).get('111') == 'cu_111.jpg',
          '인덱스 사본 img_src/cu_imgmap.json 를 쓴다(캐시되는 폴더)')
    os.remove(os.path.join(tmp, 'research', 'cu_live', 'imgmap.json'))
    json.dump({'items': items[:2]}, open(os.path.join(tmp, 'research', 'cu_live', 'collect.json'), 'w'),
              ensure_ascii=False)          # 111·222 만 남긴다 — 둘 다 사본 인덱스에 있다
    calls.clear()

    def fail_net(*a, **k):
        raise AssertionError('사본 인덱스가 있는데 111 을 다시 받으려 함')

    orig2 = (fetch_cu_images.RES, fetch_cu_images.SRC, fetch_cu_images.COLLECT, fetch_cu_images.IDX,
             fetch_cu_images.time, urllib.request.urlopen)
    try:
        fetch_cu_images.RES = os.path.join(tmp, 'research')
        fetch_cu_images.SRC = os.path.join(tmp, 'img_src')
        fetch_cu_images.COLLECT = os.path.join(tmp, 'research', 'cu_live', 'collect.json')
        fetch_cu_images.IDX = os.path.join(tmp, 'research', 'cu_live', 'imgmap.json')
        fetch_cu_images.time = FakeTime()
        urllib.request.urlopen = lambda req, timeout=40: (calls.append('called'), fail_net())[1]
        # 222·333 은 이미 있으므로 요청 자체가 없어야 한다(idx 파일은 지워진 상태)
        with contextlib.redirect_stdout(io.StringIO()):
            fetch_cu_images.main()
    finally:
        (fetch_cu_images.RES, fetch_cu_images.SRC, fetch_cu_images.COLLECT, fetch_cu_images.IDX,
         fetch_cu_images.time, urllib.request.urlopen) = orig2
    check(not calls, 'imgmap.json 이 없어도 img_src/cu_imgmap.json 사본으로 전부 재사용한다(요청 0)')

    print('[7] pc/collect_daily.ps1 — 앱 사진 단계·-ImagesOnly·img_src/seven_api 커밋')
    raw = open(os.path.join(ROOT, 'pc', 'collect_daily.ps1'), 'rb').read()
    ps = raw.decode('utf-8-sig')
    check(raw.startswith(b'\xef\xbb\xbf'), 'UTF-8 BOM 유지(윈도우 파워셸 한글)')
    check('[switch]$ImagesOnly' in ps, '-ImagesOnly 스위치')
    i_api, i_web = ps.find('--fetch-seven-api-images'), ps.find('--fetch-seven-images')
    check(i_api > 0 and i_web > 0 and i_api < i_web, '앱 사진(--fetch-seven-api-images)을 공식 사진보다 먼저')
    check("$paths += 'img_src/seven_api'" in ps, 'git add 경로에 img_src/seven_api')
    check("if (-not $Force -and -not $ImagesOnly -and (Test-Path $meta))" in ps,
          '-ImagesOnly 는 "오늘 수집분 있음" 조기 종료를 건너뛴다')
    check(ps.find('if (-not $ImagesOnly) {') > 0, '-ImagesOnly 는 목록 수집(--brand)도 건너뛴다')


def main():
    test_names()
    test_fetch_api_images()
    test_fetch_web_images()
    test_build_reuse()
    test_config()
    print()
    if fails:
        print(f'실패 {len(fails)}건')
        return 1
    print('전부 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
