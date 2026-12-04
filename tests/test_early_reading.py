import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from daily_archive import merge_save, paths, read_existing
from fetch_arxiv_oai import sync_today


class Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 2)


def record(key, when='Mon, 30 Nov 2026 19:08:34 GMT', revision=False, categories='astro-ph.GA cs.LG'):
    v2 = '<version version="v2"><date>Tue, 1 Dec 2026 14:00:00 GMT</date></version>' if revision else ''
    return f'''<record><header><datestamp>2026-12-02</datestamp></header><metadata><arXivRaw>
      <id>{key}</id><version version="v1"><date>{when}</date></version>{v2}<categories>{categories}</categories>
      <title>Paper {key}</title><abstract>Abstract</abstract><authors>A. Author</authors></arXivRaw></metadata></record>'''


class EarlyTests(unittest.TestCase):
    def test_updates_never_write_back_and_official_roster_keeps_ai(self):
        with tempfile.TemporaryDirectory() as tmp, patch('fetch_arxiv_oai.date', Today), patch('daily_archive.date', Today):
            cwd = Path.cwd(); os.chdir(tmp)
            self.addCleanup(os.chdir, cwd)
            day = '2026-12-02'; history = []
            for old_day in ['2026-11-01','2026-12-01']:
                old, md = paths(old_day); old.parent.mkdir(parents=True, exist_ok=True)
                old.write_text(json.dumps({'papers':[{'url':'https://arxiv.org/abs/2612.00002','aiSummary':'keep'}]})); md.write_text('private notes')
                history.extend((p,p.read_bytes(),p.stat().st_mtime_ns) for p in (md,old))
            def fetch(url):
                q = parse_qs(urlsplit(url).query)
                if 'resumptionToken' in q:
                    self.assertEqual(q,{'verb':['ListRecords'],'resumptionToken':['next token']}); rows=record('2612.00003')
                else:
                    self.assertEqual(q['from'],[day]); self.assertEqual(q['until'],[day]); rows=(record('2612.00209') + record('2612.00002') + record('2609.33333','Mon, 28 Sep 2026 19:08:34 GMT') + record('2612.88888',categories='cs.LG astro-ph.GA') + record('2612.99999',revision=True) + '<resumptionToken>next token</resumptionToken>')
                return ('<OAI-PMH><ListRecords>'+rows+'</ListRecords></OAI-PMH>').encode()
            self.assertEqual(sync_today(fetch,lambda _:None),0)
            data,_=read_existing(day); self.assertTrue(data['earlyReading']); self.assertEqual(data['total'],2)
            p, md=paths(day); before=[(f.read_bytes(),f.stat().st_mtime_ns) for f in [p,md]]
            self.assertEqual(sync_today(fetch,lambda _:None),3); self.assertEqual(before,[(f.read_bytes(),f.stat().st_mtime_ns) for f in [p,md]])
            keep=data['papers'][1]; self.assertTrue(keep['url'].endswith('2612.00209'))
            data.update(dailySummary='Read [2]',dailyPicks={'astro-ph.GA':[{'url':keep['url'],'reason':'keep'}]},conversations=[{'id':'x'}]); keep['aiSummary']='mine'; p.write_text(json.dumps(data))
            merge_save(day,[keep],['2612.00209']); final,_=read_existing(day)
            self.assertNotIn('earlyReading',final); self.assertNotIn('dailySummary',final); self.assertEqual(final['earlyOverview'],{'text':'Read [2]','paperUrls':[x['url'] for x in data['papers']]}); self.assertEqual(final['papers'][0]['aiSummary'],'mine'); self.assertEqual(final['dailyPicks'],data['dailyPicks']); self.assertEqual(final['conversations'],data['conversations'])
            self.assertEqual(sync_today(lambda _:self.fail('unnecessary network call')),3)
            for path,raw,mtime in history:
                self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),(raw,mtime))
