from pathlib import Path
import json
from result import SkillError
from . import store, knowledge
from .extract import extract, extract_text
from .transport import Reader, fail

def register(sub):
    web=sub.add_parser("web",help="独立的公开静态文档网站来源；不伪造 Git Commit")
    cmds=web.add_subparsers(dest="web_action",required=True)
    for action in ("plan","discover","capture","ingest"):
        p=cmds.add_parser(action);p.add_argument("url")
        if action!="discover":
            p.add_argument("--page",action="append",default=[],help="显式同源文档 URL 或路径，可重复")
            p.add_argument("--follow",type=int,default=0,help="只跟随同源静态文档链接，限制总页数（最多12）")
        if action in ("capture","ingest"):p.add_argument("--allow-internal-capture",action="store_true",help="确认已授权仅本地保存；不开放复制或分发")
    p=cmds.add_parser("diff");p.add_argument("site");p.add_argument("--before",required=True);p.add_argument("--after",required=True)
    p=cmds.add_parser("list");p.add_argument("--site",default=None)
    for action in ("inspect","derive","evidence","query","produce","claims","answer","audit","show-section","policy-preview","sync-preview","projection-preview"):
        p=cmds.add_parser(action);p.add_argument("site");p.add_argument("--snapshot",required=True)
        if action in ("evidence","answer","query"):p.add_argument("question");p.add_argument("--limit",type=int,default=5)
        if action=="produce":p.add_argument("--tasks",required=True);p.add_argument("--dry-run",action="store_true");p.add_argument("--expect-batch",help="required for writes; pass batch_id from dry-run")
        if action=="claims":p.add_argument("--id")
        if action=="show-section":
            p.add_argument("--id",required=True);p.add_argument("--offset",type=int,default=0);p.add_argument("--chars",type=int,default=360)
def run(a,root):
    act=a.web_action
    if act=="plan":return store.plan(a.url,a.page,a.follow)
    if act=="discover":
        r=Reader(a.url);u,h,raw=r.document(a.url);ctype=h.get("content-type","text/html").split(";",1)[0].strip().lower()
        p=extract(u,raw,h.get("content-type","text/html")) if ctype=="text/html" else extract_text(u,raw,h.get("content-type","text/plain"))
        return {"url":u,"title":p["title"],"links":p["links"],"headings":list(dict.fromkeys(s["heading"] for s in p["sections"]))[:80],"network_requests":r.requests,"wrote_assets":0}
    if act in ("capture","ingest"):
        out=store.capture(root,a.url,a.page,a.follow,a.allow_internal_capture)
        if not out["ok"]:raise SkillError("Some approved pages were not captured. Successful pages remain available.",code="WEB_CAPTURE_PARTIAL",detail=out,exit_code=3)
        if act=="ingest":
            idx=store.derive(root,out["site_id"],out["snapshot_id"])
            audit=store.audit(root,out["site_id"],out["snapshot_id"])
            out.update(derived_sections=idx["sections"],verified_pages=audit["verified_pages"],verified_claims=audit["verified_claims"],
                       next_stage="REVIEW_EVIDENCE_AND_PRODUCE_CLAIMS" if not audit["verified_claims"] else "REVIEW_EXISTING_CLAIMS")
        return out
    if act=="diff":
        with store.connect(root) as c:
            a1=store.get_manifest(c,a.site,a.before);a2=store.get_manifest(c,a.site,a.after)
            m1={p["url"]:p["sha256"] for p in a1["pages"]};m2={p["url"]:p["sha256"] for p in a2["pages"]}
            return {"site_id":a.site,"before":a.before,"after":a.after,"newly_seen":sorted(m2.keys()-m1.keys()),
                    "not_seen_in_new_selection":sorted(m1.keys()-m2.keys()),"changed":[u for u in sorted(m1.keys() & m2.keys()) if m1[u]!=m2[u]],
                    "unchanged":[u for u in sorted(m1.keys() & m2.keys()) if m1[u]==m2[u]],"network_requests":0,"wrote_assets":0}
    if act=="list":
        with store.connect(root) as c:
            rows=c.execute("SELECT s.site_id,s.seed,v.version AS snapshot_id,v.first_seen FROM web_site s JOIN web_snapshot v ON s.site_id=v.site_id"+(" WHERE s.site_id=?" if a.site else "")+" ORDER BY v.first_seen",(a.site,) if a.site else ()).fetchall()
            return {"snapshots":[dict(r) for r in rows],"network_requests":0,"wrote_assets":0}
    if act=="derive":return store.derive(root,a.site,a.snapshot)
    if act=="audit":return store.audit(root,a.site,a.snapshot)
    if act=="produce":
        fp=Path(a.tasks)
        if not fp.is_file() or fp.stat().st_size>131072:fail("INVALID_WEB_TASKS_FILE")
        try: tasks=json.loads(fp.read_text(encoding="utf-8"))
        except (ValueError,OSError):fail("INVALID_WEB_TASKS_FILE")
        return knowledge.produce(root,a.site,a.snapshot,tasks,a.dry_run,a.expect_batch)
    with store.connect(root) as c:
        if act=="inspect":return store.inspect(c,a.site,a.snapshot)
        if act in ("evidence","query"):return knowledge.evidence(c,a.site,a.snapshot,a.question,a.limit)
        if act=="claims":return knowledge.claims(c,a.site,a.snapshot,a.id)
        if act=="answer":return knowledge.answer(c,a.site,a.snapshot,a.question,a.limit)
        if act=="show-section":
            store.get_manifest(c,a.site,a.snapshot)
            ref,body=knowledge.lookup_section(c,a.site,a.snapshot,a.id)
            if not 0<=a.offset<len(body) or not 1<=a.chars<=500:fail("EXCERPT_OUT_OF_RANGE")
            return {"site_id":a.site,"snapshot_id":a.snapshot,"section_id":a.id,"ref":ref,"excerpt":body[a.offset:a.offset+a.chars],
                    "offset":a.offset,"section_characters":len(body),"network_requests":0,"wrote_assets":0}
        if act in ("policy-preview","sync-preview","projection-preview"):
            j=store.inspect(c,a.site,a.snapshot)
            return {"site_id":a.site,"snapshot_id":a.snapshot,"body_allowed":0,"body_denied":j["claim_count"],"sync_performed":False,
                    "copy_permitted":False,"distribution_allowed":False,"network_requests":0,"wrote_assets":0}
    fail("UNKNOWN_WEB_COMMAND")
