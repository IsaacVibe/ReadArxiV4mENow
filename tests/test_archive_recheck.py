"""A fully abstracted RSS subset must not suppress reconciliation with the listing."""
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from daily_archive import complete, merge_save, paths
import fetch_arxiv_list as crawler
from fetch_arxiv import fetch_latest_arxiv

DAY = '2026-11-20'
A, B = '2611.10001', '2611.10002'


def paper(key, summary):
    return dict(title=key, summary=summary, url='https://arxiv.org/abs/' + key, authors=[], categories=[])


def listing(ids, expected, section):
    rows = ''.join(f'<dt><a href="/abs/{key}">paper</a></dt><dd><div class="list-title">{key}</div>'
                   f'<p class="mathjax">Abstract {key}</p></dd>' for key in ids)
    heading = (f'Fri, 20 Nov 2026 (showing {len(ids)} of {expected} entries)' if section == 'pastweek'
               else f'Showing new listings for Friday, 20 November 2026</h3><h3>New submissions (showing {len(ids)} of {expected} entries)')
    return f'<dl><h3>{heading}</h3>{rows}</dl>'.encode()


class RecheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.path, self.md = paths(DAY)
        self.path.parent.mkdir(parents=True)
        self.original = dict(date=DAY, total=1, papers=[dict(paper(B, 'saved'), aiSummary='keep')],
                             conversations={'c': 'note'}, dailySummary='highlights', dailyPicks={'field': []})
        self.path.write_text(json.dumps(self.original))
        self.md.write_text('original markdown')

    def run_sync(self, ids, count):
        def fetch(_opener, url, **_):
            section = url.split('/')[-1].split('?')[0]
            self.assertIn(section, ('pastweek', 'new'))
            return listing(ids, count, section)
        with patch.object(crawler, 'fetch_bytes', side_effect=fetch) as requests:
            result = crawler.sync_from_list(target_date=DAY, resume=False, use_cache=False)
        return result, requests.call_count

    def test_rss_repair_then_recheck_for_later_additions(self):
        self.assertFalse(complete(self.original, DAY))
        self.assertEqual(self.run_sync([B], 1), (True, 1))
        self.assertEqual(self.run_sync([A, B], 2), (True, 1))
        data = json.loads(self.path.read_bytes())
        self.assertEqual(data['papers'][0], dict(self.original['papers'][0], summary='Abstract ' + B))
        self.assertEqual(data['papers'][1]['summary'], 'Abstract ' + A)
        for k in ['dailySummary', 'dailyPicks', 'conversations']:
            self.assertEqual(data[k], self.original[k])
        before = [(p.stat().st_mtime_ns, p.read_bytes()) for p in [self.md, self.path]]
        self.assertEqual(self.run_sync([B, A], 2), (True, 1))
        self.assertEqual(before, [(p.stat().st_mtime_ns, p.read_bytes()) for p in [self.md, self.path]])

    def test_probe_detects_same_count_replacement_but_does_not_rewrite_unchanged(self):
        self.run_sync([B], 1)
        before = self.path.stat().st_mtime_ns
        with patch.object(crawler, 'fetch_bytes', return_value=listing([B], 1, 'new')) as get:
            with self.assertRaises(crawler.ListingUnchanged):
                crawler.sync_from_list(target_date=DAY, probe=True)
            self.assertEqual(get.call_count, 1)
            self.assertEqual(self.path.stat().st_mtime_ns, before)
        with patch.object(crawler, 'fetch_bytes', return_value=listing([A], 1, 'new')) as get:
            self.assertTrue(crawler.sync_from_list(target_date=DAY, probe=True))
            self.assertEqual(get.call_count, 1)
            self.assertEqual(json.loads(self.path.read_bytes())['listingIds'], [A])

    def test_truncated_duplicate_or_offline_listing_preserves_both_files(self):
        before = self.path.read_bytes(), self.md.read_bytes()
        for ids, count in [([A], 2), ([A, A], 2), ([], 1)]:
            with self.assertRaises(ValueError):
                self.run_sync(ids, count)
        with patch.object(crawler, 'fetch_bytes', side_effect=OSError('offline')), self.assertRaises(OSError):
            crawler.sync_from_list(target_date=DAY)
        self.assertEqual(before, (self.path.read_bytes(), self.md.read_bytes()))

    def test_missing_abstract_or_missing_expected_id_is_not_complete(self):
        remaining = [f'2611.{i:05d}' for i in range(20, 29)]
        self.assertFalse(merge_save(DAY, [paper(key, 'ok') for key in remaining] + [paper(A, ' ')], [A, B, *remaining]))
        self.assertTrue(merge_save(DAY, [paper(A, 'filled')], [A, B, *remaining]))
        data = json.loads(self.path.read_bytes())
        data['papers'][-1] = paper('2611.39999', 'substituted')
        self.assertFalse(complete(data, DAY))

    def test_only_explicit_new_section_can_certify_the_roster(self):
        new = listing([A], 1, 'new').decode()
        for heading, key in [('Cross submissions', B), ('Replacement submissions', '2611.99999')]:
            new += f'<dl><h3>{heading} (showing 1 of 1 entries)</h3><dt><a href="/abs/{key}">ID</a></dt><dd></dd></dl>'
        with patch.object(crawler, 'fetch_bytes', return_value=new.encode()):
            self.assertTrue(crawler.sync_from_list(target_date=DAY, use_cache=False, resume=False))
        self.assertEqual(json.loads(self.path.read_bytes())['listingIds'], [A])
        original = self.path.read_bytes()
        with patch.object(crawler, 'fetch_bytes', return_value=listing([A, B], 2, 'pastweek')):
            with self.assertRaises(ValueError):
                crawler.sync_from_list(target_date=DAY)
        self.assertEqual(self.path.read_bytes(), original)

    def test_rss_new_only_even_when_cross_has_astro_primary(self):
        types = ['new','cross','replace','replace-cross','unknown']
        items = ''.join(f'<item><arxiv:announce_type>{kind}</arxiv:announce_type><title>{kind}</title>'
                        f'<link>https://arxiv.org/abs/2611.1000{i}</link><description>Abstract: Test</description>'
                        '<category>astro-ph.GA</category></item>' for i,kind in enumerate(types))
        feed = ('<rss xmlns:arxiv="http://arxiv.org/schemas/atom"><channel>'
                '<pubDate>Fri, 20 Nov 2026 00:00:00 GMT</pubDate>'+items+'</channel></rss>')
        from unittest.mock import Mock
        papers, _, day = fetch_latest_arxiv(Mock(open=lambda *args, **kw: BytesIO(feed.encode())))
        self.assertEqual(day, DAY)
        self.assertEqual([p['title'] for p in papers], ['new'])

    def test_explicit_zero_new_is_not_a_missing_section(self):
        self.assertEqual(self.run_sync([], 0), (True, 1))
        data = json.loads(self.path.read_bytes())
        self.assertTrue(complete(data, DAY))
        self.assertEqual(data['papers'], [])
        self.assertTrue(merge_save(DAY, [paper(A, 'RSS')]))
        self.assertEqual(json.loads(self.path.read_bytes())['papers'], [])

    def test_rss_only_is_provisional(self):
        self.assertFalse(merge_save(DAY, [paper(A, 'RSS abstract')]))
        self.assertNotIn('listingIds', json.loads(self.path.read_bytes()))


if __name__ == '__main__':
    unittest.main()
