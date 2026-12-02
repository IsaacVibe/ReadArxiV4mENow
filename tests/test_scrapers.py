"""Archive compatibility checks for the shared RSS, list, and preview writer."""
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from daily_archive import merge_save, paper_id, paths

ROOT = Path(__file__).resolve().parents[1]
DAY = '2026-04-27'


class ScraperOutputTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.papers = json.loads((ROOT / 'public/example-papers.json').read_text())['papers']

    def test_monthly_outputs_and_relative_index(self):
        self.assertFalse(merge_save(DAY, self.papers))  # RSS is readable but provisional.
        self.assertTrue(merge_save(DAY, self.papers, [paper_id(p) for p in self.papers]))
        path, md = paths(DAY)
        self.assertEqual(json.loads(path.read_text())['papers'], self.papers)
        self.assertTrue(md.is_file())
        runner = Path('automation/sync_latest.py')
        runner.parent.mkdir()
        shutil.copy2(ROOT / runner, runner)
        subprocess.run([sys.executable, str(runner)], check=True, capture_output=True)
        self.assertEqual(json.loads(Path('public/latest.json').read_text()),
                         {'latest_file': 'archive/202604/RAVEN_20260427.json'})

    def test_legacy_workspace_is_merged_in_place_with_notes(self):
        legacy = Path('public/RAVEN_20260427.json')
        legacy.parent.mkdir()
        legacy.write_text(json.dumps({'date': DAY, 'papers': [dict(self.papers[0], aiSummary='keep')]}))
        self.assertTrue(merge_save(DAY, self.papers, [paper_id(p) for p in self.papers]))
        self.assertEqual(json.loads(legacy.read_text())['papers'][0]['aiSummary'], 'keep')
        self.assertTrue(Path('astroph_2026-04-27.md').exists())
        self.assertFalse(Path('public/archive').exists())

    def test_unknown_workspace_structure_is_preserved(self):
        path, _ = paths(DAY)
        path.parent.mkdir(parents=True)
        path.write_text('{"personal-note":"keep this"}')
        with self.assertRaises(ValueError):
            merge_save(DAY, self.papers)
        self.assertEqual(path.read_text(), '{"personal-note":"keep this"}')

    def test_empty_result_does_not_create_outputs(self):
        self.assertFalse(merge_save(DAY, []))
        self.assertEqual(list(Path('.').iterdir()), [])

    def test_date_validation(self):
        for name in ('fetch_arxiv', 'fetch_arxiv_list'):
            module = importlib.import_module(name)
            self.assertEqual(module.parse_cli_date_yyyymmdd('20260427'), '2026-04-27')
            self.assertIsNone(module.parse_cli_date_yyyymmdd('20260230'))
            self.assertIsNone(module.parse_cli_date_yyyymmdd('2026-04-27'))
