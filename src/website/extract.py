"""Read markup as inert bytes. Never execute a page or treat it as agent instructions."""
import codecs
import hashlib
import json
import re
from html.parser import HTMLParser
from .transport import doc_link, disallowed_header, fail
PARSER_VERSION="public-html-blocks/1"
def digest(raw):return hashlib.sha256(raw).hexdigest()
def object_hash(x):return digest(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
BLOCK=set("address article blockquote dd details div dl dt figcaption h1 h2 h3 h4 h5 h6 li main ol p pre section summary table tr ul".split())
H=set("h1 h2 h3 h4 h5 h6".split())
SKIP=set("aside audio button canvas footer form header iframe nav noscript script select style svg template textarea video".split())
VOID=set("area base br col embed hr img input link meta param source track wbr".split())
class Extractor(HTMLParser):
    def __init__(self,url):
        super().__init__(convert_charrefs=True);self.url=url;self.stack=[];self.cells=[];self.parts=[];self.pos=None
        self.title=[];self.links=set();self.heading="";self.anchor="";self.denied=False
    def flush(self):
        if self.parts:
            t=" ".join(" ".join(self.parts).split())
            if t:
                h=next((v for v in reversed(self.stack) if v[0] in H),None)
                if h:self.heading=t[:240];self.anchor=h[3][:200]
                self.cells.append((any(v[0]=="main" for v in self.stack),self.heading,self.anchor,*self.pos,t))
        self.parts=[];self.pos=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);pa=self.stack[-1][1] if self.stack else False
        hidden=pa or tag in SKIP or "hidden" in a or "data-nosnippet" in a or a.get("aria-hidden","")=="true" or "display:none" in (a.get("style") or "").replace(" ","").lower()
        if tag=="meta" and (a.get("name") or "").lower() in {"robots","sourcelorebot","ai"} and disallowed_header(a.get("content")):self.denied=True
        if tag=="a" and not pa and (u:=doc_link(self.url,a.get("href") or "")):self.links.add(u)
        if tag in BLOCK or tag=="br": self.flush()
        if tag not in VOID:self.stack.append((tag,hidden,self.getpos(),a.get("id") or ""))
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag in BLOCK:self.flush()
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
    def handle_data(self,s):
        if not self.stack:return
        if self.stack[-1][0]=="title": self.title.append(s)
        if self.stack[-1][1] or any(v[0]=="head" for v in self.stack) or not s.strip():return
        if self.pos is None:self.pos=self.getpos()
        self.parts.append(s)
def extract(url,raw,ctype="text/html"):
    charset=re.search(r"charset\s*=\s*[\"']?([\w.-]+)",ctype,re.I)
    if not charset:
        charset=re.search(r"<meta\b[^>]{0,300}?charset\s*=\s*[\"']?([\w.-]+)",raw[:8192].decode("ascii","ignore"),re.I)
    name=charset.group(1) if charset else "utf-8-sig"
    try:
        encoding=codecs.lookup(name).name
        if encoding not in {"utf-8","utf-8-sig","iso8859-1","cp1252","gb18030","gbk","big5","shift_jis"}:fail("UNSUPPORTED_PAGE_CHARSET")
        s=raw.decode(encoding,"strict")
    except (LookupError,UnicodeError):fail("UNSUPPORTED_PAGE_CHARSET")
    parser=Extractor(url);parser.feed(s);parser.close();parser.flush()
    if parser.denied:fail("PAGE_RETENTION_DENIED")
    cells=[c for c in parser.cells if c[0]] or parser.cells
    if not cells or sum(len(c[-1]) for c in cells)<24:fail("STATIC_TEXT_UNAVAILABLE","No usable static text. No browser or script fallback.")
    if len(cells)>6000:fail("DOCUMENT_COMPLEXITY_LIMIT")
    title=" ".join(" ".join(parser.title).split())[:240];sections=[];parts=[];last=None
    def finish():
        if not parts:return
        body="\n".join(c[-1] for c in parts)
        sections.append({"heading":parts[0][1] or title,"anchor":parts[0][2],"html_line":parts[0][3],"html_column":parts[0][4],"body":body})
        parts.clear()
    for cell in cells:
        k=(cell[1],cell[2])
        if last!=k or sum(len(x[-1])+1 for x in parts)+len(cell[-1])>2300:finish()
        if len(cell[-1])>12000:fail("DOCUMENT_BLOCK_TOO_LARGE")
        parts.append(cell);last=k
    finish()
    if len(sections)>1000:fail("DOCUMENT_COMPLEXITY_LIMIT")
    start=0
    for i,s in enumerate(sections):
        s.update(ordinal=i,normalized_start=start,normalized_end=start+len(s["body"]),text_sha256=digest(s["body"].encode()))
        start=s["normalized_end"]+1
    return {"title":title,"encoding":encoding,"sections":sections,"links":sorted(parser.links),"parser":PARSER_VERSION}
