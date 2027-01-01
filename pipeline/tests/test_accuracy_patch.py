#!/usr/bin/env python3
"""편의점 민원제로 정확도 패치 회귀 테스트 (2027-01-01).

    python3 pipeline/tests/test_accuracy_patch.py

무엇을 지키나
  1) GS25 '할인' 302건 표시 규칙 — 템플릿은 큰 금액에 공식 정가(o)를, '앱할인' 배지 + 작은 보조 줄
     ('우리동네GS 앱가 … (…%)')로만 앱가(p)를 보여준다. 상세 시트는 정가·우리동네GS(픽업·배달) 할인가를
     둘 다 적고 "매장에서는 정가 이하로 판매됩니다" 안내를 붙인다. 데이터 필드(p·o·r)는 그대로.
  2) 세븐일레븐 '할인' 정가 파싱 — 2027-01-01 실측 마크업(<del><span class="hide">할인가</span>1,700</del>)
     에서 orig(정가)가 복원되고 할인율(r)이 계산된다.
  3) 꿀조합 총액 — GS25 앱할인 재료는 공식 정가(o)로 계산한다(치즈폭포 라면 5,300원).
  4) unit_for 2+1 = 2p/3 · 3+1 = 3p/4.
  5) pc/collect_daily.ps1 — 06:00 이후 하루 한 번 오전 재수집 + 완료 마커(중복 방지).
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.normpath(os.path.join(HERE, '..'))
ROOT = os.path.normpath(os.path.join(PIPE, '..'))
sys.path.insert(0, PIPE)
import build_all        # noqa: E402
import build_combos    # noqa: E402
import build_seven_rows  # noqa: E402
from collect_kr import SevenParser   # noqa: E402

fails = []


def check(ok, msg):
    print(('  OK   ' if ok else '  FAIL ') + msg)
    if not ok:
        fails.append(msg)


# 2027-01-01 세븐 공식 할인 탭 실측 마크업 (감사 보고서 §3)
SEVEN_DISCOUNT_HTML = '''<ul class="list_product"><li>
<ul class="tag_list_01"><li class="ico_tag_06">할인</li></ul>
<div class="pic_product"><div class="pic_product">
<img src="/upload/product/8801069/186351.1.jpg" alt="남양)요구르트그란데280ml">
<div class="infowrap"><div class="name">남양)요구르트그란데280ml</div>
<div class="price"><span>1,500</span></div></div></div></div>
<dl class="product_content">
<dt><span class="tit_product">남양)요구르트그란데280ml</span></dt>
<dd class="price_list"><span><del><span class="hide">할인가</span>1,700></del></span> <span>1,500</span></dd>
</dl>
<a href="javascript: fncGoView('061554');" class="btn_product_01"><span class="hide">상품 상세정보 바로가기</span></a>
</li></ul>'''


def test_unit_for():
    print('[1] unit_for — 2+1 = 2p/3, 3+1 = 3p/4')
    check(build_all.unit_for(3900, '2+1') == 2600, f"2+1 3,900원 → 2,600원 (실제 {build_all.unit_for(3900, '2+1')})")
    check(build_all.unit_for(1600, '2+1') == 1067, f"2+1 1,600원 → 1,067원 (실제 {build_all.unit_for(1600, '2+1')})")
    check(build_all.unit_for(1700, '3+1') == 1275, f"3+1 1,700원 → 1,275원 (실제 {build_all.unit_for(1700, '3+1')})")
    check(build_all.unit_for(2000, '1+1') == 1000, '1+1 2,000원 → 1,000원')
    check(build_all.unit_for(2000, '할인') is None, '할인은 단가 없음')
    check(not (build_all.unit_for(3900, '2+1') == round(3900 / 3)), '예전 p/3 공식(1,300원)이 아니다')


def test_seven_orig():
    print('[2] 세븐 할인 파서 — <del> 안 <span class="hide">할인가</span> 뒤 정가 복원')
    p = SevenParser()
    p.feed(SEVEN_DISCOUNT_HTML)
    check(len(p.cards) == 1, f'카드 1장 (실제 {len(p.cards)})')
    c = p.cards[0] if p.cards else {}
    check(c.get('price') == 1500, f"할인가 1,500 (실제 {c.get('price')})")
    check(c.get('orig') == 1700, f"정가 1,700 복원 (실제 {c.get('orig')}) — 예전에는 None")
    check(c.get('orig', 0) > c.get('price', 0), 'orig > price')
    check(c.get('tags') == ['할인'], f"배지 {c.get('tags')}")

    print('[2-1] 할인율 계산 (build_seven_rows.discount_rate)')
    dr = build_seven_rows.discount_rate
    check(dr(1700, 1500) == 12, f'1,700 → 1,500 = 12% (실제 {dr(1700, 1500)})')
    check(dr(3900, 3300) == 15, f'3,900 → 3,300 = 15% (실제 {dr(3900, 3300)})')
    check(dr(1600, 1200) == 25, f'1,600 → 1,200 = 25% (실제 {dr(1600, 1200)})')
    check(dr(None, 1500) is None, '정가 없으면 None')
    check(dr(1500, 1500) is None, '정가 == 할인가면 None')

    print('[2-2] build_all.load_seven_rows — seven_rows.json 의 orig·rate 를 data.json 레코드로 넘긴다')
    tmp = tempfile.mkdtemp(prefix='posaeng_acc_')
    old_res = build_all.RES
    try:
        os.makedirs(os.path.join(tmp, 'seven_live'), exist_ok=True)
        rows = [
            dict(code='061554', name='남양)요구르트그란데280ml', price=1500, promo='할인',
                 orig=1700, rate=12, gift='', img='', isNew=False, likes=0),
            # 예전 build_seven_rows 가 만든 rate 없는 행도 orig 로부터 계산한다
            dict(code='062604', name='덴마크)소화가잘되는우유900ml', price=3300, promo='할인',
                 orig=3900, gift='', img='', isNew=False, likes=0),
            dict(code='000001', name='세븐)1+1상품', price=2000, promo='1+1', orig=None,
                 gift='', img='', isNew=False, likes=0),
        ]
        json.dump(rows, open(os.path.join(tmp, 'seven_live', 'seven_rows.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False)
        build_all.RES = tmp
        out = build_all.load_seven_rows()
    finally:
        build_all.RES = old_res
        shutil.rmtree(tmp, ignore_errors=True)
    by = {r['code']: r for r in out}
    check(by['061554']['orig'] == 1700 and by['061554']['rate'] == 12,
          f"정가·할인율 유지 {by['061554'].get('orig')}/{by['061554'].get('rate')}")
    check(by['062604']['orig'] == 3900 and by['062604']['rate'] == 15,
          f"rate 없던 행도 계산 {by['062604'].get('orig')}/{by['062604'].get('rate')}")
    check(by['000001']['orig'] is None and by['000001']['rate'] is None, '1+1 상품은 orig·rate 없음')


def test_combo_prices():
    print('[3] 꿀조합 — GS25 앱할인 재료는 공식 정가(o)로 견적')
    check(build_combos.combo_price(dict(b='GS25', pr='할인', p=1600, o=2000)) == 2000,
          'GS25 할인: p=1,600 앱가, o=2,000 정가 → 2,000')
    check(build_combos.combo_price(dict(b='GS25', pr='2+1', p=1600)) == 1600, '2+1 은 p 그대로')
    check(build_combos.combo_price(dict(b='7ELEVEN', pr='할인', p=1500, o=1700)) == 1500,
          '세븐 할인은 p(공식 할인가) 그대로')
    check(build_combos.combo_price(dict(b='GS25', pr='할인', p=1500)) == 1500, 'o 없으면 p')

    products_full = {'products': [
        dict(brand='GS25', code='8801045571638', name='오뚜기)진라면매운맛(대컵)', disp='진라면매운맛(대컵)',
             price=1600, promo='2+1', cat='간편식', img='', orig=None, rate=None, bundle=''),
        dict(brand='GS25', code='8801115691181', name='서울)체다슬라이스치즈54G', disp='체다슬라이스치즈 54G',
             price=1600, promo='할인', cat='유제품', img='', orig=2000, rate=20, bundle=''),
        dict(brand='GS25', code='8801104666428', name='빙그레)통모짜스트링치즈18G', disp='통모짜스트링치즈 18G',
             price=1700, promo='2+1', cat='유제품', img='', orig=None, rate=None, bundle=''),
    ]}
    tmp = tempfile.mkdtemp(prefix='posaeng_acc_')
    old_res = build_combos.RES
    try:
        build_combos.RES = tmp
        out, skipped = build_combos.build(products_full, {}, '2027-01-01', lambda n: '간편식')
    finally:
        build_combos.RES = old_res
        shutil.rmtree(tmp, ignore_errors=True)
    cheese = [c for c in out if c['id'] == 'cheese-waterfall-ramen-gs25']
    check(len(cheese) == 1, f'치즈폭포 라면 조합 생성 (실제 {[c["id"] for c in out]})')
    if cheese:
        check(cheese[0]['tp'] == 5300, f"총액 5,300원 = 1,600 + 정가 2,000 + 1,700 (실제 {cheese[0]['tp']})")
        ci = [i for i in cheese[0]['ing'] if i['code'] == '8801115691181'][0]
        check(ci['p'] == 1600 and ci['o'] == 2000 and ci['r'] == 20,
              f"재료 레코드는 p=앱가 1,600 · o=정가 2,000 · r=20 유지 ({ci['p']}/{ci['o']}/{ci['r']})")


def test_template():
    print('[4] 템플릿 — GS25 앱할인 카드·상세 시트 규칙')
    tpl = open(os.path.join(PIPE, 'page2.template.html'), encoding='utf-8').read()
    for frag in (
        "function gsApp(p){ return !!(p && p.b === 'GS25' && p.pr === '할인' && p.o && p.o > p.p); }",
        "function gsAppLine(p){ return `우리동네GS 앱가 ${won(p.p)} (${gsAppRate(p)}%)`; }",
        "function comboTotal(c){ return c.ing.reduce((s, i) => s + (gsApp(i) ? i.o : i.p), 0); }",
        ">${gsa ? '앱할인' : p.pr}</span>",
        "<div class=\"price\">${(gsa ? p.o : p.p).toLocaleString('ko-KR')}<span>원</span></div>",
        "(!gsa && p.o) ? `<div class=\"was\">",
        "${gsa ? `<div class=\"appline\">${gsAppLine(p)}</div>` : (unitText(p) ? `<div class=\"unit\">${unitText(p)}</div>` : '')}",
        "<dt>우리동네GS(픽업·배달) 할인가</dt><dd>${won(p.p)} (${gsAppRate(p)}% 할인)</dd>",
        "오프라인 매장 판매가·혜택가는 앱과 다를 수 있으며, 매장에서는 정가 이하로 판매됩니다.",
        ".badge.appsale{background:var(--gs)}",
        ".appline{",
    ):
        check(frag in tpl, f'템플릿 조각 존재: {frag[:60]}…')
    # 카드 함수 안에 큰 금액 자리에 p(앱가)를 그대로 쓰던 옛 코드가 남아 있으면 안 된다
    card_fn = tpl[tpl.index('function card(p, showBrand){'):tpl.index('function bundleCard(p, el, showBrand){')]
    check("<div class=\"price\">${p.p.toLocaleString('ko-KR')}<span>원</span></div>" not in card_fn,
          '카드 함수에 옛 큰 금액(p) 코드 제거됨')
    check("<div class=\"price\">${(gsa ? p.o : p.p).toLocaleString('ko-KR')}<span>원</span></div>" in card_fn,
          '카드 함수 큰 금액 = gsa ? 정가(o) : p')
    # 시트 큰 금액은 gsApp 분기 안에서만 p, 밖은 기존 그대로
    check("`<div class=\"price\">${p.p.toLocaleString('ko-KR')}<span>원</span></div>${p.o ? `<div class=\"was\">" in tpl,
          '일반 할인(세븐/CU) 시트 표시는 기존 유지')
    # build_site.py 가 치환하는 앵커가 그대로 있어야 데이터 로드 부트가 붙는다
    check('normalizeState();\nrenderTabs(); renderChips(); renderGrid();\nrestoreViewScroll();\n</script>' in tpl,
          'build_site.py 부트 치환 앵커 유지')


def test_pc_script():
    print('[5] pc/collect_daily.ps1 — 06:00 이후 1회 오전 재수집 + 마커')
    ps = open(os.path.join(ROOT, 'pc', 'collect_daily.ps1'), encoding='utf-8-sig').read()
    for frag in (
        "$morningDone = Join-Path $logDir (\"morning-{0}.done\" -f $today)",
        "$morningRecollect = (-not $Force -and -not $ImagesOnly -and $nowHour -ge 6 -and -not (Test-Path $morningDone))",
        "if ($morningRecollect) {",
        "if ($nowHour -ge 6 -and (Test-Path $morningDone)) {",
        "Log \"오늘($today) 수집분이 이미 있어 끝냅니다.\"",
        "if (-not $ImagesOnly -and $Brand -eq 'all' -and $code -eq 0 -and $nowHour -ge 6) {",
        "Set-Content -Path $morningDone",
    ):
        check(frag in ps, f'PS 조각 존재: {frag[:55]}…')
    check(ps.index('Set-Content -Path $morningDone') > ps.index('git push 2>&1'),
          '마커는 수집·커밋·푸시 뒤에 기록된다')
    check(ps.index('$morningRecollect = ') < ps.index('if ($okCu -and $okSv) {'),
          '오전 재수집 판정이 오늘 수집분 확인보다 먼저 있다')
    check('-ImagesOnly' in ps and "Brand -eq 'all'" in ps, 'ImagesOnly·부분 브랜드 실행은 마커를 남기지 않는다')
    # 대괄호·중괄호·소괄호 균형(문자열 안의 괄호를 뺀 단순 확인)
    import re
    stripped = re.sub(r"'[^']*'", "''", ps)
    stripped = re.sub(r'"[^"]*"', '""', stripped)
    stripped = re.sub(r'#[^\n]*', '', stripped)
    for o, c in (('{', '}'), ('(', ')'), ('[', ']')):
        check(stripped.count(o) == stripped.count(c), f'PS 괄호 균형 {o}{c}: {stripped.count(o)}/{stripped.count(c)}')
    # 예약 작업 트리거 4회는 그대로
    it = open(os.path.join(ROOT, 'pc', 'install_task.ps1'), encoding='utf-8-sig').read()
    times = re.findall(r"New-ScheduledTaskTrigger -Daily -At '(\d{2}:\d{2})'", it)
    check(times == ['00:05', '00:30', '01:00', '06:00'], f'트리거 4회 유지 {times}')


def main():
    test_unit_for()
    test_seven_orig()
    test_combo_prices()
    test_template()
    test_pc_script()
    print()
    if fails:
        print(f'실패 {len(fails)}건')
        for f in fails:
            print(' -', f)
        return 1
    print('전부 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
