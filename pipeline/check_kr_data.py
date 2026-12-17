#!/usr/bin/env python3
"""오늘 한국 수집분이 있는지 확인하는 관문 — 없으면 25분짜리 GS25 수집을 시작하지 않는다.

통과 조건
  · research/cu_live/collect.json 과 research/seven_live/collect.json 이 있고
  · collected 날짜가 오늘(한국 시간) 이고 ok=true 이며
  · 브랜드별 건수가 정상 범위(1+1·2+1 각 300건 이상)일 것

실패하면 exit 1 + 이유를 출력한다. Actions 는 이 단계에서 멈추고 이슈를 남긴다(직전 배포 유지).
"""
import datetime
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
RES = os.path.join(ROOT, 'research')
MIN = {'cu': {'1+1': 300, '2+1': 300}, 'seven': {'1+1': 300, '2+1': 300}}


def main():
    kst = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
    today = kst.strftime('%Y-%m-%d')
    problems = []
    for name, path in (('cu', os.path.join(RES, 'cu_live', 'collect.json')),
                       ('seven', os.path.join(RES, 'seven_live', 'collect.json'))):
        if not os.path.exists(path):
            problems.append(f'{name}: 수집 파일 없음({os.path.relpath(path, ROOT)})')
            continue
        d = json.load(open(path))
        if d.get('collected') != today:
            problems.append(f"{name}: 수집일 {d.get('collected')} ≠ 오늘 {today}")
            continue
        if not d.get('ok'):
            problems.append(f"{name}: 수집 실패 표시(ok=false) {d.get('errors')}")
            continue
        items = d.get('items') or []
        counts = d.get('counts') or {}
        for promo, least in MIN[name].items():
            n = counts.get(promo) or sum(1 for i in items if i.get('promo') == promo)
            if n < least:
                problems.append(f'{name} {promo}: {n}건 (최소 {least}건) — 수집이 덜 됐다')
    print('오늘', today, '· CU', _count('cu_live'), '· 세븐', _count('seven_live'))
    if problems:
        print('중단 이유:')
        for p in problems:
            print(' -', p)
        print('\n한국 IP 수집이 오늘 돌지 않았다. 주환님 PC 의 작업 스케줄러(collect_kr)를 확인한다.')
        return 1
    print('한국 수집분 확인 OK')
    return 0


def _count(folder):
    p = os.path.join(RES, folder, 'collect.json')
    if not os.path.exists(p):
        return '없음'
    d = json.load(open(p))
    return f"{len(d.get('items') or [])}건({d.get('collected')})"


if __name__ == '__main__':
    sys.exit(main())
