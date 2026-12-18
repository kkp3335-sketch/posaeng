#!/usr/bin/env python3
"""표기만 다른 '같은 상품' 이름 잇기 — 사진 교차 매칭의 안전장치 (2026-12-18 추가).

왜 필요한가
  세븐 목록 이름은 CU·GS25 이름, 세븐 앱 카탈로그 이름과 같은 상품인데도 표기가 달라
  ( `더위사냥제로디카페인 140` ↔ `더위사냥제로디카페인140ml`,
    `NEW숯불구이바` ↔ `숯불구이바`, `롯데)칠성사이다제로유자500ML` ↔ `칠성사이다제로유자 500ml` )
  이름 완전 일치로만 잇던 사진 매칭에서 빠졌다. 이 모듈이 '표기 차이'만 다른지 판정한다.

안전 원칙 — 다른 상품·다른 용량·다른 맛에 사진을 붙이지 않는다
  1) 숫자는 전부 100% 일치해야 한다. 숫자 개수까지 같아야 한다.
     → `750ml` ↔ `750ml(6입)` 은 숫자가 [750] vs [750,6] 이라 다르다(6입 묶음 상품).
     → `140` ↔ `140ml` 는 숫자가 둘 다 [140] 이라 같다(허용).
  2) 단위는 같거나 한쪽만 비어 있을 때만 본다. 부피·무게(ML·L·G·KG·MG)는 글자까지 같아야 한다.
     `500ml` ↔ `500g` 은 다르다. 개수(입·개·EA·T·P·매·포·봉·정·스틱·조각·팩)는 서로 같은 뜻으로 본다
     (`20T` ↔ `20입`).
  3) 괄호 안 내용은 절대 지우지 않는다 — 빼빼로(조앤프렌즈)와 (우사하나) 같은 에디션을 섞지 않는다.
  4) 제조사 접두어(`롯데)`, `CJ)`, `하겐)`, `1롯데)`)는 뺀다. 같은 상품인데 한쪽에만 적혀 있으면
     바로 같은 상품이다(1등급). 양쪽에 **서로 다른** 제조사가 적힌 경우(`롯데)X` ↔ `CSR)X`,
     `빙그레)부라보…` ↔ `해태)부라보…`)는 앱이 화면에 보여 주는 이름이 같은 경우라 2차 근거로 두고,
     **가격까지 같을 때만** 쓴다(3등급). 단 세븐 자체 브랜드(`PB)`)는 다른 회사 사진을 붙이지 않는다.
  5) `NEW`/`New` 접두어는 세븐 목록이 신상품에 붙이는 표시라 뺀다.
  6) 캔·병·페트 표기 차이(`500ml캔` ↔ `500ml`)는 근거가 약한 단계로 두고,
     부르는 쪽이 **가격까지 같을 때만** 쓴다.

판정 등급
  0 = 다른 상품
  1 = 표기만 다름(제조사 한쪽만 적힘·NEW·단위 표기)          — 그대로 써도 된다
  2 = 1 + 캔·병 표기 차이                                — 가격이 같아야 쓴다
  3 = 1 + 제조사가 서로 다르게 적힘(앱 표시 이름은 같음)      — 가격이 같아야 쓴다
  4 = 2 + 3                                             — 가격이 같아야 쓴다
"""
import re
import unicodedata

# 이름 앞 제조사 표시: '롯데)', 'CJ)', '하겐)', '1롯데)', '서주푸드)', '비어케이)' …
_MFR = re.compile(r'^([가-힣A-Za-z0-9]{1,8})\)')
_NEW = re.compile(r'^NEW(?![A-Za-z0-9])')

# 세븐 자체(Private Brand) 표시 — 다른 회사 제품 사진을 붙이면 안 된다
_PB = {'PB', '7ELEVEN', '7ELEVEN)', '세븐', '세븐일레븐', 'PL', 'SEVEN'}

# 숫자: 4.5 / 7,0 / 3,000 / 140
_NUM = re.compile(r'\d+(?:[.,]\d+)*')

# 단위 — 긴 것부터. 뒤에 영문·숫자가 붙으면 단위가 아니라 이름의 일부다('MP3', '500GX2').
# 한글은 막지 않는다 — '330ML캔', '500G짜리' 처럼 용기·수식어가 바로 붙는 표기가 흔하다.
_VOL = ['ML', 'KG', 'MG', 'G', 'L']
_CNT = ['EA', '입', '개', '매', '포', 'T', '정', '스틱', '조각', '팩', '봉', 'P']
_UNIT = re.compile(r'(?:(%s))(?![A-Za-z0-9])' % '|'.join(
    re.escape(u) for u in sorted(_VOL + _CNT, key=len, reverse=True)))

# 용기 표기 — 2단계(약한 근거)에서만 지운다
_BOTTLE = re.compile(r'(?:캔|병|페트|펫)(?![가-힣])')


def _norm(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s or '').upper())


def _num_value(tok):
    """'3,000' → 3000, '7,0' → 7.0, '4.5' → 4.5 (쉼표가 소수점인지 천단위인지 가른다)"""
    if ',' in tok and '.' not in tok:
        head, _, tail = tok.partition(',')
        if len(head) <= 3 and len(tail) == 3 and tail.isdigit():
            return head + tail                 # 3,000 = 3000
        return head + '.' + tail               # 4,5 = 4.5
    return tok.replace(',', '')


def parse(name):
    """이름 → {prefix, nums[(숫자, 단위)], skel, skel_loose}

    skel 은 숫자를 '#' 로 바꾼 뼈대다(단위는 nums 에 따로 담는다).
    skel_loose 는 여기서 캔·병·페트까지 지운 뼈대다(2단계 판정용).
    """
    t = _norm(name)
    prefix = ''
    m = _MFR.match(t)
    if m:
        prefix = m.group(1)
        t = t[m.end():]
    t = _NEW.sub('', t)

    nums, skel, i = [], [], 0
    for m in _NUM.finditer(t):
        skel.append(t[i:m.start()])
        skel.append('#')
        num = _num_value(m.group(0))
        rest = t[m.end():]
        u = _UNIT.match(rest)
        unit = u.group(1) if u else ''
        if unit:
            rest = rest[len(unit):]
        nums.append((num, unit))
        i = m.end() + (len(unit) if unit else 0)
    skel.append(t[i:])
    strict = ''.join(skel)
    return {'prefix': prefix, 'nums': nums, 'skel': strict,
            'skel_loose': _BOTTLE.sub('', strict)}


def _units_ok(u1, u2):
    if not u1 or not u2:
        return True                            # 한쪽만 단위 표기 생략(140 ↔ 140ml)
    if u1 == u2:
        return True
    return u1 in _CNT and u2 in _CNT           # 20T ↔ 20입 (개수는 같은 뜻)


def _nums_ok(a, b):
    if len(a) != len(b):
        return False
    return all(n1 == n2 and _units_ok(u1, u2) for (n1, u1), (n2, u2) in zip(a, b))


def _mfr_level(p1, p2):
    """제조사 표기가 같은 상품을 가리키는가 → 0(같음·한쪽만) / 3(서로 다르게 적힘) / -1(쓰면 안 됨)"""
    if not p1 or not p2 or p1 == p2:
        return 0
    if p1 in _PB or p2 in _PB:
        return -1                     # 세븐 자체 브랜드 상품 — 다른 회사 사진을 붙이지 않는다
    return 3


def level(pa, pb):
    """미리 parse() 한 두 이름의 등급 — 0(다름) / 1·2·3·4(같은 상품, 숫자 클수록 근거가 약함)"""
    m = _mfr_level(pa['prefix'], pb['prefix'])
    if m < 0:
        return 0
    if len(pa['nums']) != len(pb['nums']) or not _nums_ok(pa['nums'], pb['nums']):
        return 0
    weak = 2 if m else 0          # 제조사가 서로 다르게 적혔으면 근거가 약한 단계로 내린다
    if pa['skel'] == pb['skel']:
        return 1 + weak
    if pa['skel_loose'] == pb['skel_loose']:
        # 캔·병을 지웠을 때만 같아지는 경우 — 용기만 다른 같은 상품일 수도, 다른 상품일 수도 있다
        return 2 + weak
    return 0


def same(a, b):
    """두 이름이 표기만 다른 같은 상품인가 (등급 1 이상)"""
    return level(parse(a), parse(b)) > 0


class TwinIndex:
    """이름 → 행 색인. 같은 상품 후보를 등급과 함께 돌려준다."""

    def __init__(self):
        self._strict = {}
        self._loose = {}

    def add(self, name, payload):
        p = parse(name)
        if not p['skel']:
            return
        self._strict.setdefault(p['skel'], []).append((p, payload))
        if p['skel_loose'] != p['skel']:
            self._loose.setdefault(p['skel_loose'], []).append((p, payload))

    def lookup(self, name):
        """[(payload, 등급)] — 뼈대가 같은 후보가 있으면 캔·병만 다른 후보는 돌려주지 않는다."""
        p = parse(name)
        if not p['skel']:
            return []
        for bucket, key in ((self._strict, p['skel']), (self._loose, p['skel_loose'])):
            out, seen = [], set()
            for c, payload in bucket.get(key, []):
                lv = level(p, c)
                if lv and id(payload) not in seen:
                    out.append((payload, lv))
                    seen.add(id(payload))
            if out:
                return out
        return []
