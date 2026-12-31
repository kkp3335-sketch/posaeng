#!/usr/bin/env python3
"""월초 '재고 정리 중' 셔터 + PC 예약작업 4중 트리거 회귀 테스트 (2027-01-01).

    python3 pipeline/tests/test_month_shutter.py

무엇을 지키나
  1) 셔터는 순수 CSS·HTML·JS — 외부 이미지·외부 스크립트 0 (1.0.7 WebView에서 추가 다운로드 없이 즉시 렌더).
  2) 셔터 조건은 '한국 시간 지금 YYYY-MM > data.collected의 YYYY-MM' 뿐 — 반대로(미래 데이터) 내리면 안 된다.
  3) 셔터는 transform: translateY(-100%) 전환으로 열리고, 세션(sessionStorage) 동안만 '잠깐 보기'가 유지된다.
  4) build_site.py 가 데이터 로드(boot) 직후 applyMonthGuard(d.collected) 를 부르고, 템플릿 앵커가 살아 있다.
  5) pc/install_task.ps1 은 PosaengCollect 를 00:05·00:30·01:00·06:00 4회 + -WakeToRun 으로 등록한다.
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.normpath(os.path.join(BASE, '..'))
ROOT = os.path.normpath(os.path.join(PIPE, '..'))

fails = []


def check(ok, msg):
    if ok:
        print('  OK  ', msg)
    else:
        fails.append(msg)
        print('  FAIL', msg)


def main():
    tpl = open(os.path.join(PIPE, 'page2.template.html'), encoding='utf-8').read()
    site = open(os.path.join(PIPE, 'build_site.py'), encoding='utf-8').read()
    ps = open(os.path.join(ROOT, 'pc', 'install_task.ps1'), encoding='utf-8-sig').read()

    print('[1] 템플릿 — 셔터 마크업·CSS·JS')
    for frag in ('id="shClip"', 'id="shRecover"', 'id="shPeek"', 'id="shTodayMonth"',
                 '재고 정리 중', '월초 점검 중', '완료되면 셔터가 자동으로 열립니다',
                 '잠시 후 다시 열어 주세요', '행사 잠깐 보기', '셔터 다시 내리기'):
        check(frag in tpl, f'템플릿에 {frag!r} 포함')
    check('.sh-clip.open .sh-move{transform:translateY(-100%)}' in tpl,
          '셔터 올림 = transform: translateY(-100%) CSS 전환')
    check('transition:transform' in tpl, '셔터 transform 전환 있음')

    # 로프(세로 줄)는 레일(13px)에서 팻말 윗변(.sh-sign top)까지만 — 팻말 아래로 뚫고 셔터 바닥까지 내려가면 안 된다
    m_sign = re.search(r'\.sh-sign\{[^}]*top:(\d+)px', tpl)
    m_rope = re.search(r'\.sh-rope\{([^}]*)\}', tpl)
    rtop = re.search(r'top:(\d+)px', m_rope.group(1)) if m_rope else None
    rheight = re.search(r'height:(\d+)px', m_rope.group(1)) if m_rope else None
    check(m_sign is not None and m_rope is not None and rtop is not None and rheight is not None,
          '로프 규칙은 top·height 로 끝을 정한다')
    if m_sign and m_rope and rtop and rheight:
        check('bottom:' not in m_rope.group(1), '로프에 bottom:0 없음')
        check(int(rtop.group(1)) + int(rheight.group(1)) == int(m_sign.group(1)),
              f'로프 끝 {int(rtop.group(1)) + int(rheight.group(1))}px = 팻말 윗변 {int(m_sign.group(1))}px')
        check(int(rtop.group(1)) == 13, '로프 시작 = 검정 레일(13px)')

    # 셔터 구역(주석 ~ .sh-recover.on)에는 url(·@import·<img>·fetch 가 없어야 한다 — 외부 자원 0
    m = re.search(r'/\* ── 월초 재고 정리 셔터.*?\.sh-recover\.on\{[^}]*\}', tpl, re.S)
    check(m is not None, '셔터 CSS 블록 존재')
    if m:
        css = m.group(0)
        check('url(' not in css and '@import' not in css and 'http' not in css,
              '셔터 CSS에 외부 이미지·주소 0 (추가 용량 0바이트)')
    h = re.search(r'<button class="sh-recover".*?<button class="sh-peek".*?</button>\s*</div>\s*</div>', tpl, re.S)
    check(h is not None and '<img' not in h.group(0), '셔터 마크업에 <img> 없음')

    js_start = tpl.find('// ── 월초 재고 정리 셔터 (2027-01-01)')
    js_end = tpl.find('window.addEventListener(\'resize\', layout);')
    js = tpl[js_start:js_end] if js_start >= 0 and js_end > js_start else ''
    check(bool(js), '셔터 JS 블록 존재')
    check("9 * 3600 * 1000" in js and 'getUTCFullYear' in js,
          '한국 시간(UTC+9) 기준 YYYY-MM 계산 — 기기 시간대와 무관')
    check('const mismatch = cur > SH.dataYm;' in js,
          '작동 조건: 지금 달 > 수집 달 (같거나 반대면 안 내림)')
    check("sessionStorage" in js and 'SH_KEY' in js, "'잠깐 보기'는 sessionStorage — 그 세션만")
    check('applyMonthGuard(d.collected' in js or 'applyMonthGuard(d.collected' in site, 'applyMonthGuard 정의·호출 연결')
    check('fetch(' not in js and 'http' not in js, '셔터 JS에 네트워크 호출 없음')
    check("classList.contains('sh-shut')" in tpl, '셔터 닫힘 중 스크롤 복원 차단')

    print('[2] build_site.py — 데이터 로드 직후 셔터 적용')
    check('applyMonthGuard' in site, 'build_site.py boot 에서 applyMonthGuard 호출')
    anchor = 'normalizeState();\nrenderTabs(); renderChips(); renderGrid();\nrestoreViewScroll();\n</script>'
    check(anchor in tpl, 'build_site.py boot 치환 앵커가 템플릿에 그대로 있음')
    boot_idx = site.find('applyMonthGuard(d.collected')
    restore_ok = re.search(r"applyMonthGuard\(d\.collected[^\n]*\n  \} catch", site) is not None
    check(boot_idx > 0 and restore_ok, 'applyMonthGuard 호출 위치 = P·C 대입 뒤(같은 try 블록)')
    check('const P = __PRODUCTS__;' in tpl and 'let P = [];' in site,
          '템플릿은 빌드 때 fetch 모드로 치환되는 구조 그대로')

    print('[3] pc/install_task.ps1 — 4회 트리거 + -WakeToRun')
    times = re.findall(r"New-ScheduledTaskTrigger -Daily -At '(\d{2}:\d{2})'", ps)
    check(times == ['00:05', '00:30', '01:00', '06:00'], f'트리거 4회 00:05·00:30·01:00·06:00 (실제 {times})')
    check("$daily = @(" in ps, '$daily 가 트리거 배열')
    check('-WakeToRun' in ps, '-WakeToRun (절전이어도 깨워서 실행)')
    check("-At '00:00'" not in ps, '옛 00:00 단일 트리거 제거')
    check("Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings" in ps,
          'PosaengCollect·PosaengCollectBoot 둘 다 같은 방식으로 등록')
    check("'PosaengCollectBoot'" in ps and 'New-ScheduledTaskTrigger -AtLogOn' in ps,
          '로그온 따라잡기(PosaengCollectBoot) 유지')

    print()
    if fails:
        print(f'실패 {len(fails)}건')
        return 1
    print('전부 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
