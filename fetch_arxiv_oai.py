"""抢先阅读：读取 arXiv OAI，只向今天的工作区追加首次投稿候选。"""
from datetime import date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import sys
import time as clock
from urllib.parse import urlencode
from urllib.request import Request
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

from daily_archive import has_new_roster, merge_save, paper_id, paths, read_existing
from arxiv_tls import CertificateError, check_certificate_error, create_opener, resolve_ca_bundle_path

ENDPOINT = 'https://oaipmh.arxiv.org/oai'


def previous_weekday(day):
    day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def submission_window(day):
    # Conservative ordinary announcement window. Holds and holidays are resolved by the official list.
    end = previous_weekday(day)
    eastern = ZoneInfo('America/New_York')
    return tuple(datetime.combine(d, time(14), eastern) for d in (previous_weekday(end), end))


def candidates(day, fetch, wait=clock.sleep):
    start, end = submission_window(day)
    params = dict(verb='ListRecords', metadataPrefix='arXivRaw', set='physics:astro-ph',
                  until=day.isoformat(), **{'from': day.isoformat()})
    papers, tokens = {}, set()
    while True:
        root = ET.fromstring(fetch(ENDPOINT + '?' + urlencode(params)))
        error = root.find('{*}error')
        if error is not None:
            if error.get('code') == 'noRecordsMatch':
                break
            raise ValueError(f'OAI {error.get("code")}: {error.text}')
        listing = root.find('{*}ListRecords')
        if listing is None:
            raise ValueError('OAI 返回的不是论文列表')
        for row in listing.findall('{*}record'):
            head, meta = row.find('{*}header'), row.find('{*}metadata/{*}arXivRaw')
            if head is None or head.get('status') == 'deleted' or meta is None:
                continue
            versions = meta.findall('{*}version')
            if len(versions) != 1 or versions[0].get('version') != 'v1':
                continue
            try:
                submitted = parsedate_to_datetime(versions[0].findtext('{*}date') or '')
                if not start < submitted <= end:
                    continue
            except (TypeError, ValueError):
                continue
            key = meta.findtext('{*}id') or ''
            fields = (meta.findtext('{*}categories') or '').split()
            if not fields or not fields[0].startswith('astro-ph.'):
                continue  # A secondary astro-ph category is a cross-list, not a new astro-ph submission.
            categories = [c for c in fields if c.startswith('astro-ph.')]
            title, abstract, authors = (' '.join((meta.findtext('{*}'+k) or '').split()) for k in ('title','abstract','authors'))
            if categories and title and abstract and re.fullmatch(r'\d{4}\.\d{4,5}', key):
                papers[key] = dict(title=title, summary=abstract, authors=[authors] if authors else [],
                                   categories=categories, url='https://arxiv.org/abs/' + key)
        token = (listing.findtext('{*}resumptionToken') or '').strip()
        if not token:
            break
        if token in tokens:
            raise ValueError('OAI 返回重复分页标记，停止本轮')
        tokens.add(token)
        params = dict(verb='ListRecords', resumptionToken=token)
        wait(3.1)
    return papers


def sync_today(fetch, wait=clock.sleep):
    day = date.today()  # The runner already sets TZ; there is deliberately no historical --date option.
    stamp = day.isoformat()
    current, _ = read_existing(stamp)
    if has_new_roster(current) or current.get('listingIds') or day.weekday() >= 5:
        return 3
    papers = candidates(day, fetch, wait)
    known = {paper_id(p) for p in current.get('papers', [])}
    # A candidate cannot already have been announced before its v1 submission.
    # Read only IDs from the few eligible previous days. No historical writer is called.
    past = submission_window(day)[0].date()
    while papers and past < day:
        path, _ = paths(past.isoformat())
        if path.exists():
            data = json.loads(path.read_bytes())
            known.update(paper_id(p) for p in data['papers'])
        past += timedelta(days=1)
    new = [p for k, p in sorted(papers.items()) if k not in known]
    if not new:
        print('抢先阅读：没有新增的首次投稿候选。')
        return 3
    if date.today() != day:
        raise ValueError('日期已切换，下次按新日期重新检查')
    merge_save(stamp, new, early=True)
    print(f'抢先阅读：新增 {len(new)} 篇候选，等待正式目录核对。')
    return 0


if __name__ == '__main__':
    def fetch(url):
        with opener.open(Request(url, headers={'User-Agent': 'RAVEN/1.0 (arXiv daily metadata reader)'}), timeout=20) as response:
            return response.read()
    try:
        opener = create_opener(resolve_ca_bundle_path(None), False)
        sys.exit(sync_today(fetch))
    except CertificateError as error:
        sys.exit(str(error))
    except (OSError, ValueError, ET.ParseError) as error:
        try:
            check_certificate_error(error)
        except CertificateError as cert_error:
            sys.exit(str(cert_error))
        sys.exit(f'抢先阅读暂不可用：{error}')
