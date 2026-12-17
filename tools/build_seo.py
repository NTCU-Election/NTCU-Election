#!/usr/bin/env python3
"""Rebuild public HTML and sitemaps from the existing public export. Python 3, stdlib only."""
import json, re, html, pathlib, urllib.parse, xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE='https://ntcu-election.github.io/NTCU-Election/'
ORG='國立臺中教育大學學生會選舉委員會'
E=lambda x:html.escape(str(x or ''),quote=True)
def read(p): return (ROOT/p).read_text(encoding='utf-8')
def write(p,s): (ROOT/p).parent.mkdir(parents=True,exist_ok=True); (ROOT/p).write_text(s,encoding='utf-8')
def a(url,label): return f'<a href="{E(url)}">{E(label)}</a>'
def external(url,label): return a(url,label) if urllib.parse.urlsplit(str(url or '')).scheme in ('http','https') else ''
def panel(title,body): return f'<section class="panel"><h2>{E(title)}</h2>{body}</section>'
def listing(rows): return '<ul class="link-list">'+''.join('<li>'+r+'</li>' for r in rows)+'</ul>' if rows else '<p>目前沒有公開資料。</p>'
def replace(s,pattern,value): return re.sub(pattern,lambda _:value,s,count=1,flags=re.S)
def inject(s,body): return replace(s,r'(<section id="app"[^>]*>).*?</section>\s*</main>', re.search(r'<section id="app"[^>]*>',s).group()+body+'</section>\n  </main>')
def meta(s,title,desc,url):
 s=replace(s,r'<title>.*?</title>',f'<title>{E(title)}</title>'); s=replace(s,r'<meta name="description"[^>]*>',f'<meta name="description" content="{E(desc)}">'); s=re.sub(r'<link rel="canonical"[^>]*>','',s); return s.replace('</head>',f'<link rel="canonical" href="{E(url)}">\n</head>')
# Metadata only: never alter legal text or the visible title.
SCHOOL_ASSOC='國立臺中教育大學學生會'
CHARTER=SCHOOL_ASSOC+'組織章程'
ORG_ID=BASE+'#organization'
def compact(value):
 return ' '.join(str(value or '').split())
def law_alias(title):
 return '中教大學生會'+title[len(SCHOOL_ASSOC):] if title.startswith(SCHOOL_ASSOC) else title
def law_description(row,title,content):
 name=law_alias(title)
 version=compact(row.get('version'))
 prefix=name+'，由中教大選委會公開。'
 if version: prefix+='版本：'+version[:60]+'。'
 chapters=[]
 for line in content.splitlines():
  m=re.fullmatch(r'\s*第[一二三四五六七八九十百千零〇兩0-9０-９]+章[ \t　]+(.+?)\s*',line)
  if m and compact(m.group(1)) not in chapters: chapters.append(compact(m.group(1)))
 excerpt='章節：'+'、'.join(chapters)+'。' if chapters else compact(content)
 remaining=max(0,155-len(prefix))
 if len(excerpt)>remaining and remaining>0: excerpt=excerpt[:max(0,remaining-1)]+'…'
 return prefix+excerpt[:remaining]
def jsonld(data):
 # Protect the HTML script boundary even if public text includes </script>.
 payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('&',r'\u0026').replace('<',r'\u003c').replace('>',r'\u003e').replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')
 return '<script type="application/ld+json">'+payload+'</script>\n'
def law_schema(row,title,desc,url):
 entity={'@type':'CreativeWork','@id':url+'#document','name':title,'url':url,
         'inLanguage':'zh-Hant','mainEntityOfPage':url}
 alias=law_alias(title)
 if alias!=title: entity['alternateName']=alias
 if row.get('category'): entity['genre']=str(row['category'])
 if row.get('version'): entity['version']=str(row['version'])
 # ECS is publisher of this public WEB PAGE, not necessarily the law-making body.
 return {'@context':'https://schema.org','@type':'WebPage','@id':url,'url':url,
         'name':title,'description':desc,'inLanguage':'zh-Hant',
         'publisher':{'@type':'Organization','@id':ORG_ID,'name':ORG,'url':BASE},
         'mainEntity':entity}
def detail_path(kind,row):
 id=str(row['id']); assert re.fullmatch(r'[A-Za-z0-9_-]+',id),id
 return f'{kind}/{id}.html'
d=json.loads(read('data/public.json')); assert d.get('ok') is True
laws=d['regulations']; anns=d['announcements']; kinds={'regulations':laws,'announcements':anns}; paths=[]; mapping={}
for kind,rows in kinds.items():
 (ROOT/kind).mkdir(parents=True,exist_ok=True)
 assert len({r['id'] for r in rows})==len(rows)
 for r in rows:
  path=detail_path(kind,r); paths.append(path); mapping[('regulation' if kind=='regulations' else 'announcement')+':'+r['id']]=path
  title=r.get('title') or '未命名文件'; content=r.get('content') or r.get('summary') or '尚無公開內文'; desc=' '.join(content.split())[:150] or title
  template=read('tools/'+('regulation' if kind=='regulations' else 'announcement')+'.html.template.tpl')
  template=re.sub(r'(href|src)="((?:assets/|[a-z]+\.html)[^" ]*)"',r'\1="../\2"',template)
  template=re.sub(r'\s*<script src="../assets/(?:config|app|seo-links)\.js" defer></script>','',template)
  template=template.replace('</head>','<script src="../assets/static-nav.js" defer></script>\n</head>')
  if kind=='regulations': desc=law_description(r,title,content)
  template=meta(template,title+'｜'+ORG,desc,BASE+path)
  if kind=='regulations': template=template.replace('</head>',jsonld(law_schema(r,title,desc,BASE+path))+'</head>')
  template=replace(template,r'<h1>.*?</h1>',f'<h1>{E(title)}</h1>'); template=replace(template,r'<div id="status".*?</div>','')
  details=' · '.join(str(r.get(k)) for k in ('category','version','date') if r.get(k))
  body=a('../'+kind+'.html','← 返回列表')+f'<article class="panel"><p class="meta">{E(details)}</p><div class="article-body">{E(content)}</div>'
  if kind=='regulations': body+='<p>'+external(r.get('url'),'檢視法規文件')+'</p>'
  else: body+=panel('公開附件',listing([external(f.get('url'),f.get('name') or '附件') for f in d['attachments'] if f.get('announcementId')==r['id']]))
  body+='</article>'; write(path,inject(template,body))
# Remove obsolete generated pages, never other files.
for kind in kinds:
 for p in (ROOT/kind).glob('*.html'):
  if str(p.relative_to(ROOT)) not in paths: p.unlink()
main=['index.html','announcements.html','elections.html','archives.html','candidates.html','results.html','regulations.html','documents.html']
labels=['首頁','公告中心','選舉專區','歷屆選舉','候選人','選舉結果','法規專區','文件下載']
nav=listing([a(p,l) for p,l in zip(main,labels)]+[a('sitemap.html','網站地圖')])
links={k:listing([a(detail_path(k,r),r.get('title')) for r in rows]) for k,rows in kinds.items()}
terms={r['id']:r.get('term','') for r in d['archives']}
archive=listing([E(r.get('term'))+' · '+E(r.get('year'))+' '+a('elections.html?term='+urllib.parse.quote(r['id'])+'&tab=results','選舉結果') for r in d['archives']])
snap={'index.html':panel(ORG,'<p>提供選舉公告、歷屆選舉、候選人、選舉結果及學生自治法規等公開資訊。</p>')+panel('最新公告',links['announcements'])+panel('快速導覽',nav),'announcements.html':panel('公開公告',links['announcements']),'regulations.html':panel('公開法規及事實認定',links['regulations']),'archives.html':panel('歷屆選舉',archive),'elections.html':panel('歷屆選舉',archive)+panel('選舉項目',listing([E(r.get('name')) for r in d['activities']])),'candidates.html':panel('候選人',listing([E(terms.get(r.get('termId')))+' · '+E(r.get('position'))+' · '+E(r.get('name')) for r in d['candidates']])),'results.html':panel('選舉結果',listing([E(terms.get(r.get('termId')))+' · '+E(r.get('position'))+' · '+E(r.get('candidateName'))+' · 當選／通過：'+E(r.get('elected')) for r in d['results']])),'documents.html':panel('公開文件',listing([external(r.get('url'),r.get('title')) for r in d['documents']]))}
for p in main:
 s=read('tools/'+p+'.template.tpl')
 # Only promise a particular charter when a matching public record exists.
 if p in ('index.html','regulations.html') and any(r.get('title')==CHARTER for r in laws):
  s=re.sub(r'(<meta name="description" content=")([^"]*)(">)',lambda m:m[1]+m[2].rstrip('。')+'，可查詢中教大學生會組織章程。'+m[3],s,count=1)
 s=inject(s,snap[p]); s=s.replace('</footer>','<div class="wrap"><a href="sitemap.html">網站地圖</a></div></footer>'); s=s.replace('<script src="assets/app.js"','<script src="assets/seo-links.js" defer></script>\n  <script src="assets/app.js"'); write(p,s)
s=read('tools/index.html.template.tpl'); s=re.sub(r'\s*<script src="assets/(?:config|app|seo-links)\.js" defer></script>','',s); s=meta(s,'網站地圖｜'+ORG,'公開公告、法規、事實認定及選舉資訊索引',BASE+'sitemap.html'); s=replace(s,r'<h1>.*?</h1>','<h1>網站地圖</h1>'); s=replace(s,r'<div id="status".*?</div>',''); s=s.replace('</head>','<script src="assets/static-nav.js" defer></script>\n</head>'); write('sitemap.html',inject(s,panel('主要頁面',nav)+panel('公告',links['announcements'])+panel('法規及事實認定',links['regulations'])))
write('assets/seo-links.js','window.NTCU_SEO_LINKS = Object.freeze('+json.dumps(mapping,ensure_ascii=False)+');\n')
urls=[BASE]+[BASE+p for p in main[1:]+['sitemap.html']+paths]; ns='http://www.sitemaps.org/schemas/sitemap/0.9'; ET.register_namespace('',ns); root=ET.Element('{'+ns+'}urlset')
for u in urls: ET.SubElement(ET.SubElement(root,'{'+ns+'}url'),'{'+ns+'}loc').text=u
ET.indent(root); write('sitemap.xml','<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(root,encoding='unicode')+'\n'); write('sitemap.txt','\n'.join(urls)+'\n'); print(f'Generated {len(paths)} detail pages and {len(urls)} sitemap URLs')
