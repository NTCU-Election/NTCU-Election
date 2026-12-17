#!/usr/bin/env python3
"""Fail-closed validation of staged ECS static publication. Standard library only."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://ntcu-election.github.io/NTCU-Election/'
ORG = '國立臺中教育大學學生會選舉委員會'
SCHOOL_ASSOC = '國立臺中教育大學學生會'
CHARTER = SCHOOL_ASSOC + '組織章程'
ORG_ID = BASE + '#organization'
ALIASES = {'中教大學生會選委會', '中教大學生會選舉委員會', '中教大選委會'}
NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
MAIN = ['', 'announcements.html', 'elections.html', 'archives.html',
        'candidates.html', 'results.html', 'regulations.html', 'documents.html', 'sitemap.html']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return path.read_bytes().decode('utf-8')


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.refs, self.canonicals = [], [], [], []
        self.robots, self.descriptions, self.ld, self.titles, self.h1s = [], [], [], [], []
        self.bodies, self.body_tags, self.headings = [], [], []
        self._body = False
        self._capture = None
        self._parts = []
        self.feed(text)
        self.close()
        require(not self._body and self._capture is None, 'unclosed content element')

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])
        for attr in ('href', 'src'):
            if a.get(attr):
                self.refs.append(a[attr])
        if tag == 'link' and 'canonical' in (a.get('rel') or '').lower().split():
            self.canonicals.append(a.get('href'))
        if tag == 'meta':
            key = (a.get('name') or '').lower()
            if key in ('robots', 'googlebot'):
                self.robots.append(a.get('content') or '')
            elif key == 'description':
                self.descriptions.append(a.get('content') or '')
        if tag == 'div' and 'article-body' in (a.get('class') or '').split():
            require(not self._body, 'nested article-body')
            self._body = True
            self.bodies.append([])
        elif self._body:
            self.body_tags.append(tag if tag != "span" or a == {"class": "law-text"} else "unexpected-span")
            if tag in ('h2', 'h3'):
                self.headings.append(a.get('id'))
        if tag in ('title', 'h1') or (tag == 'script' and a.get('type') == 'application/ld+json'):
            self._capture = tag
            self._parts = []

    def handle_endtag(self, tag):
        if self._body and tag == 'div':
            self._body = False
        if self._capture == tag:
            target = {'script': self.ld, 'title': self.titles, 'h1': self.h1s}[tag]
            target.append(''.join(self._parts))
            self._capture = None
            self._parts = []

    def handle_data(self, text):
        if self._body:
            self.bodies[-1].append(text)
        if self._capture:
            self._parts.append(text)


def local_path(url):
    require(url.startswith(BASE), f'URL outside ECS: {url}')
    path = url[len(BASE):]
    require(not urlsplit(url).query and not urlsplit(url).fragment
            and '..' not in path.split('/'), f'unsafe sitemap URL: {url}')
    return path or 'index.html'


def validate(root=ROOT):
    site = root / '_site'
    source = root / 'data/public.json'
    require((site / 'data/public.json').read_bytes() == source.read_bytes(), 'staged public.json differs from source')
    require({p.name for p in (site / 'data').iterdir()} == {'public.json'}, 'unexpected staged data files')
    d = json.loads(source.read_bytes())
    require(d.get('ok') is True, 'invalid public export')
    expected = {BASE + p for p in MAIN}
    detail = {}
    for kind in ('announcements', 'regulations'):
        rows = d[kind]
        require(isinstance(rows, list), f'{kind} not a list')
        ids = [r['id'] for r in rows]
        require(all(isinstance(i, str) and re.fullmatch(r'[A-Za-z0-9_-]+', i) for i in ids)
                and len(ids) == len(set(ids)), f'invalid or duplicate ID in {kind}')
        require({p.name for p in (site / kind).glob('*.html')} == {i + '.html' for i in ids},
                f'stale or missing {kind} pages')
        for row in rows:
            url = BASE + kind + '/' + row['id'] + '.html'
            expected.add(url)
            detail[url] = row

    xml = ET.parse(site / 'sitemap.xml').getroot()
    require(xml.tag == NS + 'urlset', 'invalid sitemap namespace/root')
    urls = []
    for node in xml:
        require(node.tag == NS + 'url', 'unexpected sitemap element')
        loc = node.findall(NS + 'loc')
        require(len(loc) == 1 and bool(loc[0].text), 'invalid sitemap loc')
        urls.append(loc[0].text)
        for mod in node.findall(NS + 'lastmod'):
            value = mod.text or ''
            if len(value) == 10:
                date.fromisoformat(value)
            else:
                datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(len(urls) == len(set(urls)) and set(urls) == expected, 'sitemap XML differs from public manifest')
    require(read(site / 'sitemap.txt').splitlines() == urls, 'XML and TXT sitemap differ')

    pages = {}
    anchors = 0
    for url in urls:
        path = site / local_path(url)
        require(path.is_file(), f'missing page: {url}')
        page = Page(read(path))
        pages[url] = page
        require(page.canonicals == [url], f'canonical mismatch: {url}')
        require(len(page.titles) == 1 and page.titles[0].strip(), f'missing title: {url}')
        require(len(page.h1s) == 1 and page.h1s[0].strip(), f'missing H1: {url}')
        require(len(page.descriptions) == 1 and page.descriptions[0].strip(), f'missing description: {url}')
        require(not any(re.search(r'\b(noindex|none)\b', v, re.I) for v in page.robots), f'blocked indexing: {url}')
        require(not any(n > 1 for n in Counter(page.ids).values()), f'duplicate HTML id: {url}')
        for block in page.ld:
            obj = json.loads(block)
            require(isinstance(obj, dict) and obj.get('@context') and (obj.get('@type') or obj.get('@graph')),
                    f'invalid JSON-LD object: {url}')
        for ref in page.refs:
            u = urlsplit(ref)
            if u.scheme or u.netloc:
                continue   # external user-supplied URLs are not fetched
            resolved = urlsplit(urljoin(url, ref))
            relative = unquote(resolved.path.removeprefix(urlsplit(BASE).path))
            require(resolved.path.startswith(urlsplit(BASE).path) and '..' not in relative.split('/'),
                    f'local link escapes site: {url}: {ref}')
            require((site / (relative or 'index.html')).is_file(), f'broken local link: {url}: {ref}')
            if not u.path and u.fragment:
                require(unquote(u.fragment) in page.ids, f'broken same-page anchor: {url}: {ref}')
        if url in detail:
            row = detail[url]
            title = row.get('title') or '未命名文件'
            content = row.get('content') or row.get('summary') or '尚無公開內文'
            require(page.h1s == [title] and page.titles == [title + '｜' + ORG], f'detail title mismatch: {url}')
            require(len(page.bodies) == 1 and ''.join(page.bodies[0]) == content,
                    f'detail body differs from public source: {url}')
            allowed_tags = {'h2', 'h3', 'span'} if url.startswith(BASE + 'regulations/') else {'h2', 'h3'}
            require(set(page.body_tags) <= allowed_tags, f'unexpected markup in statutory text: {url}')
            require(all(h and h.startswith('law-') for h in page.headings), f'missing law anchor ID: {url}')
            anchor_links = [h[1:] for h in page.links if h.startswith('#law-')]
            require(anchor_links == page.headings, f'law TOC mismatch: {url}')
            anchors += len(page.headings)

            if url.startswith(BASE + 'regulations/'):
                short = '中教大學生會' + title[len(SCHOOL_ASSOC):] if title.startswith(SCHOOL_ASSOC) else title
                require(page.descriptions[0].startswith(short + '，由中教大選委會公開。'),
                        f'law description identity mismatch: {url}')
                schemas = [json.loads(block) for block in page.ld]
                require(len(schemas) == 1, f'expected one law schema: {url}')
                schema = schemas[0]
                require(schema.get('@context') == 'https://schema.org'
                        and schema.get('@type') == 'WebPage'
                        and schema.get('@id') == url and schema.get('url') == url
                        and schema.get('name') == title and schema.get('description') == page.descriptions[0]
                        and schema.get('inLanguage') == 'zh-Hant', f'law page JSON-LD mismatch: {url}')
                publisher = schema.get('publisher', {})
                require(publisher == {'@type':'Organization','@id':ORG_ID,'name':ORG,'url':BASE},
                        f'law webpage publisher mismatch: {url}')
                entity = schema.get('mainEntity', {})
                require(entity.get('@type') == 'CreativeWork'
                        and entity.get('@id') == url + '#document' and entity.get('name') == title
                        and entity.get('url') == url and entity.get('mainEntityOfPage') == url
                        and entity.get('inLanguage') == 'zh-Hant', f'law document JSON-LD mismatch: {url}')
                require(entity.get('alternateName') == (short if short != title else None),
                        f'law document alias mismatch: {url}')
                for field, key in (('genre','category'),('version','version')):
                    require(entity.get(field) == (str(row[key]) if row.get(key) else None),
                            f'law document {field} mismatch: {url}')
                require(not any(k in entity for k in ('author','publisher','datePublished','dateModified','legislationDate')),
                        f'unverified law author/publisher/date: {url}')

    home_schema = [json.loads(block) for block in pages[BASE].ld]
    identity = [obj for obj in home_schema if obj.get('@type') == 'Organization' and obj.get('name') == ORG]
    require(len(identity) == 1 and identity[0].get('url') == BASE and identity[0].get('@id') == ORG_ID,
            'homepage identity JSON-LD missing or inconsistent')
    aliases = identity[0].get('alternateName', [])
    require(isinstance(aliases,list) and ALIASES <= set(aliases) and '中教大學生會' not in aliases,
            'homepage organization alias missing or misleading')
    require(pages[BASE].titles == ['中教大學生會選委會｜選舉公告與自治法規'], 'homepage search title mismatch')
    law_index = pages[BASE + 'regulations.html']
    require(law_index.titles == ['中教大學生會自治法規｜中教大選委會'], 'law index search title mismatch')
    has_charter = any(r.get('title') == CHARTER for r in d['regulations'])
    for page in (pages[BASE],law_index):
        description = page.descriptions[0]
        require('中教大學生會' in description and '中教大選委會' in description,
                'main search description missing organization cues')
        require(('中教大學生會組織章程' in description) == has_charter,
                'charter availability mismatch in search description')

    def linked(page_url):
        return {urljoin(page_url, h).replace(BASE + 'index.html', BASE)
                for h in pages[page_url].links}
    require(expected <= linked(BASE + 'sitemap.html'), 'HTML sitemap missing manifest links')
    require(BASE + 'sitemap.html' in linked(BASE), 'homepage missing HTML sitemap link')
    for kind in ('announcements', 'regulations'):
        relevant = {u for u in detail if u.startswith(BASE + kind + '/')}
        require(relevant <= linked(BASE + kind + '.html'), f'{kind} static index missing detail links')
        require(relevant == {u for u in linked(BASE + kind + '.html') if u.startswith(BASE + kind + '/')},
                f'{kind} static index has stale detail links')
    mapping_src = read(site / 'assets/seo-links.js')
    m = re.fullmatch(r'window\.NTCU_SEO_LINKS = Object\.freeze\((.*)\);\s*', mapping_src, re.S)
    require(m, 'invalid legacy URL mapping script')
    mapping = json.loads(m.group(1))
    expected_mapping = {}
    for url,row in detail.items():
        path = local_path(url)
        kind = 'regulation' if path.startswith('regulations/') else 'announcement'
        expected_mapping[kind + ':' + row['id']] = path
    require(mapping == expected_mapping, 'legacy URL mapping differs from public manifest')
    for kind in ('regulation','announcement'):
        legacy = Page(read(site / (kind + '.html')))
        require('assets/seo-links.js' in legacy.refs and 'assets/app.js' in legacy.refs,
                f'legacy page compatibility script missing: {kind}')
    require(not (site / 'tools').exists() and not (site / '.github').exists(), 'build tools published')
    print(f'SEO validation passed: {len(urls)} URLs, {len(detail)} detail pages, {anchors} anchors; source text and canonical verified.')
    return dict(urls=len(urls), detail_pages=len(detail), anchors=anchors)


if __name__ == '__main__':
    try:
        validate()
    except (ValueError, OSError, TypeError, KeyError, ET.ParseError) as exc:
        print(f'SEO validation failed: {exc}', file=sys.stderr)
        sys.exit(1)
