import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from configure_archive import move_data
from daily_archive import paths, merge_save


class ArchiveTests(unittest.TestCase):
    def test_migration_preserves_conflicting_workspaces_and_reader_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj=Path(tmp)/'code'; root=Path(tmp)/'cloud space'; (proj/'public').mkdir(parents=True); (root/'202612').mkdir(parents=True)
            day='2026-12-04'; name='RAVEN_20261204.json'; src=proj/'public'/name; dst=root/'202612'/name
            src.write_text('{"dailySummary":"old"}'); dst.write_text('{"dailySummary":"keep"}'); self.assertEqual(move_data(proj,root),1)
            self.assertFalse(src.exists()); self.assertEqual(json.loads(dst.read_bytes())['dailySummary'],'keep'); self.assertEqual(json.loads(next(dst.parent.glob('imports/*.json')).read_bytes())['dailySummary'],'old'); self.assertEqual(move_data(proj,root),0)
            with patch.dict(os.environ,RAVEN_ARCHIVE_DIR=str(root)):
                self.assertEqual(paths(day)[0],dst.resolve())
                self.assertTrue(merge_save('2026-12-07',[],[])); self.assertTrue((root/'202612/astroph_2026-12-07.md').is_file())
