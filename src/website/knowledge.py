"""Offline search and bounded extractive propositions linked to immutable website snapshots."""
import json
import re
from .store import connect, dumps, get_manifest
from .extract import object_hash
from .transport import fail

KINDS={"capability","format_support","installation","architecture","usage","configuration","limitation","policy","release","other"}
# Offline, deterministic Chinese->English query-concept expansion. It only
# broadens *retrieval* for Chinese questions against English-language pages;
# returned evidence is always verbatim snapshot text, never a translation or
# an inferred proposition.
QUERY_CONCEPTS={
    "项目":("project","app","application","overview"),
    "介绍":("overview","introduction","about","what is"),
    "定位":("what is","aggregator","overview"),
    "核心":("core","key","main"),
    "功能":("feature","features","capability","capabilities"),
    "特性":("feature","features"),
    "源码":("source code","gitlab","github","repository"),
    "代码":("source code","code","repository"),
    "位置":("repository","where","link","url"),
    "已知":("known","limitation","limitations","not available","does not"),
    "限制":("limitation","limitations","not available","does not","not in the near future"),
    "许可":("license","licenses","licensing"),
    "安装":("install","installation","download"),
    "下载":("download","downloads"),
    "平台":("platform","platforms","android","desktop","windows","macos","linux"),
    "插件":("plugin","plugins","source","sources"),
    "订阅":("subscription","subscriptions"),
    "隐私":("privacy","offline","tracking"),
    "文档":("documentation","docs","guide"),
    "同步":("sync","harbor","polycentric"),
    "投屏":("cast","casting","fcast","chromecast","airplay"),
}
def tokens(q):
    if not isinstance(q,str) or not 1<=len(q.strip())<=300:fail("INVALID_QUESTION")
    q=q.strip().lower();out=[]
    for w in re.findall(r"[a-z0-9][a-z0-9._+-]*|[\u3400-\u9fff]+",q):
        out.append(w)
        if len(w)>2 and ord(w[0])>=0x3400:
            grams=[w[i:i+2] for i in range(len(w)-1)]
            out.extend(grams)
            for g in grams:
                for key,expanded in QUERY_CONCEPTS.items():
                    if key in g:out.extend(expanded)
    stop={"什么","哪些","怎样","如何","是否","介绍","这个","一下","的","the","what","how","and","with","are"}
    return list(dict.fromkeys(t for t in out if t not in stop))[:32]
def score(terms,head,text,phrase=""):
    h=head.lower();b=text.lower()
    return (40 if phrase and phrase in h else 0)+sum((8 if t in h else 0)+(min(3,b.count(t)) if t in b else 0)+(len(t)//3 if t in b else 0) for t in terms)
def evidence(c,site,ver,q,limit):
    get_manifest(c,site,ver)
    if type(limit) is not int or not 1<=limit<=12:fail("RESULT_LIMIT")
    if not c.execute("SELECT 1 FROM web_derivation WHERE site_id=? AND version=?",(site,ver)).fetchone():fail("WEB_DERIVATION_REQUIRED")
    ts=tokens(q);res=[]
    if ts:
        # unicode61 handles Latin word matches; scoped literals also handle unsegmented CJK.
        clause=" OR ".join(["instr(lower(heading),?)>0 OR instr(lower(body),?)>0"]*len(ts))
        params=[item for t in ts for item in (t,t)]
        fts_expr=" OR ".join('"'+t.replace('"','""')+'"' for t in ts)
        primary=c.execute("SELECT * FROM web_section_fts WHERE web_section_fts MATCH ? AND site_id=? AND version=?",(fts_expr,site,ver))
        fallback=c.execute("SELECT * FROM web_section_fts WHERE site_id=? AND version=? AND ("+clause+")",(site,ver,*params))
        rs={r["section_id"]:r for group in (primary,fallback) for r in group}.values()
        phrase=q.strip().lower().rstrip("?？.。!！")
        for r in rs:
            s=score(ts,r["heading"],r["body"],phrase);ref=json.loads(r["ref"])
            matches=[r["body"].lower().find(t) for t in ts if t in r["body"].lower()]
            start=max(0,min(matches,default=0)-60); excerpt=r["body"][start:start+360]
            res.append((s,r["section_id"],{**ref,"section_id":r["section_id"],"excerpt":excerpt,"excerpt_start":start}))
    items=[v for _,_,v in sorted(res,key=lambda x:(-x[0],x[1]))[:limit]]
    packet="wp-"+object_hash([site,ver,q,limit,[(e["section_id"],e["text_sha256"]) for e in items]])
    return {"site_id":site,"snapshot_id":ver,"query":q,"limit":limit,"packet_id":packet,"evidence":items,
            "state":"TEXT_EVIDENCE" if items else "NO_EVIDENCE","network_requests":0,"wrote_assets":0}
def lookup_section(c,site,ver,ident):
    x=c.execute("SELECT ref,body FROM web_section_fts WHERE site_id=? AND version=? AND section_id=?",(site,ver,ident)).fetchall()
    if len(x)!=1:fail("WEB_SECTION_NOT_FOUND")
    return json.loads(x[0][0]),x[0][1]
def validate_claim(ident,p,site,ver,look):
    if not isinstance(p,dict) or not {"site_id","snapshot_id","kind","source_category","support","verification","copy_permitted","distribution_allowed","section_id","ref","quote","quote_start","quote_end","query","packet_id","limit"}.issubset(p):
        fail("WEB_CLAIM_INTEGRITY_FAILED")
    if type(p["quote_start"]) is not int or type(p["quote_end"]) is not int or not isinstance(p["quote"],str):fail("WEB_CLAIM_INTEGRITY_FAILED")
    if p["site_id"]!=site or p["snapshot_id"]!=ver or ident!="wc-"+object_hash(p):fail("WEB_CLAIM_INTEGRITY_FAILED")
    if p["kind"] not in KINDS or p["source_category"]!="website_self_report" or p["support"]!="direct_text_only" or p["verification"]!="not_runtime_tested" or p["copy_permitted"] is not False or p["distribution_allowed"] is not False:fail("WEB_CLAIM_POLICY_MISMATCH")
    ref,body=look.get(p["section_id"],(None,None))
    if ref!=p["ref"] or body is None or not p["quote"] or body[p["quote_start"]:p["quote_end"]]!=p["quote"] or p["quote_start"]<0 or p["quote_end"]>len(body):fail("WEB_CLAIM_EVIDENCE_MISMATCH")
def produce(root,site,ver,tasks,dry_run,expected_batch=None):
    if not isinstance(tasks,list) or not 1<=len(tasks)<=40:fail("INVALID_WEB_TASKS")
    proposed=[]
    with connect(root,write=not dry_run) as c:
        for t in tasks:
            if not isinstance(t,dict) or set(t)!={"query","limit","packet_id","section_id","quote","kind"} or t["kind"] not in KINDS:fail("INVALID_WEB_TASK")
            pk=evidence(c,site,ver,t["query"],t["limit"])
            if pk["packet_id"]!=t["packet_id"]:fail("WEB_PACKET_MISMATCH")
            selected=next((e for e in pk["evidence"] if e["section_id"]==t["section_id"]),None)
            if not selected:fail("OUTSIDE_WEB_PACKET")
            quote=t["quote"]
            if not isinstance(quote,str) or not 2<=len(quote)<=260 or quote not in selected["excerpt"]:fail("QUOTE_NOT_IN_BOUND_EVIDENCE")
            ref,body=lookup_section(c,site,ver,t["section_id"])
            start=selected["excerpt_start"]+selected["excerpt"].index(quote)
            payload={"site_id":site,"snapshot_id":ver,"kind":t["kind"],"subject":ref["heading"] or ref["title"],"predicate":"documentation_states","section_id":t["section_id"],"ref":ref,
                     "quote":quote,"quote_start":start,"quote_end":start+len(quote),"query":t["query"],"packet_id":pk["packet_id"],
                     "limit":t["limit"],"source_category":"website_self_report","support":"direct_text_only","verification":"not_runtime_tested",
                     "copy_permitted":False,"distribution_allowed":False}
            ident="wc-"+object_hash(payload);validate_claim(ident,payload,site,ver,{t["section_id"]:(ref,body)})
            proposed.append((ident,payload))
        batch="wb-"+object_hash([site,ver,[i for i,_ in proposed]])
        if not dry_run and expected_batch!=batch:fail("WEB_DRY_RUN_DIGEST_REQUIRED")
        written=0
        if not dry_run:
            for ident,p in proposed:
                written+=c.execute("INSERT OR IGNORE INTO web_claim VALUES(?,?,?,?)",(site,ver,ident,dumps(p))).rowcount
    return {"site_id":site,"snapshot_id":ver,"dry_run":dry_run,"batch_id":batch,"network_requests":0,"wrote_assets":written,"claim_ids":[i for i,_ in proposed],
            "source_category":"website_self_report","runtime_verified":False}
def claims(c,site,ver,ident=None):
    get_manifest(c,site,ver);rows=c.execute("SELECT claim_id,payload FROM web_claim WHERE site_id=? AND version=?"+(" AND claim_id=?" if ident else "")+" ORDER BY claim_id",(site,ver,ident) if ident else (site,ver))
    out=[{"claim_id":k,**json.loads(payload)} for k,payload in rows]
    if ident and not out:fail("WEB_CLAIM_NOT_FOUND")
    return {"site_id":site,"snapshot_id":ver,"claims":out,"network_requests":0,"wrote_assets":0}
def answer(c,site,ver,q,limit):
    pk=evidence(c,site,ver,q,limit);ts=tokens(q)
    results=[]
    for p in claims(c,site,ver)["claims"]:
        s=score(ts,p["ref"]["heading"],p["quote"]+" "+p["query"],q.strip().lower().rstrip("?？.。!！"))
        if s:results.append((s,p["claim_id"],p))
    hits=[p for _,_,p in sorted(results,key=lambda x:(-x[0],x[1]))[:limit]]
    return {"site_id":site,"snapshot_id":ver,"query":q,"state":"DOCUMENTED_ONLY" if hits else ("EVIDENCE_ONLY" if pk["evidence"] else "NO_EVIDENCE"),
            "answers":[{"claim_id":p["claim_id"],"quote":p["quote"],"ref":p["ref"],"source_category":p["source_category"],"support":p["support"]} for p in hits],
            "evidence":pk["evidence"],"runtime_verified":False,"network_requests":0,"wrote_assets":0}
