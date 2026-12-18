#!/usr/bin/env python3
"""GS25 하루치 수집을 한 번에 — 매일 갱신용 드라이버 (2026-12-12).

한 번에 다 돌면 20분이 넘어 셸 호출 시간 제한(5분)에 걸린다. 그래서 이 스크립트는
**시간 예산만큼만 돌고 저장하고 끝난다**. 같은 날 다시 부르면 이어서 돈다.
그날 할 일이 다 끝나면 마지막에 carry_badges → merge_gs25 까지 처리하고 DONE 을 찍는다.

  python3 gs25_daily.py --budget 240     # 끝날 때까지 반복 호출(보통 5~6회)
  python3 gs25_daily.py --reset          # 그날 처음부터(다음 호출이 자동으로 한다)

흐름
  1) (그날 첫 호출) discover_state.json·discovered.json 을 비우고 새로 시작
  2) 검색어를 1.1초 간격으로 돌며 woodel_gs 상품 문서를 쌓는다 (discover_gs25 와 같은 목록
     + brand 목록: 카테고리어 282 × (1, '1+1', '2+1'))
  3) 남은 검색어가 없으면: carry_badges(어제 행사 중 오늘 검색에 없던 코드 재확인) → merge_gs25
     → research/gs25/pool_full.json 완성. 마지막 줄에 DONE 과 건수를 출력한다.
  4) 그 뒤 build_all.py → build_page.py → recon.py → mini-app update 는 런북 §4~§6 그대로.
"""
import json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
GS = os.path.normpath(os.path.join(BASE, '..', 'research', 'gs25'))
sys.path.insert(0, BASE)
import discover_gs25 as D
import carry_badges as C
import merge_gs25 as M

STATE = os.path.join(GS, 'discover_state.json')
DISC = os.path.join(GS, 'discovered.json')
MARK = os.path.join(GS, 'daily_marker.json')


def queries():
    words = list(dict.fromkeys(D.CATEGORIES.split()))
    qs = list(words)
    for p in ('1+1', '2+1'):
        qs += [f'{p} {w}' for w in words]
    return qs


def reset_if_new_day():
    today = time.strftime('%Y-%m-%d')
    mark = json.load(open(MARK)) if os.path.exists(MARK) else {}
    if mark.get('date') == today and '--reset' not in sys.argv:
        return mark, False
    for p in (STATE, DISC):
        if os.path.exists(p):
            os.remove(p)
    mark = {'date': today, 'started': time.strftime('%Y-%m-%d %H:%M:%S')}
    json.dump(mark, open(MARK, 'w'))
    print(f'[{today}] GS25 수집 새로 시작', flush=True)
    return mark, True


def main():
    budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else 240
    # GitHub Actions 에서는 워크플로의 회차 루프(10회) 한도에 걸리지 않게, 한 호출이
    # 작업 타임아웃(90분) 안에서 넉넉히 이어 돌도록 예산을 70분으로 둔다.
    # (상태는 40개 검색어마다 저장하고, 상품이 1만 건대로 늘어도 검색어는 846개 그대로라 충분하다)
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        budget = max(budget, 4200)
    t0 = time.time()
    mark, fresh = reset_if_new_day()

    qs = queries()
    done = set(json.load(open(STATE))['done']) if os.path.exists(STATE) else set()
    disc = json.load(open(DISC)) if os.path.exists(DISC) else {}
    todo = [q for q in qs if q not in done]
    print(f'검색어 {len(qs)} · 남음 {len(todo)} · 모은 상품 {len(disc)}', flush=True)

    known = D.known_codes()
    for i, q in enumerate(todo):
        if time.time() - t0 > budget:
            json.dump(disc, open(DISC, 'w'), ensure_ascii=False)
            json.dump({'done': sorted(done)}, open(STATE, 'w'))
            print(f'예산 종료 {i}/{len(todo)} — 같은 명령을 다시 부르면 이어서 돈다', flush=True)
            return
        try:
            d = D.ask(q)
        except Exception as e:
            print('  실패', q, e, flush=True)
            time.sleep(3)
            continue
        for c in d['SearchQueryResult']['Collection']:
            if c['CollectionId'] not in ('woodel_gs', 'woodel_gs_pick'):
                continue
            for x in c['Documentset'].get('Document') or []:
                f = x['field']
                code = f.get('itemCode')
                if not code:
                    continue
                rec = disc.setdefault(str(code), {'f': f, 'queries': [], 'colls': ['woodel_gs']})
                if q not in rec['queries']:
                    rec['queries'].append(q)
        done.add(q)
        if (i + 1) % 40 == 0:
            json.dump(disc, open(DISC, 'w'), ensure_ascii=False)
            json.dump({'done': sorted(done)}, open(STATE, 'w'))
            print(f'  {i + 1}/{len(todo)} · 모은 상품 {len(disc)}', flush=True)
        time.sleep(1.1)

    json.dump(disc, open(DISC, 'w'), ensure_ascii=False)
    json.dump({'done': sorted(done)}, open(STATE, 'w'))

    # ── 마지막 단계: 어제 행사 재확인 + 병합 ──
    print('검색 완료 → 어제 행사 재확인(carry_badges) → 병합', flush=True)
    sys.argv = ['carry_badges.py', '--budget', '180']
    C.main()
    M.main()
    json.dump({'date': mark['date'], 'done': time.strftime('%Y-%m-%d %H:%M:%S')}, open(MARK, 'w'))
    print('DONE · research/gs25/pool_full.json 갱신됨', flush=True)


if __name__ == '__main__':
    main()
