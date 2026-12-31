#!/usr/bin/env python3
"""오늘 한국 수집분이 있는지 확인하는 관문 — 없으면 25분짜리 GS25 수집을 시작하지 않는다.

통과 조건
  · research/cu_live/collect.json 과 research/seven_live/collect.json 이 있고
  · collected 날짜가 오늘(한국 시간) 이고 ok=true 이며
  · 브랜드별 카테고리 건수가 최소 건수 이상(kr_limits.MIN)이고, 직전 정상일의 60% 미만으로
    줄어들지 않았을 것(중간에 끊긴 부분 수집)

부족한 카테고리가 일부일 때(예: seven 2+1 만 0건)
  · 전체를 실패로 멈추지 않고, git 히스토리에서 그 카테고리의 **직전 정상 커밋**(최소 건수 이상이던 날)을
    찾아 **그 카테고리 데이터만** 그대로 이어 붙인다. 나머지 카테고리·브랜드는 오늘 수집분을 그대로 쓴다.
  · 이어 붙인 카테고리는 로그·요약·collect.json(fallback)에 "seven 2+1: 어제(YYYY-MM-DD) 정상 데이터 유지"
    처럼 분명히 남긴다 — 오늘 수집분인 척하지 않는다.
  · 월 경계 보호: 과거 정상 커밋은 **오늘과 같은 달(collected[:7] == today[:7])** 것만 폴백 근거로
    인정한다. 새 달 첫날(예: 2026-12-31 → 2027-01-01)에 지난달 정상분(만료된 행사)을 이어 붙이면
    지난달 행사가 새 달 데이터인 척 배포되므로, 다른 달 정상분밖에 없으면 폴백하지 않고
    월 경계(다른 달 데이터 폴백 금지) 사유로 exit 1 로 멈춘다(직전 배포 유지).
  · 정상 커밋을 찾지 못하거나, 파일이 없거나·날짜가 다르거나·ok=false 이거나·전체가 0건이면
    기존처럼 exit 1 로 멈춘다(직전 배포 유지).

종료 코드
  0 통과(일부 카테고리 폴백 포함)   1 중단(배포하지 않음)
"""
import datetime
import json
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
from kr_limits import MIN   # noqa: E402

REL = {'cu': 'research/cu_live/collect.json', 'seven': 'research/seven_live/collect.json'}
ORDER = {'cu': ['1+1', '2+1'], 'seven': ['1+1', '2+1', '할인', '덤증정']}
MIN_RATIO = 0.6      # 직전 정상일 건수의 이 비율보다 적으면 '덜 됐다'(끊긴 부분 수집)로 본다


def promo_count(data, promo):
    return sum(1 for i in (data.get('items') or []) if i.get('promo') == promo)


def _git(root, *args):
    try:
        return subprocess.run(['git', '-C', root, *args], capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=60)
    except Exception:
        return None


def ensure_history(root):
    """actions/checkout 기본(fetch-depth 1)은 얕은 저장소라 git 히스토리가 없다 — 직전 정상 커밋을 읽으려면
    히스토리가 필요하므로, 얕은 저장소면 스스로 펼친다(git fetch --unshallow).
    워크플로 파일(daily.yml)을 고치지 않아도 되게 check_kr_data 안에서 처리한다.
    로컬 체크아웃은 이미 전체 히스토리라 그대로 지나간다."""
    r = _git(root, 'rev-parse', '--is-shallow-repository')
    if r is None or r.returncode != 0 or r.stdout.strip() != 'true':
        return
    for args in (('fetch', '--unshallow', '--quiet'), ('fetch', '--deepen=100', '--quiet')):
        f = _git(root, *args)
        if f is not None and f.returncode == 0:
            print('git 히스토리를 펼쳤다(git ' + ' '.join(args) + ') — 직전 정상 커밋 폴백용', flush=True)
            return
    err = (f.stderr or '')[:200] if f is not None else ''
    print('WARN: 얕은 저장소를 펼치지 못했다 — 직전 커밋 폴백을 못 쓸 수 있다', err, flush=True)


def history(root, brand, today):
    """오늘 파일을 뺀 과거 커밋들의 그 브랜드 collect.json — 최신 커밋부터."""
    rel = REL[brand]
    r = _git(root, 'log', '--format=%H %cI', '--', rel)
    if r is None or r.returncode != 0:
        return []
    out = []
    for line in r.stdout.splitlines():
        parts = line.split(' ', 1)
        if len(parts) != 2:
            continue
        sha, cdate = parts
        s = _git(root, 'show', f'{sha}:{rel}')
        if s is None or s.returncode != 0 or not s.stdout.strip():
            continue
        try:
            d = json.loads(s.stdout)
        except Exception:
            continue
        if d.get('collected') == today:
            continue                       # 오늘(부족한) 파일은 건너뛴다
        if not d.get('ok') or not (d.get('items') or []):
            continue                       # 실패 표시가 있던 날은 '정상 데이터'가 아니다
        out.append({'sha': sha[:7], 'date': d.get('collected') or cdate[:10], 'data': d})
    return out


def find_normal(brand, hist, today):
    """카테고리별로 가장 최근 '정상'(최소 건수 이상)이던 커밋의 그 카테고리 항목.

    월 경계 보호 — 오늘과 같은 달(today[:7])의 과거 커밋만 폴백 근거로 쓴다.
    다른 달의 정상분은 이미 만료된 지난달 행사이므로 found에 넣지 않고, 사유를 밝힐 수 있게
    other_month로 따로 돌려준다(폴백 금지 근거).
    """
    month = today[:7]
    found = {}
    other_month = {}
    for h in hist:                          # 최신 → 과거
        items = h['data'].get('items') or []
        same_month = (h['date'] or '')[:7] == month
        for promo in ORDER[brand]:
            if promo in found or promo not in MIN[brand]:
                continue
            n = sum(1 for i in items if i.get('promo') == promo)
            if n >= MIN[brand][promo]:
                if same_month:
                    found[promo] = {'sha': h['sha'], 'date': h['date'], 'count': n,
                                    'items': [i for i in items if i.get('promo') == promo]}
                elif promo not in other_month:
                    other_month[promo] = {'sha': h['sha'], 'date': h['date'], 'count': n}
    return found, other_month


def _when(src_date, today):
    try:
        gap = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(src_date)).days
    except Exception:
        gap = None
    if gap == 1:
        return f'어제({src_date})'
    if gap is not None and gap > 1:
        return f'{src_date}({gap}일 전)'
    return src_date


def merge_data(brand, data, normal, deficits, cats, notes):
    """오늘 수집분에서 부족한 카테고리만 직전 정상 커밋의 것으로 바꿔 끼운다. 나머지는 오늘 그대로."""
    kept = {p: [] for p in ORDER[brand]}
    others = []
    for it in data.get('items') or []:
        p = it.get('promo')
        if p in deficits:
            continue                       # 오늘의 부족분은 버리고 폴백으로 채운다
        if p in kept:
            kept[p].append(it)
        else:
            others.append(it)
    for p in deficits:
        kept[p] = [dict(x) for x in normal[p]['items']]
    new_items = []
    for p in ORDER[brand]:
        new_items.extend(kept.get(p, []))
    new_items.extend(others)

    out = dict(data)
    out['items'] = new_items
    counts = dict(data.get('counts') or {})
    for p in ORDER[brand]:
        if p in counts or p in deficits:
            counts[p] = len(kept.get(p, []))
    out['counts'] = counts
    out['fallback'] = {'used': True, 'notes': notes, 'categories': cats}
    return out


def _step_summary(lines):
    """GitHub Actions 단계 요약(GITHUB_STEP_SUMMARY)에도 폴백 사실을 남긴다."""
    path = os.environ.get('GITHUB_STEP_SUMMARY')
    if not path:
        return
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write('### 한국 수집분 확인 — 일부 카테고리는 직전 정상 데이터 유지\n\n')
            for line in lines:
                f.write(f'- {line}\n')
            f.write('\n')
    except Exception:
        pass


def check(root, today, apply=True, log=print):
    """오늘 수집분을 확인(및 부족 카테고리 폴백 적용). 반환 0=통과, 1=중단."""
    ensure_history(root)
    problems = []
    fallback_log = []
    fallback_notes = []
    fallback_summary = []

    for brand in ('cu', 'seven'):
        path = os.path.join(root, REL[brand])
        if not os.path.exists(path):
            problems.append(f'{brand}: 수집 파일 없음({REL[brand]})')
            continue
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            problems.append(f'{brand}: 수집 파일을 읽지 못했다({e})')
            continue
        if data.get('collected') != today:
            problems.append(f"{brand}: 수집일 {data.get('collected')} ≠ 오늘 {today}")
            continue
        if not data.get('ok'):
            problems.append(f"{brand}: 수집 실패 표시(ok=false) {data.get('errors')}")
            continue
        items = data.get('items') or []
        if not items:
            problems.append(f'{brand}: 오늘 수집 0건 — 수집 자체가 죽었다')
            continue
        counts = {p: sum(1 for i in items if i.get('promo') == p) for p in ORDER[brand]}
        if all(n == 0 for n in counts.values()):
            problems.append(f'{brand}: 모든 카테고리 0건 — 수집 자체가 죽었다')
            continue

        deficits = {}                      # promo -> (오늘 건수, 이유)
        for promo in ORDER[brand]:
            if promo not in MIN[brand]:
                continue
            n = counts[promo]
            least = MIN[brand][promo]
            if n < least:
                deficits[promo] = (n, f'최소 {least}건 미만')

        hist = None
        normal = None
        other_month = None
        if any(p not in deficits for p in MIN[brand]):
            hist = history(root, brand, today)
            normal, other_month = find_normal(brand, hist, today)
            for promo in MIN[brand]:
                if promo in deficits:
                    continue
                src = normal.get(promo)
                n = counts[promo]
                if src and n < src['count'] * MIN_RATIO:
                    deficits[promo] = (n, f"직전 정상 {src['date']} {src['count']}건의 "
                                          f"{int(MIN_RATIO * 100)}% 미만 — 중간에 끊긴 부분 수집")
        if not deficits:
            continue

        if hist is None:
            hist = history(root, brand, today)
        if normal is None:
            normal, other_month = find_normal(brand, hist, today)
        missing = [p for p in deficits if p not in normal]
        if missing:
            for p in missing:
                n, why = deficits[p]
                if p in other_month:
                    om = other_month[p]
                    problems.append(f"{brand} {p}: {n}건 ({why}) — 월 경계(다른 달 데이터 폴백 금지): "
                                    f"{om['date']} 정상 {om['count']}건은 지난달({om['date'][:7]}) 것이라 "
                                    f"오늘({today[:7]})에 이어 붙이지 않는다")
                else:
                    problems.append(f'{brand} {p}: {n}건 ({why}) — 직전 정상 커밋에서도 찾지 못했다')
            continue

        cats, notes = {}, []
        for promo in ORDER[brand]:
            if promo not in deficits:
                continue
            n, why = deficits[promo]
            src = normal[promo]
            note = f"{brand} {promo}: {_when(src['date'], today)} 정상 데이터 유지"
            detail = f"오늘 {n}건 ({why}) · {src['date']} {src['count']}건 · 커밋 {src['sha']}"
            cats[promo] = {'date': src['date'], 'commit': src['sha'], 'count': src['count'],
                           'today_count': n, 'reason': why}
            notes.append(note)
            fallback_log.append(f'[폴백] {note}  ({detail})')
            fallback_notes.append(note)
            fallback_summary.append(f'{note} — {detail}')

        if apply:
            merged = merge_data(brand, data, normal, deficits, cats, notes)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(merged, f, ensure_ascii=False)

    for line in fallback_log:
        log(line)
    print('오늘', today, '· CU', _count(root, 'cu'), '· 세븐', _count(root, 'seven'))
    if problems:
        print('중단 이유:')
        for p in problems:
            print(' -', p)
        print('\n한국 IP 수집이 오늘 돌지 않았다. 주환님 PC 의 작업 스케줄러(collect_kr)를 확인한다.')
        return 1
    if fallback_notes:
        print('한국 수집분 확인 OK — 일부 카테고리는 직전 정상 데이터 유지:')
        for note in fallback_notes:
            print('  ·', note)
        _step_summary(fallback_summary)
    else:
        print('한국 수집분 확인 OK')
    return 0


def _count(root, brand):
    p = os.path.join(root, REL[brand])
    if not os.path.exists(p):
        return '없음'
    try:
        d = json.load(open(p, encoding='utf-8'))
    except Exception:
        return '읽기 실패'
    if d.get('fallback'):
        return f"{len(d.get('items') or [])}건({d.get('collected')}, 일부 어제 데이터)"
    return f"{len(d.get('items') or [])}건({d.get('collected')})"


def kst_today():
    kst = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
    return kst.strftime('%Y-%m-%d')


def main():
    today = sys.argv[1] if len(sys.argv) > 1 and len(sys.argv[1]) == 10 else kst_today()
    return check(ROOT, today)


if __name__ == '__main__':
    sys.exit(main())
