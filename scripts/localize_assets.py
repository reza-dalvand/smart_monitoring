#!/usr/bin/env python3
"""Download external CDN assets into static/vendor and rewrite templates to {% static %}."""
import os
import re
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / 'static'
VENDOR = STATIC / 'vendor'

CDN_HOSTS = {
    'cdn.jsdelivr.net', 'fastly.jsdelivr.net', 'gcore.jsdelivr.net',
    'unpkg.com', 'cdnjs.cloudflare.com', 'code.jquery.com',
    'fonts.googleapis.com', 'fonts.gstatic.com',
    'stackpath.bootstrapcdn.com', 'maxcdn.bootstrapcdn.com',
}
ASSET_EXT = ('.css', '.js', '.mjs', '.woff', '.woff2', '.ttf', '.eot', '.svg')

URL_RE = re.compile(r'https://[^"\'\s)>]+')
CSS_URL_RE = re.compile(r'url\(\s*[\'"]?([^\'")]+)[\'"]?\s*\)')

done, failed = {}, []


def is_asset(url):
    p = urlparse(url)
    return p.netloc in CDN_HOSTS or p.path.lower().endswith(ASSET_EXT)


def dest_for(url):
    p = urlparse(url)
    dest = VENDOR / (p.netloc + p.path).strip('/')
    if 'fonts.googleapis.com' in p.netloc and not dest.suffix:
        dest = dest.with_name(dest.name + '.css')
    return dest


def fetch(url):
    if url in done:
        return done[url]
    dest = dest_for(url)
    if not dest.exists():
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=40) as r:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.read())
            print('  downloaded:', url)
        except Exception as e:
            print('  FAILED:', url, '->', e)
            failed.append(url)
            done[url] = None
            return None
    rel = dest.relative_to(STATIC).as_posix()
    done[url] = rel

    if dest.suffix == '.css':
        text = dest.read_text(encoding='utf-8', errors='ignore')
        for ref in sorted(set(CSS_URL_RE.findall(text)), key=len, reverse=True):
            if ref.startswith(('data:', '#')):
                continue
            sub = fetch(urljoin(url, ref))
            if sub:
                new_rel = os.path.relpath(STATIC / sub, dest.parent).replace(os.sep, '/')
                text = text.replace(ref, new_rel)
        dest.write_text(text, encoding='utf-8')
    return rel


def add_load_static(text):
    if re.search(r'{%\s*load\s+[^%]*\bstatic\b', text):
        return text
    m = re.search(r'{%\s*extends\s+[^%]+%}', text)
    if m:
        return text[:m.end()] + '\n{% load static %}' + text[m.end():]
    return '{% load static %}\n' + text


def main():
    dirs = [ROOT / 'templates'] + sorted(ROOT.glob('*/templates'))
    changed = 0
    for d in dirs:
        for f in d.rglob('*.html'):
            text = original = f.read_text(encoding='utf-8')
            for url in sorted(set(URL_RE.findall(text)), key=len, reverse=True):
                if not is_asset(url):
                    continue
                rel = fetch(url)
                if rel:
                    text = text.replace(url, "{% static '" + rel + "' %}")
            if text != original:
                f.write_text(add_load_static(text), encoding='utf-8')
                print('rewrote:', f.relative_to(ROOT))
                changed += 1
    print(f'\n{changed} templates rewritten, {len(failed)} downloads failed')
    for u in failed:
        print(' failed:', u)


if __name__ == '__main__':
    main()