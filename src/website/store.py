"""Website-native assets in the authority's kb.db; never invent repository IDs or Git OIDs."""
import contextlib
import datetime
import json
from pathlib import Path
import sqlite3
from paths import DEFAULT_DATA_ROOT, db_path, guard_inside_project_db
import blob_content_store as CAS
from .extract import digest, extract, extract_text, object_hash, PARSER_VERSION
from .transport import Reader, MAX_PAGES, canonical, same, origin, doc_link, fail
from result import SkillError

SCHEMA="""
CREATE TABLE IF NOT EXISTS web_site(site_id TEXT PRIMARY KEY,seed TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS web_snapshot(site_id TEXT NOT NULL,version TEXT NOT NULL,manifest TEXT NOT NULL,first_seen TEXT NOT NULL,PRIMARY KEY(site_id,version));
CREATE TABLE IF NOT EXISTS web_observation(id INTEGER PRIMARY KEY,site_id TEXT NOT NULL,version TEXT NOT NULL,at TEXT NOT NULL,requests INTEGER NOT NULL,wire_body_bytes INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS web_derivation(site_id TEXT NOT NULL,version TEXT NOT NULL,extractor TEXT NOT NULL,counts TEXT NOT NULL,PRIMARY KEY(site_id,version));
CREATE VIRTUAL TABLE IF NOT EXISTS web_section_fts USING fts5(site_id UNINDEXED,version UNINDEXED,section_id UNINDEXED,url UNINDEXED,ref UNINDEXED,heading,body,tokenize='unicode61');
CREATE TABLE IF NOT EXISTS web_claim(site_id TEXT NOT NULL,version TEXT NOT NULL,claim_id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(site_id,version,claim_id));
"""
def dumps(a):return json.dumps(a,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")
def sid(seed):return "web-"+digest(canonical(seed).encode())[:32]
def version(site,manifest):return "ws-"+object_hash([site,manifest])
def data(root):return Path(root or DEFAULT_DATA_ROOT).expanduser()
def bodies(root):return data(root)/"website_sources" # separate GC ownership; same SourceLore CAS code
@contextlib.contextmanager
def connect(root,write=False,initialize=False):
    file=db_path(data(root)).absolute();guard_inside_project_db(file)
    if initialize and not file.exists():
        from knowledge_store import KnowledgeStore
        file.parent.mkdir(parents=True,exist_ok=True);KnowledgeStore(file).close()
    if not file.is_file():fail("WEB_DATABASE_NOT_FOUND")
    c=sqlite3.connect(file.as_uri()+("?mode=rw" if write else "?mode=ro"),uri=True,timeout=12);c.row_factory=sqlite3.Row
    try:
        if initialize:c.executescript(SCHEMA)
        if not write:c.execute("PRAGMA query_only=ON")
        if not initialize:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='web_snapshot'").fetchone():fail("WEB_SOURCE_NOT_FOUND")
        c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield c
        if write:c.commit()
    finally:c.close()
def get_manifest(c,site,ver):
    r=c.execute("SELECT manifest FROM web_snapshot WHERE site_id=? AND version=?",(site,ver)).fetchone()
    if not r:fail("WEB_SNAPSHOT_NOT_FOUND")
    m=json.loads(r[0])
    if version(site,m)!=ver:fail("MANIFEST_INTEGRITY_FAILED")
    return m
def read_raw(root,pg):
    v=CAS.get_bytes(data_root=bodies(root),content_sha256="sha256:"+pg["sha256"],verify=True)
    if not v.get("ok") or len(v["raw"])!=pg["bytes"]:fail("WEB_CAS_INTEGRITY_FAILED")
    return v["raw"]
def plan(seed,pages,follow):
    seed=canonical(seed)
    if not 0<=follow<=MAX_PAGES:fail("OUT_OF_RANGE")
    urls=list(dict.fromkeys([seed]+[same(seed,p) for p in pages]))
    if len(urls)>MAX_PAGES or (follow and follow<len(urls)):fail("PAGE_BUDGET_STOP")
    return {"source_type":"website","site_id":sid(seed),"seed":seed,"explicit_pages":urls,
            "page_limit":follow or len(urls),"scope":origin(seed),"network_requests":0,"wrote_assets":0,
            "discovery":bool(follow),"representation":"public_static_documents","copy_permitted":False,"distribution_allowed":False}
def capture(root,seed,pages,follow,authorized,reader_factory=Reader):
    if not authorized:fail("INTERNAL_CAPTURE_AUTHORIZATION_REQUIRED")
    p=plan(seed,pages,follow);site=p["site_id"];seed=p["seed"];queue=list(p["explicit_pages"]);reader=reader_factory(seed)
    records=[];resolved={};art={};failed=[];seen=set();seen_final=set();at=now()
    while queue and len(seen)<p["page_limit"]:
        u=queue.pop(0)
        if u in seen:continue
        seen.add(u)
        try:
            fetch=getattr(reader,"document",None) or reader.page
            final,h,raw=fetch(u);ctype=h.get("content-type","text/html").split(";",1)[0].strip().lower()
            parsed=extract(final,raw,h.get("content-type","text/html")) if ctype=="text/html" else extract_text(final,raw,h.get("content-type","text/plain"))
            resolved[u]=final
            if final not in seen_final:
                pg={"url":final,"sha256":digest(raw),"bytes":len(raw),"content_type":h.get("content-type","text/html"),"title":parsed["title"]}
                records.append(pg);art[final]=raw;seen_final.add(final)
            if follow:
                for x in parsed["links"]:
                    if x not in seen and x not in queue:queue.append(x)
        except SkillError as e:
            failed.append({"url":u,"reason":e.code,**({"detail":e.detail} if e.detail else {})})
            if reader.closed:break
    # Every explicit input must be accounted for when a site or budget stop interrupts.
    for u in p["explicit_pages"]:
        if u not in seen:failed.append({"url":u,"reason":"NOT_ATTEMPTED_AFTER_STOP"})
    if not records:fail("WEB_CAPTURE_EMPTY",{"failures":failed,"network_requests":reader.requests})
    m={"schema":"website-snapshot/1","seed":seed,"selected":p["explicit_pages"],"page_limit":p["page_limit"],
       "discovery":bool(follow),"resolved_urls":resolved,"pages":sorted(records,key=lambda x:x["url"]),"failures":failed,
       "representation":"public_static_documents","policy":"internal-evidence-only/1","copy_permitted":False,"distribution_allowed":False}
    ver=version(site,m)
    with connect(root,write=True,initialize=True) as c:
        for pg in records:
            put=CAS.put_bytes(data_root=bodies(root),raw=art[pg["url"]],expected_sha256=pg["sha256"])
            if not put.get("ok"):fail("WEB_CAS_INTEGRITY_FAILED")
        c.execute("INSERT OR IGNORE INTO web_site VALUES(?,?)",(site,seed))
        new=c.execute("INSERT OR IGNORE INTO web_snapshot VALUES(?,?,?,?)",(site,ver,dumps(m),at)).rowcount
        c.execute("INSERT INTO web_observation(site_id,version,at,requests,wire_body_bytes) VALUES(?,?,?,?,?)",(site,ver,at,reader.requests,reader.bytes))
    return {"ok":not failed,"site_id":site,"snapshot_id":ver,"new_snapshot":bool(new),"captured_at":at,"pages":len(records),
            "bytes":sum(p["bytes"] for p in records),"network_requests":reader.requests,"http_payload_bytes":reader.bytes,
            "failures":failed,"queued_not_selected":len(queue),"coverage":"selected_pages_only","complete_selected":not failed}
def expected(root,site,ver,m):
    out=[]
    for pg in m["pages"]:
        ctype=pg["content_type"].split(";",1)[0].strip().lower()
        ex=extract(pg["url"],read_raw(root,pg),pg["content_type"]) if ctype=="text/html" else extract_text(pg["url"],read_raw(root,pg),pg["content_type"])
        for sec in ex["sections"]:
            ref={k:v for k,v in sec.items() if k!="body"}
            ref.update(site_id=site,snapshot_id=ver,url=pg["url"],title=pg["title"],page_sha256=pg["sha256"],
                       parser=PARSER_VERSION,source_category="website_self_report",copy_permitted=False,distribution_allowed=False)
            ident="wsec-"+object_hash(ref);out.append((site,ver,ident,pg["url"],dumps(ref),sec["heading"],sec["body"]))
    return out
def derive(root,site,ver):
    with connect(root,write=True) as c:
        m=get_manifest(c,site,ver); rows=expected(root,site,ver,m);counts={"pages":len(m["pages"]),"sections":len(rows)}
        old=c.execute("SELECT extractor FROM web_derivation WHERE site_id=? AND version=?",(site,ver)).fetchone()
        if old and old[0]!=PARSER_VERSION:fail("VERSIONED_REDERIVATION_REQUIRED")
        c.execute("DELETE FROM web_section_fts WHERE site_id=? AND version=?",(site,ver))
        c.executemany("INSERT INTO web_section_fts VALUES(?,?,?,?,?,?,?)",rows)
        c.execute("INSERT OR REPLACE INTO web_derivation VALUES(?,?,?,?)",(site,ver,PARSER_VERSION,dumps(counts)))
    return {**counts,"site_id":site,"snapshot_id":ver,"extractor":PARSER_VERSION,"network_requests":0}
def inspect(c,site,ver):
    m=get_manifest(c,site,ver)
    row=c.execute("SELECT min(at),max(at),count(*) FROM web_observation WHERE site_id=? AND version=?",(site,ver)).fetchone()
    stages={table:c.execute("SELECT count(*) FROM "+table+" WHERE site_id=? AND version=?",(site,ver)).fetchone()[0] for table in ("web_section_fts","web_claim")}
    return {"manifest":m,"site_id":site,"snapshot_id":ver,"first_seen":row[0],"last_seen":row[1],"observations":row[2],
            "section_count":stages["web_section_fts"],"claim_count":stages["web_claim"],"network_requests":0,"wrote_assets":0}
def audit(root,site,ver):
    with connect(root) as c:
        m=get_manifest(c,site,ver); target=expected(root,site,ver,m); actual=list(map(tuple,c.execute("SELECT * FROM web_section_fts WHERE site_id=? AND version=?",(site,ver))))
        if not target or sorted(actual)!=sorted(target):fail("WEB_DERIVATION_INCOMPLETE")
        claims=list(c.execute("SELECT claim_id,payload FROM web_claim WHERE site_id=? AND version=?",(site,ver)))
        look={i:(json.loads(ref),body) for _,_,i,_,ref,_,body in target}
        from .knowledge import validate_claim
        from .knowledge import evidence
        for ident,payload in claims:
            claim=json.loads(payload);validate_claim(ident,claim,site,ver,look)
            packet=evidence(c,site,ver,claim["query"],claim["limit"])
            if packet["packet_id"]!=claim["packet_id"] or claim["section_id"] not in {e["section_id"] for e in packet["evidence"]}:fail("WEB_PACKET_MISMATCH")
        return {**inspect(c,site,ver),"verified_pages":len(m["pages"]),"verified_sections":len(actual),"verified_claims":len(claims),"byte_and_reference_errors":0}
