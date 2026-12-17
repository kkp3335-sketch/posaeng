#!/usr/bin/env python3
"""한 번만 돌리는 이사 도구 — PDF 시절에 잘라낸 CU 사진의 검은 배경을 흰색으로.

2026-12-12 이전 파이프라인은 CU 목록을 인쇄(PDF)해 사진을 잘라 썼고, 그 PNG 는 투명 배경이
검정으로 굳어 있었다(상품이 검은 네모 위에 얹혀 보임). 지금 수집기는 CU CDN 에서 원본 PNG 를
받아 흰 배경에 합성하므로 새 사진은 문제가 없다 — 이 스크립트는 **이미 받아 둔 옛 사진**만 고친다.

    python3 backend/tools/fix_cu_black_bg.py ../img_src        # 미리보기 없이 바로 고침
    python3 backend/tools/fix_cu_black_bg.py ../img_src --dry  # 몇 장인지 세기만

방식: 테두리에서 시작해 '거의 검정' 픽셀을 따라가며 흰색으로 칠한다(flood fill).
상품 안쪽의 검은 부분은 테두리와 이어져 있지 않으므로 건드리지 않는다.
"""
import os
import sys
from collections import deque

import numpy as np
from PIL import Image


def whiten(path, dry=False):
    im = Image.open(path)
    if im.mode != 'RGB':
        return 'skip-mode'
    a = np.array(im)
    h, w, _ = a.shape
    dark = a.sum(axis=2) < 40
    seen = np.zeros((h, w), bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if dark[y, x] and not seen[y, x]:
                seen[y, x] = True; q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if dark[y, x] and not seen[y, x]:
                seen[y, x] = True; q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and dark[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True; q.append((ny, nx))
    frac = seen.sum() / (h * w)
    if frac < 0.05:
        return 'skip'
    if not dry:
        a[seen] = (255, 255, 255)
        Image.fromarray(a).save(path)
    return 'fixed'


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else '../img_src'
    dry = '--dry' in sys.argv
    n = 0
    for f in sorted(os.listdir(src)):
        if not f.startswith('cu_pid_') or not f.lower().endswith('.png'):
            continue
        r = whiten(os.path.join(src, f), dry)
        if r == 'fixed':
            n += 1
    print(('대상' if dry else '고침'), n, '건')


if __name__ == '__main__':
    main()
