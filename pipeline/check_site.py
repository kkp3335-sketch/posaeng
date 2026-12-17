#!/usr/bin/env python3
"""빌드된 site/ 를 헤드리스로 열어 확인한다 — 배포 전 마지막 눈.

    python3 pipeline/check_site.py            # 사이트 폴더를 임시 HTTP 서버로 띄워 검사
    python3 pipeline/check_site.py --shot out.png

확인 항목
  · data.json 이 실제로 fetch 되는지(오프라인이면 여기서 걸린다)
  · 카드 수 · 스프라이트 참조 · 깨진 이미지 · 콘솔 오류
  · 광고 자리(.adbar)가 앱 모드(#app)에서 숨겨지는지

개발용 도구다(playwright 필요) — 배포 파이프라인에서는 돌리지 않는다.
"""
import argparse
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(BASE, '..'))
SITE = os.path.join(ROOT, 'site')


def serve(directory):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f'http://127.0.0.1:{httpd.server_address[1]}/index.html'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--shot', default='')
    a = ap.parse_args()
    if not os.path.exists(os.path.join(SITE, 'data.json')):
        print('site/data.json 없음 — build_site.py 먼저')
        return 1
    httpd, url = serve(SITE)
    errors = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                                locale='ko-KR', color_scheme='light')
            page = ctx.new_page()
            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(url)
            page.wait_for_timeout(1200)
            info = page.evaluate("""() => ({
              cards: document.querySelectorAll('.card').length,
              sprites: document.querySelectorAll('.sp').length,
              placeholders: document.querySelectorAll('.ph').length,
              brokenImgs: [...document.images].filter(i => !i.complete || i.naturalWidth === 0).length,
              date: document.querySelector('.date b')?.textContent,
              tabs: [...document.querySelectorAll('.tab')].map(t => t.textContent.trim()).slice(0,6)
            })""")
            if a.shot:
                page.screenshot(path=a.shot)
            page.goto(url + '#app')
            page.wait_for_timeout(600)
            info['adbarHiddenInApp'] = page.evaluate(
                "() => getComputedStyle(document.querySelector('.adbar')).display === 'none'")
            b.close()
    finally:
        httpd.shutdown()
    print(json.dumps(info, ensure_ascii=False, indent=1))
    if errors:
        print('콘솔 오류:', errors[:5])
    ok = info['cards'] > 0 and info['brokenImgs'] == 0 and not errors
    print('OK' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
