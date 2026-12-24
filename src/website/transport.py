"""Explicit, bounded reads of public static HTTPS documentation. No sessions or JS."""
import http.client
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from result import SkillError

UA = "SourceLoreBot"
MAX_PAGES, MAX_BYTES, TOTAL_BYTES, MAX_REQUESTS = 12, 2*1024**2, 8*1024**2, 24
DENIED = {"noarchive", "noindex", "nosnippet", "none", "noai"}
def fail(code, detail=""):
    raise SkillError(str(code if isinstance(detail,dict) else detail or code), code=code, detail=detail if isinstance(detail,dict) else None, exit_code=3)
def canonical(url):
    if not isinstance(url,str) or len(url)>2048 or any(ord(c)<32 for c in url) or "\\" in url: fail("INVALID_PUBLIC_URL")
    try: p=urlsplit(url)
    except ValueError:fail("INVALID_PUBLIC_URL")
    try: host=(p.hostname or "").encode("idna").decode().lower(); port=p.port
    except (ValueError,UnicodeError): fail("INVALID_PUBLIC_URL")
    if (p.scheme!="https" or port not in (None,443) or p.username is not None or p.password is not None or p.query
            or "." not in host or not re.fullmatch(r"[a-z0-9.-]+",host) or host.endswith((".local",".localhost",".internal","."))):
        fail("INVALID_PUBLIC_URL","Only credential-free public HTTPS document URLs, without queries, are accepted.")
    try: ipaddress.ip_address(host)
    except ValueError: pass
    else: fail("INVALID_PUBLIC_URL","IP literals are not document origins.")
    path=unquote(p.path or "/")
    if any(x in {".",".."} for x in path.split("/")) or any(ord(c)<32 for c in path) or "\\" in path or "%" in path:
        fail("INVALID_PUBLIC_PATH")
    return urlunsplit(("https",host,quote(path,safe="/-._~!$&'()*+,;=:@"),"",""))
def origin(url): return "https://"+urlsplit(canonical(url)).hostname
def same(base,url):
    url=canonical(urljoin(base,url))
    if origin(url)!=origin(base): fail("OUT_OF_SCOPE")
    return url
def doc_link(base,href):
    if not href or href.startswith(("#","?")): return None
    try: u=same(base,href)
    except (ValueError,SkillError): return None
    ext=urlsplit(u).path.rsplit("/",1)[-1]
    if "." in ext and not ext.lower().endswith((".html",".htm",".md",".markdown",".txt")): return None
    return u
def disallowed_header(value):
    return bool(set(re.findall(r"[a-z]+",str(value or "").lower())) & DENIED)

class PublicTLS(http.client.HTTPSConnection):
    def connect(self):
        addresses=socket.getaddrinfo(self.host,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast for a in addresses):
            fail("NON_PUBLIC_ADDRESS")
        # Use the exact checked address; authenticate the original hostname with normal TLS.
        af,st,proto,_,addr=addresses[0]
        with socket.socket(af,st,proto) as raw:
            raw.settimeout(self.timeout);raw.connect(addr)
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host)

def _rules(text):
    groups=[];agents=[];rules=[]
    for line in text.splitlines()+["User-agent: __end__"]:
        line=line.split("#",1)[0].strip()
        if ":" not in line:continue
        k,v=line.split(":",1);k=k.strip().lower();v=v.strip()
        if k=="user-agent":
            if rules: groups.append((agents,rules));agents=[];rules=[]
            agents.append(v.lower())
        elif agents: rules.append((k,v))
    chosen=[(max((len(a) if a!="*" else 0 for a in agents if a=="*" or a in UA.lower()),default=-1),rs) for agents,rs in groups]
    n=max((m for m,rs in chosen),default=-1)
    selected=[r for m,rs in chosen if m==n and n>=0 for r in rs]
    # Content Signals may appear as independent lines rather than inside a REP group.
    for ln in text.splitlines():
        ln=ln.partition("#")[0]
        if re.match(r"^\s*Content-Signals?\s*:",ln,re.I):
            directives=ln.split(":",1)[1].lower()
            if re.search(r"(?:^|[,;\s])(?:ai-input|search)\s*=\s*no\b",directives): fail("SITE_CONTENT_POLICY_DENIED")
    return selected
def allowed(path,rules):
    matches=[]
    for k,v in rules:
        if k not in {"allow","disallow"} or not v:continue
        expr="^"+".*".join(re.escape(s) for s in v.rstrip("$").split("*"))+("$" if v.endswith("$") else "")
        if re.match(expr,path) or re.match(expr,unquote(path)):
            matches.append((len(v.replace("*","").rstrip("$")), k=="allow"))
    return max(matches,default=(0,True))[1]

class Reader:
    def __init__(self, seed, *, sleep=time.sleep):
        self.seed=canonical(seed);self.origin=origin(seed);self.rules=None;self.requests=0;self.bytes=0
        self.delay=.5;self.last=0.;self.sleep=sleep;self.closed=False
    def get(self,url,cap,accept):
        if self.closed or self.requests>=MAX_REQUESTS:fail("REQUEST_BUDGET_STOP")
        u=same(self.seed,url); p=urlsplit(u); wait=self.delay-(time.monotonic()-self.last)
        if wait>0:self.sleep(wait)
        self.requests+=1
        c=PublicTLS(p.hostname,timeout=12,context=ssl.create_default_context())
        try:
            # Keep HTTP/1.1 connections reusable. Some public CDN endpoints
            # send chunked bodies and truncate the stream when the client
            # explicitly asks for `Connection: close`; http.client then raises
            # IncompleteRead even though the same public response is complete
            # with the default keep-alive behavior. The response is still
            # bounded by the existing byte budget and the socket is closed in
            # `finally` below.
            c.request("GET",p.path or "/",headers={"User-Agent":UA+"/1.0 (user-directed; no training)","Accept":accept,"Accept-Encoding":"identity"})
            r=c.getresponse();hs={k.lower():v for k,v in r.getheaders() if k.lower() in {"content-type","content-length","location","content-encoding","cache-control","x-robots-tag","etag","last-modified","retry-after","content-signal","content-signals"}}
            for k in ("x-robots-tag","cache-control","content-signal","content-signals"):
                vals=r.headers.get_all(k,[])
                if vals:hs[k]=", ".join(vals)
            if r.status in {401,403,429} or r.status>=500:
                self.closed=True;fail("SITE_HTTP_STOP",{"status":r.status,"retry_after":hs.get("retry-after")})
            if r.status!=200:return r.status,hs,b""
            ctype=hs.get("content-type","").split(";")[0].strip().lower()
            if accept=="text/html":
                if ctype!="text/html":fail("NOT_STATIC_HTML")
            elif accept=="document":
                if ctype not in {"text/html","text/plain","text/markdown"}:fail("NOT_STATIC_DOCUMENT")
            if accept in {"text/html","document"}:
                if disallowed_header(hs.get("x-robots-tag")) or re.search(r"\b(no-store|private)\b",hs.get("cache-control",""),re.I):
                    fail("PAGE_RETENTION_DENIED")
                _rules("Content-signal: "+hs.get("content-signal",hs.get("content-signals","")))
            if hs.get("content-encoding","identity").lower() not in {"","identity"}:fail("UNSUPPORTED_ENCODING")
            if hs.get("content-length","").isdigit() and int(hs["content-length"])>cap:fail("PAGE_TOO_LARGE")
            limit=min(cap,TOTAL_BYTES-self.bytes)
            if limit<1:fail("BYTE_BUDGET_STOP")
            raw=r.read(limit+1);self.bytes+=len(raw)
            if len(raw)>limit:fail("PAGE_TOO_LARGE")
            return r.status,hs,raw
        except (OSError,ValueError,http.client.HTTPException) as e:
            self.closed=True;fail("PUBLIC_FETCH_FAILED",type(e).__name__)
        finally:
            self.last=time.monotonic();c.close()
    def robots(self):
        if self.rules is not None:return
        if self.closed:fail("REQUEST_BUDGET_STOP")
        status,h,raw=self.get(self.origin+"/robots.txt",256*1024,"text/plain")
        if status in {404,410}:self.rules=[];return
        if status!=200 or h.get("content-type","").split(";")[0].strip()!="text/plain":
            self.closed=True;fail("ROBOTS_UNVERIFIED")
        # Do not cache partially validated policy when one page in a batch fails.
        try: rules=_rules(raw.decode("utf-8-sig",errors="strict"))
        except (UnicodeError,SkillError):
            self.closed=True;fail("ROBOTS_POLICY_NOT_ACCEPTABLE")
        for k,v in rules:
            if k=="request-rate":
                m=re.fullmatch(r"([1-9][0-9]{0,6})/([1-9][0-9]{0,6})",v)
                if not m or int(m[2])/int(m[1])>10:
                    self.closed=True;fail("REQUEST_RATE_REQUIRES_SCHEDULING")
                self.delay=max(self.delay,int(m[2])/int(m[1]))
            if k=="crawl-delay":
                try: d=float(v)
                except ValueError: d=-1
                if not 0<=d<=10:
                    self.closed=True;fail("CRAWL_DELAY_REQUIRES_SCHEDULING")
                self.delay=max(self.delay,d)
        self.rules=rules
    def document(self,url):
        """Fetch an explicitly public HTML/Markdown/plain-text document.

        Text endpoints are accepted only when their response still permits
        retention: no-store/private/noindex and explicit AI-input denials remain
        hard stops. This never turns a denied HTML/Markdown page into a saved
        body; it only supports public text indexes such as llms.txt.
        """
        self.robots();u=same(self.seed,url)
        for i in range(3):
            if not allowed(urlsplit(u).path,self.rules):fail("ROBOTS_PATH_DENIED")
            st,h,raw=self.get(u,MAX_BYTES,"document")
            if st in {301,302,303,307,308} and h.get("location"):
                u=same(u,h["location"]);continue
            if st!=200:fail("HTTP_NOT_OK",str(st))
            if h.get("content-type","").split(";")[0].strip().lower() not in {"text/html","text/plain","text/markdown"}:fail("NOT_STATIC_DOCUMENT")
            return u,h,raw
        fail("REDIRECT_LIMIT")
    def page(self,url):
        self.robots();u=same(self.seed,url)
        for i in range(3):
            if not allowed(urlsplit(u).path,self.rules):fail("ROBOTS_PATH_DENIED")
            st,h,raw=self.get(u,MAX_BYTES,"text/html")
            if st in {301,302,303,307,308} and h.get("location"):
                u=same(u,h["location"]);continue
            if st!=200:fail("HTTP_NOT_OK",str(st))
            if h.get("content-type","").split(";")[0].strip().lower()!="text/html":fail("NOT_STATIC_HTML")
            if disallowed_header(h.get("x-robots-tag")) or re.search(r"\b(no-store|private)\b",h.get("cache-control",""),re.I):
                fail("PAGE_RETENTION_DENIED")
            _rules("Content-signal: "+h.get("content-signal",h.get("content-signals","")))
            return u,h,raw
        fail("REDIRECT_LIMIT")
