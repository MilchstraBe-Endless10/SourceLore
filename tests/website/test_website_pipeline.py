"""Offline, original static-document fixtures; no external services or real repository data."""
import copy,hashlib,json,pathlib,sys,tempfile,unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'/'skill_interface'))
import paths
paths.ensure_import_path()
from website import knowledge,store
from website.extract import extract,extract_text
from website.transport import Reader,_rules,allowed,canonical,doc_link
from result import SkillError
HOME="https://docs.example.org/"
HTML="<html><head><title>Fixture</title></head><body><nav>ignored</nav><main><h1 id='formats'>Formats</h1><p>Fixture supports blue and green labels.</p><script>ignored-script</script><p>示例支持中文标题和内容。</p><a href='/faq'>FAQ</a></main></body></html>"
class FixtureReader:
    content=HTML
    def __init__(self,seed):self.requests=0;self.bytes=0;self.closed=False
    def page(self,url):
        self.requests+=1
        if url.endswith("missing"):raise SkillError("not found",code="HTTP_NOT_OK")
        raw=self.content.encode();self.bytes+=len(raw)
        return url,{"content-type":"text/html; charset=utf-8"},raw
class TextReader:
    content="# ComfyArt: Chinese\n\n- [快速开始](https://docs.example.org/guide.md): 安装并打开画布。\n- [MCP](https://docs.example.org/mcp.md): 让客户端查看画布。\n".encode("utf-8")
    def __init__(self,seed):self.requests=0;self.bytes=0;self.closed=False
    def document(self,url):
        self.requests+=1;self.bytes+=len(self.content)
        return url,{"content-type":"text/plain; charset=utf-8","cache-control":"public"},self.content

class Cases(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.d=pathlib.Path(self.t.name)
    def cap(self,extra=()):
        got=store.capture(self.d,HOME,extra,0,True,reader_factory=FixtureReader)
        return got["site_id"],got["snapshot_id"]
    def test_public_markdown_and_text_indexes_are_extractable(self):
        raw=b"# ComfyArt\n\n- [Chinese guide](https://docs.example.org/guide.md)\n- Public, self-hosted ComfyUI canvas.\n"
        parsed=extract_text(HOME+"llms.txt",raw,"text/plain; charset=utf-8")
        self.assertEqual(parsed["parser"],"public-document-blocks/2")
        self.assertEqual(parsed["links"],[HOME+"guide.md"])
        self.assertIn("Public, self-hosted",parsed["sections"][0]["body"])
        r=Reader(HOME,sleep=lambda _:None);r.rules=[]
        with patch.object(r,"get",return_value=(200,{"content-type":"text/plain; charset=utf-8","cache-control":"public"},raw)):
            _,h,body=r.document(HOME+"llms.txt")
        self.assertEqual(h["content-type"].split(";",1)[0],"text/plain")
        self.assertEqual(body,raw)

    def test_transport_keeps_chunked_public_documents_readable(self):
        raw=b"# Public document\n\nThis response is complete.\n"
        seen={}
        class Response:
            status=200
            headers=None
            def getheaders(self):
                return [("content-type", "text/plain; charset=utf-8"),
                        ("cache-control", "public")]
            def read(self, limit): return raw
        Response.headers=type("Headers", (), {"get_all": lambda self, key, default: []})()
        class Connection:
            def __init__(self, *args, **kwargs): pass
            def request(self, method, path, headers): seen.update(headers)
            def getresponse(self): return Response()
            def close(self): pass
        with patch("website.transport.PublicTLS", Connection):
            r=Reader(HOME, sleep=lambda _:None);r.rules=[]
            _,_,body=r.document(HOME+"llms.txt")
        self.assertEqual(body,raw)
        self.assertNotIn("Connection", seen)

    def test_static_html_not_executed_reference_position_unicode(self):
        r=extract(HOME,HTML.encode());self.assertEqual(r["links"],[HOME+"faq"]);s=r["sections"][0]
        self.assertNotIn("ignored",s["body"]);self.assertIn("中文",s["body"]);self.assertEqual(s["anchor"],"formats")
        self.assertEqual(s["html_line"],1);self.assertGreater(s["html_column"],0);self.assertEqual(s["normalized_end"],len(s["body"]))
        with self.assertRaises(SkillError):extract(HOME,b'<html><main><script>nothing visible</script></main></html>')
        with self.assertRaises(SkillError):extract(HOME,HTML.replace('<title>',"<meta name='robots' content='noarchive'><title>").encode())
    def test_plan_scope_robots_permission_and_readonly(self):
        self.assertEqual(store.plan(HOME, [], 0)["representation"], "public_static_documents")
        with self.assertRaises(SkillError):store.capture(self.d,HOME,[],0,False)
        with self.assertRaises(SkillError):store.plan(HOME,["https://other.example.org/"],0)
        self.assertIsNone(doc_link(HOME,"/samples.zip"));self.assertIsNone(doc_link(HOME,"/page?session=fixture"))
        self.assertFalse(allowed("/private/one",_rules("User-agent: *\nDisallow: /private/*")))
        self.assertTrue(allowed("/private/ok",_rules("User-agent: *\nDisallow: /private/*\nAllow: /private/ok$")))
        with self.assertRaises(SkillError):_rules("User-agent: *\nContent-Signal: search=yes, ai-input=no")
        self.assertEqual(store.plan(HOME,["/faq"],0)["network_requests"],0);self.assertFalse((self.d/"kb.db").exists())
    def test_transport_stops_and_never_retries_blocked_origin(self):
        r=Reader(HOME,sleep=lambda _:None)
        with patch.object(r,"get",return_value=(200,{"content-type":"text/plain"},b"User-agent: *\nCrawl-delay: 50")) as get:
            with self.assertRaises(SkillError):r.page(HOME)
            with self.assertRaises(SkillError):r.page(HOME+"another")
            self.assertEqual(get.call_count,1);self.assertIsNone(r.rules)
        r=Reader(HOME,sleep=lambda _:None)
        with patch.object(r,"get",side_effect=[(200,{"content-type":"text/plain"},b"User-agent: *\nDisallow: /private"),(302,{"location":"https://different.example.org/"},b"")]) as get:
            with self.assertRaises(SkillError):r.page(HOME+"private")
            self.assertEqual(get.call_count,1)
            with self.assertRaises(SkillError):r.page(HOME)
            self.assertEqual(get.call_count,2)
    def test_unknown_writes_do_not_initialize_a_database(self):
        with self.assertRaises(SkillError):store.derive(self.d,"no-site","no-snapshot")
        self.assertFalse((self.d/"kb.db").exists())
    def test_public_text_capture_derivation_and_audit(self):
        got=store.capture(self.d,"https://docs.example.org/_llms/zh.txt",[],0,True,reader_factory=TextReader)
        self.assertTrue(got["ok"]);self.assertEqual(got["pages"],1)
        idx=store.derive(self.d,got["site_id"],got["snapshot_id"]);self.assertGreater(idx["sections"],0)
        audit=store.audit(self.d,got["site_id"],got["snapshot_id"])
        self.assertEqual(audit["verified_pages"],1);self.assertEqual(audit["verified_sections"],idx["sections"])

    def test_main_is_only_a_hint_body_sections_are_kept(self):
        # Static-page builders often put only a hero inside <main> and the
        # remaining document in <body>; main-only filtering silently dropped it.
        page=("<html><head><title>Hero App</title></head><body><nav>skip-nav</nav>"
              "<main><h1>Hero App</h1><p>A video player and source aggregator.</p></main>"
              "<section><h2 id='features'>Features</h2><p>Import your subscriptions and playlists from any supported platform.</p></section>"
              "<section><h2 id='source'>Can I see the source code?</h2><p>Yes, we have a Gitlab repository here: Example Gitlab Repository.</p></section>"
              "<section><h2 id='limits'>Do you have a iOS version?</h2><p>Not in the near future, our focus right now is a first class Android application.</p></section>"
              "<footer>skip-footer</footer></body></html>")
        class SinglePageReader(FixtureReader):
            content=page
        got=store.capture(self.d,HOME,[],0,True,reader_factory=SinglePageReader)
        self.assertTrue(got["ok"]);site,ver=got["site_id"],got["snapshot_id"]
        idx=store.derive(self.d,site,ver);self.assertEqual(idx["sections"],4)
        audit=store.audit(self.d,site,ver)
        self.assertEqual(audit["byte_and_reference_errors"],0);self.assertEqual(audit["verified_sections"],4)
        with store.connect(self.d) as c:
            joined="\n".join(r[0] for r in c.execute("SELECT body FROM web_section_fts WHERE site_id=? AND version=?",(site,ver)))
        self.assertIn("Import your subscriptions",joined)
        self.assertIn("Gitlab repository",joined)
        self.assertIn("first class Android application",joined)
        self.assertNotIn("skip-nav",joined);self.assertNotIn("skip-footer",joined)

    def test_chinese_question_expands_retrieval_without_rewriting_verbatim_evidence(self):
        page=("<html><head><title>Example App</title></head><body>"
              "<section><h2>What is Example App?</h2><p>Example App is a video player and source aggregator for Android and desktop.</p></section>"
              "<section><h2>Can I see the source code?</h2><p>Yes, we have a Gitlab repository here: Example Gitlab Repository.</p></section>"
              "<section><h2>Do you have a iOS version?</h2><p>Not in the near future, our focus right now is a first class Android application.</p></section>"
              "</body></html>")
        raw=page.encode()
        class SinglePageReader(FixtureReader):
            content=page
        got=store.capture(self.d,HOME,[],0,True,reader_factory=SinglePageReader)
        site,ver=got["site_id"],got["snapshot_id"]
        store.derive(self.d,site,ver)
        quote="Yes, we have a Gitlab repository here: Example Gitlab Repository."
        with store.connect(self.d) as c:
            pk=knowledge.evidence(c,site,ver,"源码位置",5)
            self.assertEqual(pk["state"],"TEXT_EVIDENCE")
            self.assertTrue(any("Gitlab repository" in e["excerpt"] for e in pk["evidence"]))
            self.assertEqual(knowledge.evidence(c,site,ver,"量子计算",5)["state"],"NO_EVIDENCE")
            sel=next(e for e in pk["evidence"] if "Gitlab repository" in e["excerpt"])
        task=dict(query="源码位置",limit=5,packet_id=pk["packet_id"],section_id=sel["section_id"],quote=quote,kind="architecture")
        dry=knowledge.produce(self.d,site,ver,[task],True)
        wrote=knowledge.produce(self.d,site,ver,[task],False,dry["batch_id"])
        self.assertEqual(wrote["wrote_assets"],1)
        with store.connect(self.d) as c:
            cl=knowledge.claims(c,site,ver,wrote["claim_ids"][0])["claims"][0]
            ref,body=knowledge.lookup_section(c,site,ver,cl["section_id"])
            cas_sha=store.get_manifest(c,site,ver)["pages"][0]["sha256"]
        self.assertEqual(cl["quote"],quote)
        self.assertFalse(cl["copy_permitted"]);self.assertFalse(cl["distribution_allowed"])
        self.assertEqual((cl["source_category"],cl["support"],cl["verification"]),("website_self_report","direct_text_only","not_runtime_tested"))
        self.assertEqual(hashlib.sha256(raw).hexdigest(),cas_sha)
        self.assertEqual(ref["text_sha256"],hashlib.sha256(body.encode()).hexdigest())
        self.assertEqual(ref["normalized_end"]-ref["normalized_start"],len(body))
        self.assertEqual(body[cl["quote_start"]:cl["quote_end"]],quote)
        self.assertIn("Can I see the source code?",raw.decode().splitlines()[ref["html_line"]-1][ref["html_column"]:])
        audit=store.audit(self.d,site,ver)
        self.assertEqual(audit["byte_and_reference_errors"],0);self.assertEqual(audit["verified_claims"],1)

    def test_snapshot_idempotency_version_history_and_partial(self):
        site,ver=self.cap();again,v2=self.cap();self.assertEqual((site,ver),(again,v2))
        with patch.object(FixtureReader,"content",HTML.replace("blue","red")):_,v3=self.cap()
        self.assertNotEqual(ver,v3)
        with store.connect(self.d) as c:self.assertEqual(store.inspect(c,site,ver)["observations"],2)
        x=store.capture(self.d,HOME,["/missing"],0,True,reader_factory=FixtureReader);self.assertFalse(x["ok"]);self.assertEqual(x["pages"],1)
        with self.assertRaises(SkillError):store.audit(self.d,site,ver)
    def test_semantic_dry_write_read_isolation_and_corruption(self):
        site,ver=self.cap();idx=store.derive(self.d,site,ver);self.assertGreater(idx["sections"],0)
        with store.connect(self.d) as c:
            pk=knowledge.evidence(c,site,ver,"blue",5);self.assertEqual(knowledge.evidence(c,site,ver,"中文",5)["state"],"TEXT_EVIDENCE")
            self.assertFalse(knowledge.evidence(c,site,ver,"meaninglessxyz",5)["evidence"])
        task=dict(query="blue",limit=5,packet_id=pk["packet_id"],section_id=pk["evidence"][0]["section_id"],quote="blue and green labels",kind="capability")
        with self.assertRaises(SkillError):knowledge.produce(self.d,site,ver,[{**task,"quote":"red labels"}],True)
        with self.assertRaises(SkillError):knowledge.produce(self.d,site,ver,[task],False,"wrong")
        dry=knowledge.produce(self.d,site,ver,[task],True);self.assertEqual(dry["wrote_assets"],0)
        j=knowledge.produce(self.d,site,ver,[task],False,dry["batch_id"]);self.assertEqual(j["wrote_assets"],1)
        self.assertEqual(knowledge.produce(self.d,site,ver,[task],False,dry["batch_id"])["wrote_assets"],0)
        self.assertEqual(store.audit(self.d,site,ver)["verified_claims"],1)
        with store.connect(self.d) as c:
            a=knowledge.answer(c,site,ver,"blue",5);self.assertFalse(a["runtime_verified"]);self.assertEqual(a["answers"][0]["claim_id"],j["claim_ids"][0])
            with self.assertRaises(SkillError):knowledge.claims(c,"web-other",ver)
            with self.assertRaises(SkillError):knowledge.claims(c,site,"ws-other",j["claim_ids"][0])
        f=next((store.bodies(self.d)/"blobs").glob("*.bin"));f.write_bytes(b"synthetic damage")
        with self.assertRaises(SkillError):store.audit(self.d,site,ver)
if __name__=="__main__":unittest.main()
