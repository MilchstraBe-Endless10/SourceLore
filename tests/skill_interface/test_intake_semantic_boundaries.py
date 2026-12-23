"""Material origin is not proof. Restricted text remains non-exportable."""
import json
import sqlite3
import sys
import types
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
for name in ('semantic_knowledge','storage','skill_interface','views','integrations'):
    sys.path.insert(0,str(ROOT/'src'/name))
sys.path.insert(0,str(ROOT/'src'))
import semantic_models as M
import semantic_pipeline as P
import semantic_store as S
from integrations import distribution_policy as policy

class IntakeSemanticBoundaries(unittest.TestCase):
    def test_conservative_material_classification(self):
        for observed,expected in [('source_literal','code_text_only'),('config_declaration','config_text_only')]:
            kind=M.effective_source_category(observed)
            self.assertEqual(kind,expected)
            self.assertEqual(P._cap_support_level(M.S_DIRECTLY_SUPPORTED,M.K_DEPENDENCY,kind,True),M.S_PARTIALLY_SUPPORTED)
            verdict=policy.classify(dict(source_category=kind,support_level=M.S_PARTIALLY_SUPPORTED,
                                         distribution_allowed=False,copy_permitted=False,evidence_ref_count=1))
            self.assertFalse(verdict['body_allowed'])
            self.assertEqual(verdict['tier'],'deny')
        unknown=M.effective_source_category('not-a-category')
        self.assertEqual(unknown,'unverified')
        self.assertEqual(P._cap_support_level(M.S_DIRECTLY_SUPPORTED,M.K_DEPENDENCY,unknown,True),M.S_NOT_SUPPORTED)
    def test_exact_lookup_is_scoped_to_semantic_current_view(self):
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        c.executescript('create table assets(asset_id,repository_id,asset_type,payload_json);'
                        'create table current_view(logical_identity,repository_id,current_asset_id);')
        c.execute('insert into assets values(?,?,?,?)',('a','fixture',S.ASSET_TYPE,json.dumps(dict(repository_id='fixture',commit_sha='version'))))
        c.execute('insert into current_view values(?,?,?)',('fixture-sem','fixture','a'))
        st=types.SimpleNamespace(conn=c)
        self.assertTrue(S.find_by_id(st,'fixture-sem',repository_id='fixture',commit_sha='version')['ok'])
        self.assertEqual(S.find_by_id(st,'fixture-sem',repository_id='fixture',commit_sha='other')['error'],'NOT_FOUND')
        self.assertEqual(S.find_by_id(st,'fixture-sem',repository_id='unused',commit_sha='version')['error'],'NOT_FOUND')
        c.close()

if __name__=='__main__':unittest.main()
