"""Regression for complete, stable section indexing of large text blocks."""
import hashlib
from pathlib import Path
import sqlite3
import sys
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src' / 'views'))
import content_section_derivation as sections
import section_index as idx


class ChunkIntegrity(unittest.TestCase):
    def sectionize(self, path, text):
        meta={'digest':'sha256:'+hashlib.sha256(text.encode()).hexdigest()}
        result, note = sections.derive_sections_for_blob(repository_id='r', commit_sha='c',
                                      path=path, text=text, meta=meta)
        self.assertEqual(note['status'],'DERIVED')
        return result

    def assert_spans(self, text, result):
        self.assertEqual(len(result),len({s['section_id'] for s in result}))
        raw = text.encode()
        for s in result:
            start,end=s['byte_start'],s['byte_end']
            self.assertEqual(raw[start:end].decode(),s['body'])
            self.assertEqual(raw[:start].count(b'\n')+1,s['line_start'])
            self.assertEqual(raw[:max(start,end-1)].count(b'\n')+1,s['line_end'])

    def test_long_identical_lines_and_unicode_in_single_line(self):
        text='中文🐋'*4200+'\n'+'中文🐋'*4200+'\n'
        chunks=self.sectionize('f.js',text)
        self.assertGreater(len(chunks),4)
        self.assert_spans(text,chunks)
        self.assertEqual(chunks,self.sectionize('f.js',text))
        self.assertEqual(''.join(s['body'] for s in chunks),text.replace('\n',''))

    def test_markdown_crlf_no_eof_newline_and_trailing_lf(self):
        for suffix in ('','\n'):
            text='# H\r\n\r\n'+'\r\n'.join(['x🐋'*51]*165)+suffix
            chunks=self.sectionize('README.md',text)
            self.assertGreater(len(chunks),2)
            self.assert_spans(text,chunks)

    def test_failure_rolls_back_old_index_and_keeps_other_repo(self):
        st=types.SimpleNamespace(conn=sqlite3.connect(':memory:'))
        st.conn.row_factory=sqlite3.Row
        initial=self.sectionize('x.js','first')
        for rid in ('r','other'):
            self.assertTrue(idx.rebuild_section_index(st,repository_id=rid,commit_sha='c',sections=initial)['ok'])
        fresh=self.sectionize('x.js','second')
        bad=idx.rebuild_section_index(st,repository_id='r',commit_sha='c',sections=fresh+fresh)
        self.assertFalse(bad['ok'])
        self.assertEqual([tuple(x) for x in st.conn.execute('select repository_id,body from section_fts order by 1')],[('other','first'),('r','first')])

if __name__=='__main__': unittest.main()
