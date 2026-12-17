"""Stage only public assets; verify sitemap and generated detail pages."""
import pathlib, shutil, sys, json, hashlib, re, xml.etree.ElementTree as ET
from urllib.parse import urlsplit
root = pathlib.Path(__file__).resolve().parents[1]
out = root / '_site'
if sys.argv[1:] != ['_site']:
    raise SystemExit('Usage: python tools/stage_site.py _site')
if out.exists(): shutil.rmtree(out)
out.mkdir()
for name in ('assets', 'data', 'announcements', 'regulations'):
    shutil.copytree(root / name, out / name) if name != 'data' else (out / name).mkdir()
shutil.copy2(root / 'data/public.json', out / 'data/public.json')
for name in ('index.html','announcements.html','announcement.html','elections.html','archives.html','candidates.html','results.html','regulations.html','regulation.html','documents.html','sitemap.html','sitemap.xml','sitemap.txt'):
    shutil.copy2(root / name, out / name)
for p in root.glob('google*.html'): shutil.copy2(p, out / p.name)
# Version the deployed stylesheet URL using the actual CSS bytes. Keeping the
# filename avoids 404 errors for older cached HTML after a later deployment.
css = out / 'assets/style.css'
style_version = hashlib.sha256(css.read_bytes()).hexdigest()[:16]
stylesheet = re.compile(r'(<link\b[^>]*?\bhref=")((?:\.\./)*assets/style\.css)(")', re.I)
versioned_pages = 0
for page in sorted(out.rglob('*.html')):
    original = page.read_bytes().decode('utf-8')
    updated, count = stylesheet.subn(
        lambda m: m[1] + m[2] + '?v=' + style_version + m[3], original)
    if count:
        assert count == 1, page
        page.write_bytes(updated.encode('utf-8'))
        versioned_pages += 1
assert versioned_pages == 11 + sum(len(list((out / kind).glob('*.html'))) for kind in ('announcements', 'regulations')), 'Missing stylesheet references'
print(f'Versioned stylesheet: style.css?v={style_version} ({versioned_pages} pages)')
(out / '.nojekyll').touch()
base = 'https://ntcu-election.github.io/NTCU-Election/'
urls = [e.text for e in ET.parse(out/'sitemap.xml').getroot().iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
assert urls == (out/'sitemap.txt').read_text().splitlines()
assert len(urls) == len(set(urls))
for u in urls:
    assert u.startswith(base)
    assert (out / (u[len(base):] or 'index.html')).is_file(), u
d = json.loads((out/'data/public.json').read_text())
for kind in ('announcements','regulations'):
    assert {p.stem for p in (out/kind).glob('*.html')} == {r['id'] for r in d[kind]}
print(f'Validated {len(urls)} public URLs')
