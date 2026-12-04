"""Integrity checks and non-destructive updates for daily paper workspaces."""
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def archive_root(project=None):
    """Machine-local configuration; never silently recreate an unavailable volume."""
    config = Path(project or '.') / '.raven-archive'
    value = os.environ.get('RAVEN_ARCHIVE_DIR')
    if value is None and config.exists(): value = config.read_text(encoding='utf-8').strip()
    if value is None: return None  # Backward compatibility for unconfigured legacy installs.
    root = Path(value).expanduser()
    if not value or not root.is_absolute() or not root.is_dir():
        raise ValueError('存档目录不可用，请确认挂载/下载状态或重新配置。')
    return root.resolve()


def paths(day):
    stamp = date.fromisoformat(day).strftime('%Y%m%d')
    root = archive_root()
    if root:
        directory = root / stamp[:6]
        return directory / f'RAVEN_{stamp}.json', directory / f'astroph_{day}.md'
    archive = Path('public/archive') / stamp[:6] / f'RAVEN_{stamp}.json'
    legacy = Path('public') / archive.name
    path = legacy if legacy.exists() and not archive.exists() else archive
    return path, (Path('.') if path == legacy else path.parent) / f'astroph_{day}.md'


def paper_id(paper):
    match = re.fullmatch(r'https?://(?:export\.)?arxiv\.org/abs/(\d{4}\.\d{4,5})(?:v\d+)?/?', str(paper.get('url', '')))
    return match[1] if match else None


def read_existing(day):
    path, _ = paths(day)
    if not path.exists():
        return {}, None
    raw = path.read_bytes()
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError):
        return {}, raw  # Keep the original bytes in a recovery copy before replacing.
    if not isinstance(data, dict) or data.get('date', day) != day or not isinstance(data.get('papers'), list):
        raise ValueError(f'无法安全合并 {path}：文件结构或日期不匹配，已保留原件')
    return data, raw


def has_new_roster(data):
    return data.get('listingScope') == 'new-submissions' and isinstance(data.get('listingIds'), list)


def complete(data, day):
    ids = data.get('listingIds')
    papers = data.get('papers', [])
    if data.get('date') != day or not has_new_roster(data) or data.get('total') != len(papers):
        return False
    def nonblank(value):
        return isinstance(value, str) and bool(value.strip())

    valid = {paper_id(p) for p in papers if isinstance(p, dict) and
             nonblank(p.get('title')) and nonblank(p.get('summary'))}
    return None not in valid and len(valid) == len(papers) and len(ids) == len(papers) and all(isinstance(i, str) for i in ids) and set(ids) == valid


@contextmanager
def staged(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(content)
            f.flush()
            yield tmp
        finally:
            tmp.unlink(missing_ok=True)


def backup(path, raw):
    if raw is not None:
        directory = path.parent / 'recovery' if archive_root() else Path('logs/archive-recovery')
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        copy = directory / f'{path.name}.{hashlib.sha256(raw).hexdigest()[:16]}.bak'
        if not copy.exists():
            with staged(copy, raw) as tmp:
                os.replace(tmp, copy)


def merge_save(day, incoming, listing_ids=None, *, early=False):
    if not incoming and listing_ids != []:
        return False
    path, md = paths(day)
    data, raw = read_existing(day)  # Re-read after the network calls, including any new notes.
    official = set(listing_ids) if listing_ids is not None else None
    papers = list(data.get('papers', []))
    if early:
        if day != date.today().isoformat() or has_new_roster(data) or data.get('listingIds'):
            return False
        known = {paper_id(p) for p in papers}
        incoming = [p for p in incoming if paper_id(p) not in known]
        if not incoming:
            return False
        data['earlyReading'] = True
    previous_urls = [p['url'] for p in papers]
    removed = set()
    if official is not None:
        if not official <= {paper_id(p) for p in papers + incoming}:
            raise ValueError('官方目录不完整，保留已有工作区')
        if any(paper_id(p) not in official for p in incoming):
            raise ValueError('收到目录以外的论文，保留已有工作区')
        removed = {paper_id(p) for p in papers} - official
        papers = [p for p in papers if paper_id(p) in official]
    elif has_new_roster(data) or data.get('listingIds'):
        # A limited scrape or RSS snapshot cannot change known membership.
        incoming = [p for p in incoming if paper_id(p) in data['listingIds']]
        if not incoming:
            return complete(data, day)
    by_id = {paper_id(p): p for p in papers}
    for item in incoming:
        key = paper_id(item)
        if not key:
            raise ValueError('无效的 arXiv 论文链接，未写入')
        if key not in by_id:
            papers.append(item)
            by_id[key] = item
        else:
            old = by_id[key]
            for field in ('title', 'summary', 'categories', 'authors'):
                if official is not None and field == 'summary' and data.get('pendingOfficialMetadata'):
                    old[field] = item.get(field) or ''  # Missing official abstract must be retried.
                elif official is not None and item.get(field):
                    old[field] = item[field]
                elif not old.get(field) or (isinstance(old[field], str) and not old[field].strip()):
                    old[field] = item.get(field) or old.get(field)
    if official is not None:
        data.pop('pendingOfficialMetadata', None)
        if data.pop('earlyReading', False) and data.get('dailySummary'):
            snapshot = data.get('earlyOverview') or {}
            if snapshot.get('text') != data['dailySummary']:
                snapshot = dict(text=data['dailySummary'], paperUrls=previous_urls)
                data['earlyOverview'] = snapshot
            if snapshot['paperUrls'] != [p['url'] for p in papers]:
                data.pop('dailySummary')
        if removed:
            # Free-text daily overviews cite day-local numbers; after removal even a surviving
            # paper can have a different number. Per-paper annotations and chat history survive.
            data.pop('dailySummary', None)
        if isinstance(data.get('dailyPicks'), dict):
            data['dailyPicks'] = {field: [dict(pick, url=by_id[paper_id(pick)]['url']) for pick in picks
                                 if isinstance(pick, dict) and paper_id(pick) in by_id and
                                 field in by_id[paper_id(pick)].get('categories', [])]
                                 for field, picks in data['dailyPicks'].items() if isinstance(picks, list)}
    counter = Counter(cat for p in papers for cat in p['categories'])
    data.update(date=day, papers=papers, total=len(papers), subjects_counter=dict(counter.most_common()))
    if listing_ids is not None:
        data['listingScope'] = 'new-submissions'
        data['listingIds'] = sorted(set(listing_ids))
    body = [f'# arXiv astro-ph 最新论文汇总 ({day})', '', f'**生成时间:** {datetime.now():%Y-%m-%d %H:%M:%S}', '', '## 数据统计', f'- **今日文章总数:** {len(papers)} 篇', '- **子领域数量分布:**']
    body.extend(f'  - `{cat}`: {n} 篇' for cat, n in counter.most_common())
    body.extend(['', '## 论文详细信息', ''])
    for i, p in enumerate(papers, 1):
        body.extend([f"### {i}. {p['title']}", f"- **作者:** {', '.join(p['authors'])}", f"- **分类:** {', '.join(p['categories'])}", f"- **链接:** {p['url']}", f"- **摘要:** {p['summary']}", ''])
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()
    old_md = md.read_bytes() if md.exists() else None
    with staged(md, '\n'.join(body).encode()) as next_md, staged(path, encoded) as next_json:
        backup(path, raw)
        backup(md, old_md)
        if (path.read_bytes() if path.exists() else None) != raw or (md.read_bytes() if md.exists() else None) != old_md:
            raise RuntimeError('抓取期间文件被其他程序修改，本次未覆盖，请重试')
        os.replace(next_md, md)
        os.replace(next_json, path)
    print(f'{day}：已保存 {len(papers)} 篇至 {path}')
    return complete(data, day)


if __name__ == '__main__':
    day = sys.argv[1]
    try:
        data, _ = read_existing(day)
        ok = has_new_roster(data) if '--has-list' in sys.argv[2:] else complete(data, day)
    except (OSError, ValueError, TypeError, AttributeError):
        ok = False
    sys.exit(0 if ok else 1)
