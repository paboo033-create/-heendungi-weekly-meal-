#!/usr/bin/env python3
"""흰둥이 초간단 식단 — 웹 index.html + data/*.json → Pickle 미니앱 단일 파일 동기화 (v2.6)

웹(index.html)은 실행 시 ./data/skus.json · ./data/recipes_core.json 을 fetch()로 불러옵니다.
Pickle 미니앱은 오프라인(네트워크 차단) 단일 HTML로 동작하므로, 같은 JSON 두 개를
`window.__EMBEDDED_DATA__` 로 메인 <script> 바로 앞에 주입한 사본을 만듭니다.

- 단일 원천: repos/heendungi-weekly-meal/data/skus.json + data/recipes_core.json
- 웹 index.html 에는 절대 주입하지 않습니다 (웹은 가볍게 유지).
- 함께 쓰이는 흰둥이 마스코트(heendungi.png)도 미니앱 폴더로 복사합니다.

사용법:
    python3 scripts/sync_miniapp.py
    python3 scripts/sync_miniapp.py --out /path/to/index.html
"""
import argparse
import json
import os
import shutil
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE_ROOT = os.path.normpath(os.path.join(REPO_ROOT, '..', '..'))
DEFAULT_OUT = os.path.join(WORKSPACE_ROOT, 'mini-apps', 'weekly-simple-meal', 'index.html')

MARK_START = '<!-- v2.6:EMBEDDED_DATA:START (scripts/sync_miniapp.py 자동 생성 — 직접 수정 금지) -->'
MARK_END = '<!-- v2.6:EMBEDDED_DATA:END -->'
MAIN_SCRIPT_NEEDLE = '<script>\n(function () {'


def load_json(path):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    return data


def js_json(payload):
    """JSON → <script> 안에 안전하게 넣을 수 있는 JS 리터럴."""
    s = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    s = s.replace('</', '<\\/').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    return s


def main():
    ap = argparse.ArgumentParser(description='Sync web index.html + data/*.json into the self-contained Pickle mini-app copy.')
    ap.add_argument('--out', default=os.environ.get('MEAL_MINIAPP_OUT', DEFAULT_OUT),
                    help='mini-app index.html output path (default: %s)' % DEFAULT_OUT)
    ap.add_argument('--repo', default=REPO_ROOT, help='repo root containing index.html and data/')
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    out_path = os.path.abspath(args.out)
    web_html_path = os.path.join(repo, 'index.html')
    skus_path = os.path.join(repo, 'data', 'skus.json')
    recipes_path = os.path.join(repo, 'data', 'recipes_core.json')

    if out_path == os.path.abspath(web_html_path):
        sys.exit('REFUSED: --out points at the web index.html. The web page must fetch data/*.json, never embed it.')

    skus = load_json(skus_path)
    recipes = load_json(recipes_path)
    if not skus.get('items'):
        sys.exit('data/skus.json has no items')
    if not recipes.get('recipes'):
        sys.exit('data/recipes_core.json has no recipes')

    with open(web_html_path, encoding='utf-8') as f:
        html = f.read()
    if MARK_START in html:
        sys.exit('REFUSED: web index.html already contains an embedded-data block; restore it from git first.')

    needle_at = html.find(MAIN_SCRIPT_NEEDLE)
    if needle_at < 0:
        sys.exit('main <script> block not found in web index.html')

    payload = {'schemaVersion': '2.6', 'generatedBy': 'scripts/sync_miniapp.py',
               'skus': skus, 'recipesCore': recipes}
    block = (MARK_START + '\n<script>window.__EMBEDDED_DATA__ = ' + js_json(payload) + ';</script>\n' + MARK_END + '\n')
    out_html = html[:needle_at] + block + html[needle_at:]

    out_dir = os.path.dirname(out_path)
    os.makedirs(out_dir, exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(out_html)

    # mascot image travels with the mini-app folder
    src_png = os.path.join(repo, 'heendungi.png')
    dst_png = os.path.join(out_dir, 'heendungi.png')
    if os.path.exists(src_png):
        need_copy = True
        if os.path.exists(dst_png):
            with open(src_png, 'rb') as a, open(dst_png, 'rb') as b:
                need_copy = a.read() != b.read()
        if need_copy:
            shutil.copyfile(src_png, dst_png)

    print('sync OK')
    print('  source  : %s (%d bytes)' % (web_html_path, os.path.getsize(web_html_path)))
    print('  skus    : %s (%d bytes, %d items)' % (skus_path, os.path.getsize(skus_path), len(skus['items'])))
    print('  recipes : %s (%d bytes, %d recipes)' % (recipes_path, os.path.getsize(recipes_path), len(recipes['recipes'])))
    print('  miniapp : %s (%d bytes)' % (out_path, os.path.getsize(out_path)))


if __name__ == '__main__':
    main()
