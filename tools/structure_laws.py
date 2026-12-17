#!/usr/bin/env python3
"""Independent postprocessor for ECS public law HTML; no source text edits."""
import json, re, html, hashlib
from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
NUM=r'[一二三四五六七八九十百千零〇兩0-9０-９]+'
ARTICLE=re.compile(rf'^\s*第{NUM}[條点點](?:之{NUM})?(?:\s*[【（(][^\n]*[】）)])?\s*$')
CHAPTER=re.compile(rf'^\s*第{NUM}[編章節款](?:\s+.*)?\s*$')
DECISION=re.compile(r'^\s*(主文|理由|事實認定主文|事實認定理由)[：:]?\s*$')
class Text(HTMLParser):
 def __init__(self,s): super().__init__(); self.parts=[]; self.feed(s)
 def handle_data(self,s): self.parts.append(s)
def render(content,decision):
 parts=[]; toc=[]; count=0; seen={}; chapter=False
 for line in content.splitlines(keepends=True):
  text=line.rstrip('\r\n'); ending=line[len(text):]; level=0
  if decision and DECISION.fullmatch(text): level=2
  elif not decision and CHAPTER.fullmatch(text): level=2; chapter=True
  elif not decision and ARTICLE.fullmatch(text): level=3 if chapter else 2
  if level:
   count+=1; key=re.sub(r'\s+','',text); base='law-'+hashlib.sha256(key.encode()).hexdigest()[:16]; seen[base]=seen.get(base,0)+1; anchor=base if seen[base]==1 else f'{base}-{seen[base]}'; toc.append((anchor,text.strip())); parts.append(f'<h{level} id="{anchor}" style="font-size:1.1em;margin:0">{html.escape(text)}</h{level}>'+ending)
  else: parts.append(html.escape(line))
 body=''.join(parts)
 assert ''.join(Text(body).parts)==content, 'text mismatch'
 nav='<nav aria-label="文件段落導覽"><details><summary>文件段落導覽</summary><ul>'+''.join(f'<li><a href="#{a}">{html.escape(t)}</a></li>' for a,t in toc)+'</ul></details></nav>' if toc else ''
 return nav,body,count

def main():
 d=json.loads((ROOT/'data/public.json').read_text()); assert d['ok'] is True
 for r in d['regulations']:
  assert re.fullmatch(r'[A-Za-z0-9_-]+',r['id']); p=ROOT/'regulations'/f"{r['id']}.html"; s=p.read_text(); content=r.get('content')
  if not content: continue
  nav,body,n=render(content,'事實認定書' in r['title']); pattern=r'<div class="article-body">(.*?)</div>'
  m=re.search(pattern,s,re.S); assert m and html.unescape(m.group(1))==content, p
  s=s[:m.start()]+nav+'<div class="article-body">'+body+'</div>'+s[m.end():]; p.write_text(s,encoding='utf-8'); print(r['title'],n)
if __name__=='__main__': main()
