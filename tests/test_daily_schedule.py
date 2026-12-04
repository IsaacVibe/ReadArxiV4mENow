"""Offline checks for scheduling and retry/skip behavior using disposable paper files."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DailyScheduleTests(unittest.TestCase):
    def test_calendar_has_quarter_hour_slots_per_weekday(self):
        data = plistlib.loads((ROOT / "automation/com.raven.arxiv.daily.plist.template").read_bytes())
        expected = {(d, h, m) for d in range(1, 6)
                    for h, m in (divmod(t, 60) for t in range(570, 901, 15))}
        slots = data["StartCalendarInterval"]
        self.assertEqual(len(slots), 115)
        self.assertEqual({(s["Weekday"], s["Hour"], s["Minute"]) for s in slots}, expected)
        self.assertNotIn("TZ", data["EnvironmentVariables"])
        self.assertEqual(data["ProgramArguments"][1], "__SCHEDULED_LAUNCH__")

    def test_window_boundaries_and_weekend(self):
        cases = {"10929": False, "10930": True, "11100": True, "11259": True,
                 "11500": True, "11501": False, "50900": False, "51500": True,
                 "61030": False, "71030": False, "": False}
        for stamp, allowed in cases.items():
            result = subprocess.run(["/bin/bash", "-c", 'source "$1"; raven_schedule_allows "$2"',
                                     "test", str(ROOT / "automation/scheduled_launch.sh"), stamp])
            self.assertEqual(result.returncode == 0, allowed, stamp)

    def test_gate_uses_system_timezone_even_with_inherited_tz(self):
        with tempfile.TemporaryDirectory() as folder:
            date = Path(folder) / "date"
            date.write_text('#!/bin/sh\n[ -z "${TZ+x}" ] || exit 2\necho 11501\n')
            date.chmod(0o755)
            result = subprocess.run(["/bin/bash", str(ROOT / "automation/scheduled_launch.sh"), "/missing.app"],
                                    env={**os.environ, "PATH": folder + ":/usr/bin:/bin", "TZ": "UTC"},
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("跳过自动抓取", result.stdout)

    def run_fixture(self, success):
        with tempfile.TemporaryDirectory(prefix="raven-daily-") as folder:
            project = Path(folder)
            (project / "automation").mkdir()
            for name in ["run_daily.sh", "sync_latest.py"]:
                shutil.copy2(ROOT / "automation" / name, project / "automation" / name)
            (project / "research_report.py").write_text("from pathlib import Path\nwith Path('report-calls').open('a') as f: f.write('x')")
            shutil.copy2(ROOT / "daily_archive.py", project)
            (project / "fetch_arxiv_list.py").write_text('''from pathlib import Path
import datetime, json
marker = Path('fetch-count')
marker.write_text(marker.read_text() + 'x' if marker.exists() else 'x')
''' + ('''now = datetime.datetime.now()
out = Path('public/archive') / now.strftime('%Y%m') / ('RAVEN_' + now.strftime('%Y%m%d') + '.json')
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({'date': now.date().isoformat(), 'total': 1, 'listingScope': 'new-submissions', 'listingIds': ['2611.10001'], 'papers': [{'url': 'https://arxiv.org/abs/2611.10001', 'title': 'Test', 'summary': 'Complete', 'aiSummary': 'Keep me'}]}))
''' if success else "print('No papers found')\n"))
            env = {k: v for k, v in os.environ.items() if not k.startswith("RAVEN_")}
            env.update(RAVEN_PYTHON=sys.executable, RAVEN_NOTIFY="0", RAVEN_FALLBACK_RSS="0", RAVEN_EARLY_READING="0",
                       RAVEN_LOG_KEEP_DAYS="0", RAVEN_TZ="UTC")
            cmd = ["/bin/bash", str(project / "automation/run_daily.sh")]
            first = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(first.returncode, 0 if success else 1, first.stdout + first.stderr)
            self.assertEqual((project / "fetch-count").read_text(), "x")
            status = json.loads((project / "logs/last_run.json").read_text())
            self.assertEqual(status["attempts"], 1)
            if success:
                data = next((project / "public/archive").rglob("*.json"))
                before = hashlib.sha256(data.read_bytes()).hexdigest()
                second = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                self.assertIn("幂等跳过", second.stdout)
                self.assertEqual((project / "report-calls").read_text(), "xx")
                self.assertEqual((project / "fetch-count").read_text(), "x")
                self.assertEqual(hashlib.sha256(data.read_bytes()).hexdigest(), before)

    def test_extra_slot_checks_only_listing_and_noon_still_runs_report(self):
        with tempfile.TemporaryDirectory() as folder:
            proj = Path(folder); (proj / 'automation').mkdir(); (proj / 'bin').mkdir()
            shutil.copy2(ROOT / 'automation/run_daily.sh', proj / 'automation')
            (proj / 'daily_archive.py').write_text('import sys; sys.exit(0)')
            (proj / 'fetch_arxiv_list.py').write_text("from pathlib import Path\nimport sys\nassert '--probe' in sys.argv\nraise SystemExit(int(Path('code').read_text()))")
            for name in ('fetch_arxiv_oai.py','fetch_arxiv.py','research_report.py'):
                (proj/name).write_text("from pathlib import Path; Path(__file__+'.used').touch()")
            fake = proj / 'bin/date'
            fake.write_text('#!/bin/bash\nif [ "$1" = +%H%M ]; then echo "$SLOT"; else exec /bin/date "$@"; fi\n'); fake.chmod(0o755)
            for slot, rc, report in [('1215',3,False),('1245',4,False),('1200',4,True),('1230',0,True)]:
                (proj/'code').write_text(str(rc)); marker=proj/'research_report.py.used'; marker.unlink(missing_ok=True)
                env={**os.environ,'PATH':str(fake.parent)+':'+os.environ['PATH'],'SLOT':slot,'RAVEN_PYTHON':sys.executable,'RAVEN_NOTIFY':'0'}
                result=subprocess.run(['/bin/bash',str(proj/'automation/run_daily.sh'),'--scheduled'],env=env,capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr); self.assertEqual(marker.exists(),report)
                self.assertFalse((proj/'fetch_arxiv_oai.py.used').exists()); self.assertFalse((proj/'fetch_arxiv.py.used').exists())

    def test_official_sources_pending_then_rss_then_verified_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / 'automation').mkdir()
            for name in ['run_daily.sh', 'sync_latest.py']:
                shutil.copy2(ROOT / 'automation' / name, project / 'automation' / name)
            shutil.copy2(ROOT / 'daily_archive.py', project)
            setup = """from datetime import date
from pathlib import Path
from daily_archive import merge_save
key = '2611.10001'
paper = dict(url='https://arxiv.org/abs/'+key, title='T', summary='S', authors=[], categories=[])
day = date.today().isoformat()
"""
            (project / 'fetch_arxiv_list.py').write_text(setup + "if not Path('ready').exists(): raise SystemExit(3)\nmerge_save(day,[paper],[key])")
            (project / 'fetch_arxiv.py').write_text(setup + "if not Path('rss-ready').exists(): raise SystemExit(3)\nwith open('used','a') as f: f.write('x')\nmerge_save(day,[paper])")
            env = {**os.environ, 'RAVEN_PYTHON':sys.executable, 'RAVEN_TZ':'UTC', 'RAVEN_NOTIFY':'0',
                   'RAVEN_MAX_ATTEMPTS':'1', 'RAVEN_FALLBACK_RSS':'1', 'RAVEN_EARLY_READING':'0'}
            cmd = ['/bin/bash', str(project / 'automation/run_daily.sh'), '--recheck']
            for expected in ['pending','unverified','success']:
                if expected == 'unverified': (project / 'rss-ready').touch()
                if expected == 'success': (project / 'ready').touch()
                result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(json.loads((project/'logs/last_run.json').read_text())['status'],expected)
                if expected == 'pending':
                    self.assertFalse((project/'public/latest.json').exists())
                    self.assertFalse((project/'used').exists())
                    continue
                self.assertTrue((project/'public/latest.json').exists())
                self.assertEqual((project/'used').read_text(), 'x')

    def test_launcher_defaults_to_preview_then_official(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / 'automation').mkdir()
            for name in ('start_app.sh', 'daily_archive.py', 'automation/run_daily.sh',
                         'automation/node_runtime.sh', 'automation/sync_latest.py'):
                shutil.copy2(ROOT / name, project / name)
            setup = """from datetime import date
from pathlib import Path
from daily_archive import merge_save
day = date.today().isoformat()
key = '2612.00209'
paper = dict(url='https://arxiv.org/abs/'+key, title='T', summary='S', authors=[], categories=[])
"""
            (project / 'fetch_arxiv_list.py').write_text(setup + "if not Path('official').exists(): raise SystemExit(3)\nmerge_save(day,[paper],[key])")
            (project / 'fetch_arxiv_oai.py').write_text(setup + "with open('oai','a') as f: f.write('x')\nmerge_save(day,[paper],early=True)")
            (project / 'fetch_arxiv.py').write_text("from pathlib import Path\nPath('rss').touch()")
            env = {k: v for k, v in os.environ.items() if not k.startswith('RAVEN_')}
            env.update(RAVEN_PYTHON=sys.executable, RAVEN_TZ='UTC', RAVEN_NO_SERVER='1', RAVEN_NO_OPEN='1')
            def launch():
                result = subprocess.run(['/bin/bash', str(project / 'start_app.sh'), '--fetch'], env=env,
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                index = json.loads((project / 'public/latest.json').read_text())
                return project / 'public' / index['latest_file']
            path = launch()
            preview = json.loads(path.read_text())
            self.assertTrue(preview['earlyReading'])
            self.assertNotIn('listingIds', preview)
            preview['papers'][0]['aiSummary'] = 'my saved note'
            path.write_text(json.dumps(preview))
            (project / 'official').touch()
            self.assertEqual(launch(), path)
            verified = json.loads(path.read_text())
            self.assertEqual(verified['listingIds'], ['2612.00209'])
            self.assertNotIn('earlyReading', verified)
            self.assertEqual(verified['papers'][0]['aiSummary'], 'my saved note')
            self.assertEqual((project / 'oai').read_text(), 'x')
            self.assertFalse((project / 'rss').exists())

    def test_failure_runs_once_without_internal_retry(self):
        self.run_fixture(success=False)

    def test_success_skips_subsequent_run_and_preserves_data(self):
        self.run_fixture(success=True)


if __name__ == "__main__":
    unittest.main()
