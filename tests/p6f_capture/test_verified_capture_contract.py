"""Public regression fixtures; no external host, account, key or knowledge base."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "skill_interface"))
import cli
import analyze
import content_capture
from acceptance_execution_coordinator import Coordinator
from request_budget import GitHubRequestBudget
from content_ingest_coordinator import make_logical_identity
from asset_models import validate_id
from result import SkillError
sys.path.insert(0, str(Path(__file__).resolve().parent))
import installed_cli_fixture as fixture


class CaptureContract(unittest.TestCase):
    def test_quota_uses_fresh_authenticated_or_anonymous_headers(self):
        cases = [(200, "12", 12), (200, "0", 0), (403, "35", None),
                 (200, None, None), (200, "invalid", None), (200, "-1", None)]
        for token in ("test-only-not-a-token", None):
            for status, value, expected in cases:
                with self.subTest(status=status, value=value, auth=bool(token)):
                    b = GitHubRequestBudget(repository_id="1", commit_sha="a"*40,
                        execution_id="test", request_limit=10, reserve_requests=5)
                    b.observed_remaining = 999
                    class Reply:
                        def __enter__(self): return self
                        def __exit__(self, *args): pass
                    resp = Reply(); resp.status = status
                    resp.headers = {} if value is None else {"X-RateLimit-Remaining": value}
                    with patch("urllib.request.urlopen", return_value=resp) as opening:
                        got = Coordinator(budget=b).bootstrap_rate_limit(token=token)
                        req = opening.call_args.args[0]
                        self.assertEqual(req.full_url, "https://api.github.com/rate_limit")
                        self.assertEqual(req.get_header("Authorization"), "Bearer "+token if token else None)
                        self.assertNotIn("Authorization", req.headers)
                        self.assertEqual(got["observed_remaining"], expected)
                        self.assertEqual(b.consumed_requests, 1)

    def test_unicode_long_identity_and_legacy_compatibility(self):
        args = dict(repository_id="123", commit_sha="a"*40, file_path="README.md", git_blob_oid="b"*40)
        make = lambda **kw: make_logical_identity(**{**args, **kw})
        self.assertEqual(make(), "SL-BLOB-123::"+"a"*12+"::README.md::"+"b"*12)
        chinese = make(file_path="规范/入口.md")
        self.assertEqual(chinese, make(file_path="规范/入口.md"))
        for v in (chinese, make(file_path="x"*150)):
            validate_id(v, "logical_identity"); self.assertTrue(v.startswith("SL-BLOB2-"))
        for changed in ({"repository_id":"124"}, {"commit_sha":"a"*39+"c"},
                        {"git_blob_oid":"b"*39+"c"}, {"file_path":"规范/另一个.md"}):
            self.assertNotEqual(chinese, make(**{"file_path":"规范/入口.md", **changed}))

    def test_complete_and_incomplete_states(self):
        good = {"file_path":"README.md","status":"CAPTURED_VERIFIED","content_asset_id":"fixture"}
        def run(rows, paths, **opts):
            content_capture.require_complete_capture({"content":{"ok":True,"results":rows, **opts}}, paths)
        for state in ("CAPTURED_VERIFIED", "ALREADY_CAPTURED", "CONTENT_AVAILABLE_VERIFIED"):
            run([{**good,"status":state}], ["README.md"])
        for rows,paths,opts in [([],None,{}),([good],["README.md","missing"],{}),
            ([good],None,{"blocked_paths":[{"file_path":"hidden"}]}),
            ([{**good,"status":"PERSIST_BLOCKED"}],["README.md"],{}),
            ([{**good,"content_asset_id":None}],["README.md"],{})]:
            with self.assertRaises(SkillError) as err: run(rows,paths,**opts)
            self.assertEqual(err.exception.code,"CONTENT_CAPTURE_INCOMPLETE")
            self.assertNotEqual(err.exception.exit_code,0)

    def test_cli_gated_capture_fails_metadata_and_status_are_separate(self):
        fake = {"ok":True, "repository_id":"123", "commit_sha":"a"*40, "snapshot_asset_id":"fixture"}
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ, {"GITHUB_TOKEN":"fixture"}), \
                 patch.object(analyze, "analyze", side_effect=lambda **kw:dict(fake)) as identity, \
                 patch.object(cli, "_preflight_budget", return_value={"preflight":{
                     "can_begin":False, "block_reason":"INSUFFICIENT_REMAINING"}, "budget":GitHubRequestBudget(repository_id="123", commit_sha="a"*40, execution_id="test", request_limit=10)}) as gate:
                for extra, success in [([], True), (["--include-content","--content-path","README.md"],False)]:
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                        rc = cli.main(["--data-root",d,"analyze","https://github.com/example/repo","--no-token", *extra])
                    j = json.loads(out.getvalue()); self.assertEqual(rc==0,success); self.assertEqual(j["ok"],success)
                    self.assertIs(identity.call_args.kwargs["use_token"], False)
                    if not success:
                        self.assertIs(gate.call_args.kwargs["use_token"],False)
                        self.assertEqual(j["error"],"CONTENT_PREFLIGHT_BLOCKED")
                        self.assertEqual(j["detail"]["snapshot_asset_id"],"fixture")

    def test_real_offline_cli_covered_missing_mixed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture.build(tmp)
            for paths, accepted in [(["README.md"],True),(["MISSING.md"],False),(["README.md","MISSING.md"],False)]:
                args = ["--data-root",tmp,"analyze","https://github.com/jonschlinkert/is-number",
                        "--ref",fixture.COMMIT,"--commit",fixture.COMMIT,"--offline",
                        "--include-content","--license-known"]
                for p in paths: args += ["--content-path",p]
                out=io.StringIO()
                with contextlib.redirect_stdout(out),contextlib.redirect_stderr(io.StringIO()):
                    rc=cli.main(args)
                j=json.loads(out.getvalue())
                self.assertEqual((rc==0,j["ok"]), (accepted,accepted),j)
                if accepted: self.assertEqual(j["content"]["network_requests"],0)
                else: self.assertIn("MISSING.md",j["detail"]["missing_requested_paths"])

if __name__ == "__main__":
    unittest.main()
