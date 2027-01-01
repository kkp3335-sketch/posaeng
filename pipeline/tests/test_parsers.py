#!/usr/bin/env python3
"""collect_kr.py 파서 테스트 — 실제 사이트에서 받은 카드 마크업(2026-12-12)을 그대로 넣는다.

    python3 pipeline/tests/test_parsers.py

왜 필요한가: CU·세븐은 해외 IP에서 접속이 막혀 GitHub Actions 에서 이 파서를 실제 HTML 로
시험할 수 없다. 그래서 실제 응답에서 확인한 마크업을 픽스처로 박아 두고, 파서가 이름·가격·
배지·사진을 정확히 뽑는지 여기서 검증한다. 사이트 마크업이 바뀌면 이 테스트가 먼저 깨진다.
"""
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from collect_kr import CUParser, SevenParser   # noqa: E402

CU_HTML = '''
<div class="prod_list_wrap"><ul>
<li class="prod_list">
	<a class="prod_item" href="javascript:view(785);">
		<div class="prod_wrap">
			<div class="prod_img">
				<img src="//tqklhszfkvzk6518638.edge.naverncp.com/product/8801094202606.png" alt="8801094202606.png" class="prod_img">
			</div>
			<div class="prod_text">
				<div class="name"><p>코카)스프라이트P500ml</p></div>
				<div class="price"><strong>2,400</strong><span class="won">원</span></div>
			</div>
		</div>
		<div class="badge"><span class="plus1">1+1</span></div>
		<div class="tag"><span class="best"><img src="/images/icon/tag_best.png" alt="New"></span></div>
	</a>
</li>
<li class="prod_list">
	<a class="prod_item" href="javascript:view(812);">
		<div class="prod_wrap">
			<div class="prod_img"><img src="//tqklhszfkvzk6518638.edge.naverncp.com/product/8801166234214.png" alt="x.png"></div>
			<div class="prod_text">
				<div class="name"><p>좋은)울날대16P</p></div>
				<div class="price"><strong>9,900</strong><span class="won">원</span></div>
			</div>
		</div>
		<div class="badge"><span class="plus2">2+1</span></div>
		<div class="tag"></div>
	</a>
</li>
</ul></div>
'''

SEVEN_HTML = '''
<ul class="list_product">
<li>
	<ul class="tag_list_01"><li class="ico_tag_06">1+1</li></ul>
	<div class="pic_product"><div class="pic_product">
		<img src="/upload/product/8801121/032145.1.jpg" alt="매일)두유고단백190ml" onload="Fn_ResizeImg(this,'163','130');">
		<div class="infowrap">
			<div class="name" style="">매일)두유고단백190ml</div>
			<div class="price" style=""><span>1,800</span></div>
		</div>
	</div></div>
	<dl class="product_content">
		<dt><span class="tit_product">매일)두유고단백190ml</span>
			<span class="like_wrap_01"><span class="ico_like_01"><span class="hide">좋아요</span></span>
			<span class="ico_like_02"><span class="ico_like_02_in">0</span></span></span></dt>
		<dd class="txt_product">매일)두유고단백190ml</dd>
		<dd class="price_list"><span>1,800</span></dd>
	</dl>
	<a href="javascript: fncGoView('062567');" class="btn_product_01"><span class="hide">상품 상세정보 바로가기</span></a>
</li>
<li>
	<ul class="tag_list_01"><li class="ico_tag_06">할인</li></ul>
	<div class="pic_product"><div class="pic_product">
		<img src="/upload/product/8801062/123456.1.jpg" alt="남양)딸기에몽190ml">
		<div class="infowrap"><div class="name">남양)딸기에몽190ml</div><div class="price"><span>1,400</span></div></div>
	</div></div>
	<dl class="product_content">
		<dt><span class="tit_product">남양)딸기에몽190ml</span></dt>
		<dd class="price_list"><del>할인가1,600></del><span>1,400</span></dd>
	</dl>
	<a href="javascript: fncGoView('061126');" class="btn_product_01"><span class="hide">상품 상세정보 바로가기</span></a>
</li>
'''

# 2027-01-01 공식 할인 탭(listMoreAjax.asp?pTab=4) 실측 마크업 — <del> 안에 <span class="hide">할인가</span> 가 들어간다.
# 예전 파서는 그 span 이 닫힐 때 mode 를 꺼서 정가(1,700)를 놓쳤다 → 세븐 할인 633건 orig 전건 null.
SEVEN_DISCOUNT_20270101_HTML = '''
<ul class="list_product">
<li>
	<ul class="tag_list_01"><li class="ico_tag_06">할인</li></ul>
	<div class="pic_product"><div class="pic_product">
		<img src="/upload/product/8801069/186351.1.jpg" alt="남양)요구르트그란데280ml" onload="Fn_ResizeImg(this,'163','130');">
		<div class="infowrap">
			<div class="name" style="">남양)요구르트그란데280ml</div>
			<div class="price" style=""><span>1,500</span></div>
		</div>
	</div></div>
	<dl class="product_content">
		<dt><span class="tit_product">남양)요구르트그란데280ml</span></dt>
		<dd class="price_list"><span><del><span class="hide">할인가</span>1,700></del></span> <span>1,500</span></dd>
	</dl>
	<a href="javascript: fncGoView('061554');" class="btn_product_01"><span class="hide">상품 상세정보 바로가기</span></a>
</li>
<li>
	<ul class="tag_list_01"><li class="ico_tag_06">할인</li></ul>
	<div class="pic_product"><div class="pic_product">
		<img src="/upload/product/8801155/721954.1.jpg" alt="덴마크)소화가잘되는우유900ml">
		<div class="infowrap">
			<div class="name" style="">덴마크)소화가잘되는우유900ml</div>
			<div class="price" style=""><span>3,300</span></div>
		</div>
	</div></div>
	<dl class="product_content">
		<dt><span class="tit_product">덴마크)소화가잘되는우유900ml</span></dt>
		<dd class="price_list"><span><del><span class="hide">할인가</span>3,900</del></span> <span>3,300</span></dd>
	</dl>
	<a href="javascript: fncGoView('062604');" class="btn_product_01"><span class="hide">상품 상세정보 바로가기</span></a>
</li>
</ul>
'''

SEVEN_GIFT_HTML = '''
<ul class="list_product">
<li>
	<ul class="tag_list_01"><li class="ico_tag_06">증정</li></ul>
	<a href="javascript: fncGoView('080421');" class="btn_product_01">
		<img src="/upload/product/8801/1.jpg" alt="CJ)오뎅한그릇(시원한맛)360g">
		<div class="name">CJ)오뎅한그릇(시원한맛)360g</div><div class="price"><span>3,900</span></div>
	</a>
	<a href="javascript: fncGoViewPre('135880');" class="btn_product_02">
		<img src="/upload/product/8801/2.jpg" alt="8801392181221">
		<div class="name">CJ)비비고찐만두112G</div><div class="price"><span>2,000</span></div>
	</a>
</li>
</ul>
'''

CU_PRICE_NO_WON_HTML = '''
<div class="prod_list_wrap"><ul>
<li class="prod_list">
	<a class="prod_item" href="javascript:view(908);">
		<div class="prod_wrap">
			<div class="prod_img"><img src="//tqklhszfkvzk6518638.edge.naverncp.com/product/8801119221117.png" alt="x.png"></div>
			<div class="prod_text">
				<div class="name"><p>하이트)하이트논알콜캔350</p></div>
				<div class="price"><strong>350</strong></div>
			</div>
		</div>
		<div class="badge"><span class="plus1">1+1</span></div>
	</a>
</li>
<li class="prod_list">
	<a class="prod_item" href="javascript:view(1744);">
		<div class="prod_text">
			<div class="name"><p>1 1쏘피)볼록맞춤울날중4P</p></div>
			<div class="price"><strong>2,000</strong><span class="won">원</span></div>
		</div>
	</a>
</li>
</ul></div>
'''

fails = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        fails.append(msg)


def main():
    print('CU 파서')
    p = CUParser()
    p.feed(CU_HTML)
    check(len(p.cards) == 2, f'카드 2장 (실제 {len(p.cards)})')
    if p.cards:
        c = p.cards[0]
        check(c['id'] == '785', f"상품ID {c['id']}")
        check(c['name'] == '코카)스프라이트P500ml', f"이름 {c['name']}")
        check(c['price'] == 2400, f"가격 {c['price']}")
        check(c['promo'] == '1+1', f"배지 {c['promo']}")
        check(c['img_url'] == 'https://tqklhszfkvzk6518638.edge.naverncp.com/product/8801094202606.png',
              f"사진 {c['img_url']}")
        check(c['isNew'] is True, 'New 표시')
    if len(p.cards) > 1:
        check(p.cards[1]['promo'] == '2+1', f"2+1 배지 {p.cards[1]['promo']}")
        check(p.cards[1]['isNew'] is False, 'New 아닌 카드')

    print('CU 파서 (가격에 "원"이 없을 때 — 2026-12-12 용량을 가격으로 읽은 사고)')
    p = CUParser()
    p.feed(CU_PRICE_NO_WON_HTML)
    check(p.no_won == 1, f'"원" 없이 버린 카드 1건 (실제 {p.no_won})')
    check(len(p.cards) == 1, f'유효 카드 1장 (실제 {len(p.cards)})')
    if p.cards:
        c = p.cards[0]
        check(c['price'] == 2000, f"가격은 '원' 붙은 2,000 (실제 {c['price']})")
        check(c['name'] == '쏘피)볼록맞춤울날중4P', f"배지 조각을 뗀 이름 (실제 {c['name']})")

    print('세븐 파서 (1+1 / 할인)')
    p = SevenParser()
    p.feed(SEVEN_HTML)
    check(len(p.cards) == 2, f'카드 2장 (실제 {len(p.cards)})')
    if p.cards:
        c = p.cards[0]
        check(c['code'] == '062567', f"코드 {c['code']}")
        check(c['name'] == '매일)두유고단백190ml', f"이름 {c['name']}")
        check(c['price'] == 1800, f"가격 {c['price']}")
        check(c['img_path'] == '/upload/product/8801121/032145.1.jpg', f"사진 {c['img_path']}")
        check(c['orig'] is None, '원가 없음')
    if len(p.cards) > 1:
        c = p.cards[1]
        check(c['price'] == 1400, f"할인가 {c['price']}")
        check(c['orig'] == 1600, f"원가 {c['orig']}")

    print('세븐 파서 (할인 — 2027-01-01 실측 마크업: <del><span class="hide">할인가</span>정가</del> <span>할인가</span>)')
    p = SevenParser()
    p.feed(SEVEN_DISCOUNT_20270101_HTML)
    check(len(p.cards) == 2, f'카드 2장 (실제 {len(p.cards)})')
    if len(p.cards) >= 2:
        c0, c1 = p.cards[0], p.cards[1]
        check(c0['code'] == '061554', f"코드 {c0['code']}")
        check(c0['name'] == '남양)요구르트그란데280ml', f"이름 {c0['name']}")
        check(c0['price'] == 1500, f"할인가 {c0['price']}")
        check(c0['orig'] == 1700, f"정가(취소선) {c0['orig']} — 예전에는 None")
        check(c0['orig'] > c0['price'], 'orig > price')
        check(c0['tags'] == ['할인'], f"배지 {c0['tags']}")
        check(c1['price'] == 3300 and c1['orig'] == 3900,
              f"두 번째 카드 할인가 {c1['price']} / 정가 {c1['orig']}")
        r0 = int((c0['orig'] - c0['price']) * 100 / c0['orig'] + 0.5)
        check(r0 == 12, f'할인율 계산 (1,700→1,500 = {r0}%)')

    print('세븐 파서 (덤증정 — 본상품 + 증정품)')
    p = SevenParser()
    p.feed(SEVEN_GIFT_HTML)
    check(len(p.cards) == 1, f'카드 1장 (실제 {len(p.cards)})')
    if p.cards:
        c = p.cards[0]
        check(c['code'] == '080421', f"본상품 코드 {c['code']}")
        check(c['name'] == 'CJ)오뎅한그릇(시원한맛)360g', f"본상품 이름 {c['name']}")
        check(c['price'] == 3900, f"본상품 가격 {c['price']}")
        check(c['gift'] == 'CJ)비비고찐만두112G', f"증정품 {c['gift']}")

    print()
    if fails:
        print(f'실패 {len(fails)}건')
        return 1
    print('전부 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
