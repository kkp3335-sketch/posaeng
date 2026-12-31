#!/usr/bin/env python3
"""한국 수집분 재시도·폴백 테스트 (2026-12-24).

    python3 pipeline/tests/test_kr_resilience.py

검증
  1) check_kr_data.py
     ① 정상이면 그대로 통과(폴백 없음)
     ② seven 2+1 만 0건이면 직전 정상 커밋(어제)의 2+1 만 이어 붙이고 통과 + 로그에
        "seven 2+1: 어제(YYYY-MM-DD) 정상 데이터 유지" 가 남는다
     ③ 전체가 0건이면 기존처럼 exit 1 로 중단하고 파일을 건드리지 않는다
     ④ 1+1 이 직전 정상일의 60% 미만(중간에 끊긴 부분 수집)이면 그 카테고리도 폴백한다
     ⑤ ok=false 이거나 파일이 없으면 중단한다
     ⑥ 얕은 저장소(fetch-depth 1)여도 스스로 git 히스토리를 펼쳐 폴백한다
     ⑨ 월 경계(2026-12-31 → 2027-01-01): seven 2+1 이 0건이고 지난달 정상분밖에 없으면
        exit 1 로 중단하고 파일을 건드리지 않는다(지난달 행사를 새 달에 이어 붙이지 않는다)
     ⑩ 월 경계: 새 달 1+1 이 지난달 정상분의 60% 미만이어도 그 자체로는 부족으로 보지 않고,
        지난달 정상분으로 폴백하지 않은 채 오늘 수집분 그대로 통과한다
  2) collect_kr.py
     ⑥ seven 2+1 이 0건이면 잠깐 기다렸다가 최대 3회 재시도해 받아온다 (1+1·할인·덤증정은 그대로)
     ⑦ 재시도 3회를 다 써도 0건이면 더 시도하지 않는다(4번째에 멈춤)
     ⑧ CU 2+1 도 같은 규칙으로 재시도한다
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, PIPE)
import check_kr_data   # noqa: E402
import collect_kr      # noqa: E402

fails = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        fails.append(msg)


# ───────────────────────── 공용 픽스처 ─────────────────────────
def cu_item(i, promo):
    return {'id': str(i), 'name': f'CU상품{i}', 'price': 2000, 'promo': promo,
            'img_url': '', 'isNew': False}


def seven_item(i, promo):
    return {'code': f'{i:06d}', 'name': f'세븐상품{i}', 'price': 2000, 'orig': None,
            'gift': '', 'img_path': '', 'isNew': False, 'promo': promo}


def collect_doc(brand, date, counts, offset=0):
    items = []
    n = 0
    for promo, cnt in counts.items():
        for k in range(cnt):
            n += 1
            items.append(cu_item(offset + n, promo) if brand == 'cu' else seven_item(offset + n, promo))
    return {'source': brand, 'collected': date, 'fetched_at': f'{date} 00:00:08', 'ok': True,
            'counts': dict(counts), 'pages': {}, 'items': items, 'errors': []}


HEALTHY = {
    'cu': {'1+1': 300, '2+1': 300},
    'seven': {'1+1': 300, '2+1': 300, '할인': 100, '덤증정': 1},
}


def git(root, *args):
    return subprocess.run(['git', '-C', root, *args], capture_output=True, text=True,
                          encoding='utf-8')


def make_repo():
    root = tempfile.mkdtemp(prefix='posaeng-kr-test-')
    git(root, 'init', '-q')
    git(root, 'config', 'user.name', 'test')
    git(root, 'config', 'user.email', 'test@example.com')
    return root


def put(root, brand, doc, commit=True, msg='data'):
    p = os.path.join(root, 'research', 'cu_live' if brand == 'cu' else 'seven_live', 'collect.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False)
    if commit:
        git(root, 'add', '-A')
        git(root, 'commit', '-q', '-m', msg)


def read(root, brand):
    p = os.path.join(root, 'research', 'cu_live' if brand == 'cu' else 'seven_live', 'collect.json')
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def run_check(root, today):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = check_kr_data.check(root, today)
    return rc, buf.getvalue()


def seed_yesterday(root, seven_counts=None, cu_counts=None):
    y = '2026-12-23'
    put(root, 'cu', collect_doc('cu', y, cu_counts or HEALTHY['cu']), msg='y cu')
    put(root, 'seven', collect_doc('seven', y, seven_counts or HEALTHY['seven']), msg='y seven')


def test_check():
    print('check_kr_data.py')

    # ① 정상 통과
    root = make_repo()
    seed_yesterday(root)
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu'], offset=1000), msg='t cu')
    put(root, 'seven', collect_doc('seven', '2026-12-24', HEALTHY['seven'], offset=1000), msg='t seven')
    rc, out = run_check(root, '2026-12-24')
    check(rc == 0, f'① 정상이면 exit 0 (실제 {rc})')
    check('한국 수집분 확인 OK' in out and '[폴백]' not in out, '① 폴백 없이 통과')
    check('fallback' not in read(root, 'seven'), '① seven 파일에 fallback 표시 없음')
    shutil.rmtree(root, ignore_errors=True)

    # ② seven 2+1 만 0건 → 어제 2+1 이어 붙임
    root = make_repo()
    seed_yesterday(root, seven_counts={'1+1': 300, '2+1': 350, '할인': 120, '덤증정': 2})
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu'], offset=1000), msg='t cu')
    put(root, 'seven', collect_doc('seven', '2026-12-24',
                                   {'1+1': 300, '2+1': 0, '할인': 120, '덤증정': 2}, offset=1000),
        msg='t seven')
    rc, out = run_check(root, '2026-12-24')
    d = read(root, 'seven')
    check(rc == 0, f'② seven 2+1 0건이어도 폴백 후 exit 0 (실제 {rc})')
    check('seven 2+1: 어제(2026-12-23) 정상 데이터 유지' in out,
          '② 로그에 "seven 2+1: 어제(2026-12-23) 정상 데이터 유지"')
    check(len(d['items']) == 300 + 350 + 120 + 2, f"② 합계 {len(d['items'])}건 (기대 772)")
    check(d['counts']['2+1'] == 350 and d['counts']['1+1'] == 300, f"② counts {d['counts']}")
    two = [i for i in d['items'] if i['promo'] == '2+1']
    check(len(two) == 350 and all(i['code'].startswith('000') for i in two),
          '② 2+1 은 어제 정상분(코드 000xxx)으로 채워짐')
    one = [i for i in d['items'] if i['promo'] == '1+1']
    check(len(one) == 300 and all(i['code'].startswith('001') for i in one),
          '② 1+1 은 오늘 수집분(코드 001xxx) 그대로')
    fb = d.get('fallback') or {}
    check(fb.get('used') is True and list((fb.get('categories') or {}).keys()) == ['2+1'],
          f"② fallback 표시는 2+1 하나만 ({list((fb.get('categories') or {}).keys())})")
    check(fb.get('categories', {}).get('2+1', {}).get('date') == '2026-12-23',
          '② fallback 출처 날짜 2026-12-23')
    shutil.rmtree(root, ignore_errors=True)

    # ③ 전체 0건이면 중단
    root = make_repo()
    seed_yesterday(root)
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu']), msg='t cu')
    put(root, 'seven', collect_doc('seven', '2026-12-24', {}), msg='t seven')
    before = read(root, 'seven')
    rc, out = run_check(root, '2026-12-24')
    after = read(root, 'seven')
    check(rc == 1, f'③ 전체 0건이면 exit 1 (실제 {rc})')
    check('중단 이유' in out and 'seven' in out, '③ 중단 이유를 출력')
    check(after == before and 'fallback' not in after, '③ 파일을 건드리지 않는다')
    shutil.rmtree(root, ignore_errors=True)

    # ④ 1+1 이 직전 정상일의 60% 미만(끊긴 부분 수집)이면 그 카테고리도 폴백
    root = make_repo()
    seed_yesterday(root, seven_counts={'1+1': 600, '2+1': 300, '할인': 100, '덤증정': 1})
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu']), msg='t cu')
    put(root, 'seven', collect_doc('seven', '2026-12-24',
                                   {'1+1': 300, '2+1': 300, '할인': 100, '덤증정': 1}, offset=1000),
        msg='t seven')
    rc, out = run_check(root, '2026-12-24')
    d = read(root, 'seven')
    check(rc == 0, f'④ 부분 수집이어도 폴백 후 exit 0 (실제 {rc})')
    check('seven 1+1: 어제(2026-12-23) 정상 데이터 유지' in out, '④ 1+1 폴백 로그')
    check(d['counts']['1+1'] == 600, f"④ 1+1 이 어제 정상분 600건으로 복구 ({d['counts']['1+1']})")
    check(sorted((d.get('fallback') or {}).get('categories', {}).keys()) == ['1+1'],
          '④ fallback 카테고리는 1+1 하나')
    shutil.rmtree(root, ignore_errors=True)

    # ⑤ ok=false / 날짜 다름 / 파일 없음이면 중단
    root = make_repo()
    seed_yesterday(root)
    bad = collect_doc('seven', '2026-12-24', HEALTHY['seven'])
    bad['ok'] = False
    bad['errors'] = ['차단 의심']
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu']), msg='t cu')
    put(root, 'seven', bad, msg='t seven')
    rc, out = run_check(root, '2026-12-24')
    check(rc == 1 and 'ok=false' in out, f'⑤ ok=false 이면 exit 1 ({rc})')
    shutil.rmtree(root, ignore_errors=True)

    root = make_repo()
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu']), msg='t cu')
    rc, out = run_check(root, '2026-12-24')
    check(rc == 1 and '수집 파일 없음' in out, f'⑤ 파일 없으면 exit 1 ({rc})')
    shutil.rmtree(root, ignore_errors=True)

    root = make_repo()
    seed_yesterday(root)
    put(root, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu']), msg='t cu')
    put(root, 'seven', collect_doc('seven', '2026-12-23', HEALTHY['seven']), msg='t seven')
    rc, out = run_check(root, '2026-12-24')
    check(rc == 1 and '≠ 오늘' in out, f'⑤ 날짜가 어제면 exit 1 ({rc})')
    shutil.rmtree(root, ignore_errors=True)

    # ⑥ 얕은 저장소(fetch-depth 1)여도 스스로 히스토리를 펼쳐 폴백한다
    origin = make_repo()
    seed_yesterday(origin, seven_counts={'1+1': 300, '2+1': 350, '할인': 120, '덤증정': 2})
    put(origin, 'cu', collect_doc('cu', '2026-12-24', HEALTHY['cu']), msg='t cu')
    put(origin, 'seven', collect_doc('seven', '2026-12-24',
                                     {'1+1': 300, '2+1': 0, '할인': 120, '덤증정': 2}, offset=1000),
        msg='t seven')
    shallow = tempfile.mkdtemp(prefix='posaeng-kr-shallow-')
    shutil.rmtree(shallow)
    subprocess.run(['git', 'clone', '-q', '--depth', '1', 'file://' + origin, shallow], check=True)
    was_shallow = git(shallow, 'rev-parse', '--is-shallow-repository').stdout.strip() == 'true'
    rc, out = run_check(shallow, '2026-12-24')
    check(was_shallow, '⑥ 얕은 저장소로 시작')
    check(rc == 0 and 'seven 2+1: 어제(2026-12-23) 정상 데이터 유지' in out,
          f'⑥ 얕은 저장소에서도 히스토리를 펼쳐 폴백 (rc={rc})')
    check(len([i for i in read(shallow, 'seven')['items'] if i['promo'] == '2+1']) == 350,
          '⑥ 폴백 2+1 350건')
    shutil.rmtree(shallow, ignore_errors=True)
    shutil.rmtree(origin, ignore_errors=True)

    # ⑨ 월 경계: 12월 정상분밖에 없을 때 1월 1일 부족 카테고리는 폴백 금지 → exit 1 · 파일 그대로
    root = make_repo()
    put(root, 'cu', collect_doc('cu', '2026-12-31', HEALTHY['cu']), msg='dec cu')
    put(root, 'seven', collect_doc('seven', '2026-12-31',
                                   {'1+1': 700, '2+1': 1000, '할인': 660, '덤증정': 2}), msg='dec seven')
    put(root, 'cu', collect_doc('cu', '2027-01-01', HEALTHY['cu'], offset=1000), msg='jan cu')
    put(root, 'seven', collect_doc('seven', '2027-01-01',
                                   {'1+1': 690, '2+1': 0, '할인': 650, '덤증정': 2}, offset=1000),
        msg='jan seven')
    before = read(root, 'seven')
    rc, out = run_check(root, '2027-01-01')
    after = read(root, 'seven')
    check(rc == 1, f'⑨ 월 경계 0건 카테고리는 exit 1 (실제 {rc})')
    check('월 경계(다른 달 데이터 폴백 금지)' in out, '⑨ 중단 이유에 월 경계(다른 달 데이터 폴백 금지)')
    check(after == before, '⑨ 1월 1일 파일을 건드리지 않는다')
    check('fallback' not in after, '⑨ fallback 표시가 붙지 않는다')
    check(all(i['code'].startswith('001') for i in (after.get('items') or []) if i['promo'] == '2+1'),
          '⑨ 12월 2+1 항목이 1월 1일 파일에 섞이지 않는다')
    check('2026-12-31' not in json.dumps(after.get('fallback') or {}, ensure_ascii=False),
          '⑨ fallback 출처에 12월 날짜가 없다')
    shutil.rmtree(root, ignore_errors=True)

    # ⑩ 월 경계: 새 달 건수가 지난달 정상분의 60% 미만이어도 폴백하지 않는다(오늘 수집분 그대로 통과)
    root = make_repo()
    put(root, 'cu', collect_doc('cu', '2026-12-31', HEALTHY['cu']), msg='dec cu')
    put(root, 'seven', collect_doc('seven', '2026-12-31',
                                   {'1+1': 700, '2+1': 1000, '할인': 660, '덤증정': 2}), msg='dec seven')
    put(root, 'cu', collect_doc('cu', '2027-01-01', HEALTHY['cu'], offset=1000), msg='jan cu')
    put(root, 'seven', collect_doc('seven', '2027-01-01',
                                   {'1+1': 300, '2+1': 300, '할인': 100, '덤증정': 1}, offset=1000),
        msg='jan seven')
    before = read(root, 'seven')
    rc, out = run_check(root, '2027-01-01')
    after = read(root, 'seven')
    check(rc == 0, f'⑩ 새 달 적은 건수도 그대로 통과 (실제 {rc})')
    check('[폴백]' not in out and 'fallback' not in after, '⑩ 지난달 정상분으로 폴백하지 않는다')
    check(after == before, '⑩ 1월 1일 수집분을 그대로 둔다')
    check(len([i for i in after['items'] if i['promo'] == '1+1']) == 300 and
          all(i['code'].startswith('001') for i in after['items']),
          '⑩ 1+1 300건 모두 1월 1일 수집분(코드 001xxx)')
    shutil.rmtree(root, ignore_errors=True)

    # ⑪ 월 경계: 같은 달 과거 정상 커밋이 함께 있어도 다른 달 것은 절대 쓰지 않는다
    root = make_repo()
    put(root, 'cu', collect_doc('cu', '2026-12-31', HEALTHY['cu']), msg='dec cu')
    put(root, 'seven', collect_doc('seven', '2026-12-31',
                                   {'1+1': 700, '2+1': 1000, '할인': 660, '덤증정': 2}), msg='dec seven')
    put(root, 'cu', collect_doc('cu', '2027-01-01', HEALTHY['cu'], offset=1000), msg='jan cu')
    put(root, 'seven', collect_doc('seven', '2027-01-01',
                                   {'1+1': 690, '2+1': 0, '할인': 650, '덤증정': 2}, offset=1000),
        msg='jan seven')
    # 1월 2일: 같은 달(1월 1일) 정상 커밋은 있으나 그날 2+1 도 0건이었으면 폴백 근거가 없다 → 중단
    put(root, 'seven', collect_doc('seven', '2027-01-02',
                                   {'1+1': 690, '2+1': 0, '할인': 650, '덤증정': 2}, offset=2000),
        msg='jan2 seven')
    put(root, 'cu', collect_doc('cu', '2027-01-02', HEALTHY['cu'], offset=2000), msg='jan2 cu')
    before = read(root, 'seven')
    rc, out = run_check(root, '2027-01-02')
    after = read(root, 'seven')
    check(rc == 1, f'⑪ 같은 달 정상 2+1 이 없으면 12월로 대체하지 않고 exit 1 (실제 {rc})')
    check('월 경계(다른 달 데이터 폴백 금지)' in out, '⑪ 12월 정상분뿐임을 사유로 밝힌다')
    check(after == before, '⑪ 파일을 건드리지 않는다')
    shutil.rmtree(root, ignore_errors=True)


# ───────────────────────── collect_kr 재시도 ─────────────────────────
def seven_html(n, start=0):
    cards = []
    for i in range(start, start + n):
        cards.append(
            f'<li><ul class="tag_list_01"><li class="ico_tag_06">1+1</li></ul>'
            f'<a href="javascript: fncGoView(\'{i:06d}\');" class="btn_product_01">'
            f'<img src="/upload/product/8801/{i}.jpg" alt="상품{i}">'
            f'<div class="name">상품{i}</div><div class="price"><span>1,800</span></div>'
            f'</a></li>')
    return '<ul class="list_product">' + ''.join(cards) + '</ul>'


def cu_html(n, start=0, badge='plus1'):
    cards = []
    for i in range(start, start + n):
        cards.append(
            f'<li class="prod_list"><a class="prod_item" href="javascript:view({i});">'
            f'<div class="prod_wrap"><div class="prod_img"><img src="//x/p/{i}.png"></div>'
            f'<div class="prod_text"><div class="name"><p>상품{i}</p></div>'
            f'<div class="price"><strong>2,000</strong><span class="won">원</span></div>'
            f'</div></div><div class="badge"><span class="{badge}">1+1</span></div></a></li>')
    return '<div class="prod_list_wrap"><ul>' + ''.join(cards) + '</ul></div>'


class FakeTime:
    def __init__(self):
        self.sleeps = []

    def sleep(self, s):
        self.sleeps.append(s)


def test_retry():
    print('collect_kr.py 재시도')
    orig_get, orig_time, orig_dbg = collect_kr.get, collect_kr.time, collect_kr.dump_dbg
    try:
        collect_kr.time = FakeTime()
        collect_kr.dump_dbg = lambda *a, **k: None

        # ⑥⑦ 세븐: 2+1 이 처음 몇 번 0건이면 8초 기다렸다 재시도
        calls = {'2': 0}

        def fake_get_seven(url, referer=None):
            page = int(url.split('intCurrPage=')[1].split('&')[0])
            tab = url.split('pTab=')[1]
            if page >= 2:
                return '<ul class="list_product"></ul>'
            if tab == '1':
                return seven_html(300, 0)
            if tab == '2':
                calls['2'] += 1
                if calls['2'] <= 2:
                    return '<ul class="list_product"></ul>'     # 0건 — 덜 들어왔다
                return seven_html(300, 5000)
            if tab == '4':
                return seven_html(100, 7000)
            return seven_html(1, 9000)

        collect_kr.get = fake_get_seven
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            items, pages, errors = collect_kr.collect_seven(200)
        out = buf.getvalue()
        cnt = {}
        for it in items:
            cnt[it['promo']] = cnt.get(it['promo'], 0) + 1
        check(cnt.get('2+1') == 300, f"⑥ 재시도로 2+1 300건 확보 ({cnt.get('2+1')})")
        check(calls['2'] == 3, f'⑥ 2+1 탭 3번째 시도에 성공 (호출 {calls["2"]}회)')
        check(collect_kr.time.sleeps.count(collect_kr.RETRY_WAIT) == 2,
              f'⑥ 재시도 전 {collect_kr.RETRY_WAIT}초 대기 2번 ({collect_kr.time.sleeps})')
        check('재시도 1/3' in out and '재시도 2/3' in out, '⑥ 재시도 로그 남김')
        check(not errors, f'⑥ 오류 없음 ({errors})')

        # ⑦ 계속 0건이면 처음 + 재시도 3회 = 4번에서 멈춘다
        calls['2'] = 0
        collect_kr.time.sleeps.clear()

        def fake_get_always_empty(url, referer=None):
            page = int(url.split('intCurrPage=')[1].split('&')[0])
            tab = url.split('pTab=')[1]
            if page >= 2:
                return '<ul class="list_product"></ul>'
            if tab == '1':
                return seven_html(300, 0)
            if tab == '2':
                calls['2'] += 1
                return '<ul class="list_product"></ul>'
            if tab == '4':
                return seven_html(100, 7000)
            return seven_html(1, 9000)

        collect_kr.get = fake_get_always_empty
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            items, pages, errors = collect_kr.collect_seven(200)
        check(calls['2'] == 4, f'⑦ 2+1 시도는 처음 1 + 재시도 3 = 4회 (실제 {calls["2"]})')
        check(collect_kr.time.sleeps.count(collect_kr.RETRY_WAIT) == 3,
              f'⑦ 재시도 대기 3번 ({collect_kr.time.sleeps})')
        check(sum(1 for i in items if i['promo'] == '2+1') == 0, '⑦ 2+1 은 여전히 0건')
        check('WARN 세븐 2+1' in buf.getvalue(), '⑦ 재시도 뒤에도 부족하면 WARN')

        # ⑧ CU 2+1 도 같은 규칙
        cu_calls = {'24': 0}

        def fake_get_cu(url):
            page = int(url.split('pageIndex=')[1].split('&')[0])
            cond = url.split('searchCondition=')[1].split('&')[0]
            if page >= 2:
                return '<div class="prod_list_wrap"><ul></ul></div>'
            if cond == '23':
                return cu_html(300, 0, 'plus1')
            cu_calls['24'] += 1
            if cu_calls['24'] == 1:
                return '<div class="prod_list_wrap"><ul></ul></div>'
            return cu_html(300, 5000, 'plus2')

        collect_kr.get = fake_get_cu
        collect_kr.time.sleeps.clear()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            items, pages, errors = collect_kr.collect_cu(200)
        cnt = {}
        for it in items:
            cnt[it['promo']] = cnt.get(it['promo'], 0) + 1
        check(cnt.get('2+1') == 300 and cnt.get('1+1') == 300,
              f'⑧ CU 2+1 재시도로 300건 확보 (1+1 {cnt.get("1+1")} · 2+1 {cnt.get("2+1")})')
        check(cu_calls['24'] == 2 and not errors, f'⑧ CU 2+1 두 번째 시도에 성공 (호출 {cu_calls["24"]})')
    finally:
        collect_kr.get, collect_kr.time, collect_kr.dump_dbg = orig_get, orig_time, orig_dbg


def main():
    test_check()
    test_retry()
    print()
    if fails:
        print(f'실패 {len(fails)}건')
        return 1
    print('전부 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
