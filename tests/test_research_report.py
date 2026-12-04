import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from daily_archive import paths
from research_report import generate, main

DAY = '2026-12-04'


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd()); os.chdir(tmp.name)
        self.calls = []

    def archive(self, ids, official=False, changed=None):
        p, _ = paths(DAY); p.parent.mkdir(parents=True, exist_ok=True)
        papers = [dict(url=f'https://arxiv.org/abs/2612.{n:05}', title=f'Paper {n}',
                       summary='Revised' if n == changed else 'Abstract', aiSummary='private note') for n in ids]
        data = dict(date=DAY, total=len(papers), papers=papers, conversations=['private'])
        if official: data.update(listingScope='new-submissions', listingIds=[p['url'].split('/')[-1] for p in papers])
        p.write_text(json.dumps(data))

    def model(self, rows, cfg):
        self.assertNotIn('private', json.dumps(rows)); self.calls.append([p['id'] for p in rows])
        return [dict(id=p['id'], tier=min(i, 3), score=i, summary='观测结果。') for p in rows for i in [int(p['id'].split('.')[1])]]

    def test_preview_promoted_with_changed_abstract_and_dropped_candidate(self):
        self.archive([1, 2, 3, 4]); noon = generate(DAY, {}, self.model); original = noon.read_bytes()
        self.assertIn('Paper 4', noon.read_text()); self.assertNotIn('Paper 3', noon.read_text())
        self.archive([1, 2, 3, 5], True, changed=1); generate(DAY, {}, self.model)
        review = noon.with_name('reviewed.md').read_text(); self.assertEqual(original, noon.read_bytes())
        self.assertIn('Paper 5', review); self.assertNotIn('Paper 4', review)
        self.assertEqual(self.calls[-1], ['2612.00001', '2612.00005']); generate(DAY, {}, self.model)
        self.assertEqual(len(self.calls), 2)

    def test_no_data_and_empty_match_are_different(self):
        noon = generate(DAY, {}, self.model); self.assertIn('暂无当日数据', noon.read_text()); self.assertEqual(self.calls, [])
        self.archive([0], True); generate(DAY, {}, self.model)
        final = noon.with_name('reviewed.md').read_text(); self.assertIn('正式版 · 1 篇', final); self.assertNotIn('- Paper', final)

    def test_interrupted_noon_freezes_input_and_does_not_publish_partial_output(self):
        self.archive(range(1, 13)); dest = Path('reports') / DAY / 'noon.md'
        def incomplete(rows, cfg): return self.model(rows, cfg) if len(rows) == 10 else []
        with self.assertRaises(ValueError): generate(DAY, {}, incomplete)
        self.assertFalse(dest.exists()); self.archive([1, 14], True); generate(DAY, {}, self.model)
        self.assertIn('12 篇', dest.read_text()); self.assertIn('2 篇', dest.with_name('reviewed.md').read_text())
        self.assertEqual([len(c) for c in self.calls], [10, 2, 1])

    def test_before_noon_does_not_create_files(self):
        from datetime import datetime
        with patch('sys.argv', ['report', '--scheduled']), patch('research_report.datetime') as clock:
            clock.now.return_value = datetime(2026, 12, 4, 11, 59); main()
        self.assertFalse(Path('reports').exists())
