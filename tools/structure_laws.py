#!/usr/bin/env python3
"""Optional semantic enhancement of public law HTML; never edit source data."""
import hashlib
import html
import json
import os
import re
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUM = r'[一二三四五六七八九十百千零〇兩0-9０-９]+'
ARTICLE = re.compile(rf'^\s*第{NUM}[條点點](?:之{NUM})?(?:\s*[【（(][^\n]*[】）)])?\s*$')
CHAPTER = re.compile(rf'^\s*第{NUM}[編章節款](?:\s+.*)?\s*$')
DECISION = re.compile(r'^\s*(主文|理由|事實認定主文|事實認定理由)[：:]?\s*$')
BODY = re.compile(r'<div class="article-body">(.*?)</div>', re.S)


class Text(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.feed(source)
        self.close()

    def handle_data(self, data):
        self.parts.append(data)


def render(content, decision):
    parts, toc, seen = [], [], {}
    chapter = False
    pending = []

    def flush_text():
        # Keep source line endings byte-for-byte in textContent, but put only
        # the actual prose in a pre-wrap block. Boundary newlines collapse
        # normally between blocks; CSS owns the visual inter-block spacing.
        value = ''.join(pending)
        pending.clear()
        start = len(value) - len(value.lstrip('\r\n'))
        end = len(value.rstrip('\r\n'))
        if start >= end:
            parts.append(html.escape(value))
            return
        parts.append(html.escape(value[:start]))
        parts.append('<span class="law-text">' + html.escape(value[start:end]) + '</span>')
        parts.append(html.escape(value[end:]))

    for line in content.splitlines(keepends=True):
        text = line.rstrip('\r\n')
        ending = line[len(text):]
        level = 0
        kind = ""
        if decision and DECISION.fullmatch(text):
            level, kind = 2, "section"
        elif not decision and CHAPTER.fullmatch(text):
            level, chapter, kind = 2, True, "chapter"
        elif not decision and ARTICLE.fullmatch(text):
            level, kind = (3 if chapter else 2), "article"
        if not level:
            pending.append(line)
            continue
        flush_text()
        # Preserve pilot anchor convention and keep repeated headings distinct.
        key = re.sub(r'\s+', '', text)
        base = 'law-' + hashlib.sha256(key.encode()).hexdigest()[:16]
        seen[base] = seen.get(base, 0) + 1
        anchor = base if seen[base] == 1 else f'{base}-{seen[base]}'
        toc.append((anchor, text.strip()))
        parts.append(f'<h{level} id="{anchor}" class="law-heading law-heading-{kind}">{html.escape(text)}</h{level}>' + ending)
    flush_text()
    body = ''.join(parts)
    if ''.join(Text(body).parts) != content:
        raise ValueError('rendered text differs from public source')
    nav = ('<nav aria-label="文件段落導覽"><details><summary>文件段落導覽</summary><ul>'
           + ''.join(f'<li><a href="#{a}">{html.escape(t)}</a></li>' for a, t in toc)
           + '</ul></details></nav>') if toc else ''
    return nav, body, len(toc)


def atomic_write(path, value):
    # Same directory, atomic replacement. Original survives a failed write.
    fd, name = tempfile.mkstemp(prefix='.law-', suffix='.tmp', dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(value.encode('utf-8'))
        tmp.chmod(path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def structure_one(path, row):
    content = row.get('content')
    if not content or not isinstance(content, str):
        return 0, 'unstructured'
    # Byte decoding avoids universal-newline conversion (CRLF is source text).
    source = path.read_bytes().decode('utf-8')
    matches = list(BODY.finditer(source))
    if len(matches) != 1 or matches[0].group(1) != html.escape(content, quote=True):
        # A future template may use different markup. Never overwrite it.
        raise ValueError('original static body does not match expected plain HTML')
    match = matches[0]
    decision = ('事實認定書' in (row.get('title') or '')
                or (row.get('category') or '').startswith('事實認定'))
    nav, body, count = render(content, decision)
    if not count:
        return 0, 'unstructured'
    if ''.join(Text(body).parts) != content:
        raise ValueError('candidate body differs from public source')
    updated = source[:match.start()] + nav + '<div class="article-body law-structured">' + body + '</div>' + source[match.end():]
    atomic_write(path, updated)
    return count, 'structured'


def process(root=ROOT):
    data = json.loads((root / 'data/public.json').read_bytes())
    if data.get('ok') is not True or not isinstance(data.get('regulations'), list):
        raise ValueError('invalid public export')
    rows = data['regulations']
    ids = [r['id'] for r in rows]
    if any(not isinstance(i, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', i) for i in ids) or len(ids) != len(set(ids)):
        raise ValueError('invalid or duplicate public regulation ID')
    stats = dict(structured=0, unstructured=0, fallback=0, anchors=0)
    for row in rows:
        path = root / 'regulations' / (row['id'] + '.html')
        # A missing base document is not an optional enhancement failure.
        if not path.is_file():
            raise FileNotFoundError(path)
        try:
            count, status = structure_one(path, row)
        except Exception as exc:
            # Escape annotation controls; do not print private/whole document text.
            print(f'Warning: regulation {row["id"]} kept original HTML ({type(exc).__name__})')
            count, status = 0, 'fallback'
        stats[status] += 1
        stats['anchors'] += count
        print(f'{row["id"]}: {status}, {count} anchors')
    print(f'Law structure: {stats}')
    return stats


if __name__ == '__main__':
    process()
