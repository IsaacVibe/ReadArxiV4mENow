import urllib.request
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
import collections
import datetime
import os
import time
from daily_archive import merge_save, read_existing, complete
from automation.sync_latest import main as sync_latest
import email.utils
import ssl
import argparse
from typing import Optional

def parse_cli_date_yyyymmdd(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    t = s.strip()
    if not t.isdigit() or len(t) != 8:
        return None
    try:
        return datetime.datetime.strptime(t, '%Y%m%d').strftime('%Y-%m-%d')
    except Exception:
        return None


def resolve_ca_bundle_path(cli_ca_bundle: Optional[str]) -> Optional[str]:
    if cli_ca_bundle:
        return cli_ca_bundle
    env_path = os.environ.get('RAVEN_SSL_CA_BUNDLE') or os.environ.get('SSL_CERT_FILE')
    if env_path:
        return env_path
    try:
        import certifi
        return certifi.where()
    except Exception:
        return None


def create_ssl_context(ca_bundle_path: Optional[str], insecure: bool) -> ssl.SSLContext:
    if insecure:
        return ssl._create_unverified_context()
    if ca_bundle_path:
        return ssl.create_default_context(cafile=ca_bundle_path)
    return ssl.create_default_context()


def build_https_opener(ca_bundle_path: Optional[str], insecure: bool):
    ctx = create_ssl_context(ca_bundle_path, insecure)
    return urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))


def fetch_latest_arxiv(opener):
    # 使用 arXiv RSS 获取最新的 astro-ph 每日更新论文
    url = 'https://rss.arxiv.org/rss/astro-ph'
    print(f"Fetching daily updates from arXiv RSS...")
    
    headers = {
        'User-Agent': 'DailyArxivBot/1.0 (Python/urllib)'
    }
    req = urllib.request.Request(url, headers=headers)
    
    max_retries = 3
    xml_data = None
    
    for attempt in range(max_retries):
        try:
            with opener.open(req, timeout=20) as response:
                xml_data = response.read()
            break
        except HTTPError as e:
            if e.code == 429:
                wait_time = (attempt + 1) * 3
                print(f"HTTP Error 429: Too Many Requests. Retrying in {wait_time} seconds (attempt {attempt+1}/{max_retries})...")
                time.sleep(wait_time)
            else:
                print(f"HTTP Error fetching data: {e}")
                return [], collections.Counter(), None
        except Exception as e:
            print(f"Error fetching data: {e}")
            return [], collections.Counter(), None
            
    if xml_data is None:
        print("Max retries exceeded. Failed to fetch data.")
        return [], collections.Counter(), None

    root = ET.fromstring(xml_data)
    channel = root.find('channel')
    
    # 提取发布日期
    pub_date_str = channel.find('pubDate').text
    parsed_tuple = email.utils.parsedate_tz(pub_date_str)
    if parsed_tuple:
        latest_date = datetime.datetime(*parsed_tuple[:6]).strftime('%Y-%m-%d')
    else:
        raise ValueError('RSS 缺少有效公告日期，未保存')
    
    papers = []
    subjects_counter = collections.Counter()
    
    for item in channel.findall('item'):
        # 过滤掉 replace 更新，只保留新发布 (new) 和跨领域发布 (cross) 的文章
        announce_type_elem = item.find('{http://arxiv.org/schemas/atom}announce_type')
        announce_type = announce_type_elem.text if announce_type_elem is not None else ''
        if announce_type not in ('new', 'cross'):
            continue
            
        title = item.find('title').text.replace('\n', ' ').strip()
        id_url = item.find('link').text.strip()
        
        # 提取摘要，移除 arXiv RSS 默认的前缀
        desc = item.find('description').text or ''
        summary = desc.split('Abstract:', 1)[-1].strip().replace('\n', ' ')
        
        # 提取作者
        creator_elem = item.find('{http://purl.org/dc/elements/1.1/}creator')
        if creator_elem is not None and creator_elem.text:
            # RSS 中的作者通常是逗号分隔的字符串，并且带有机构信息，例如: "Author Name (Institution)"
            authors = [a.strip() for a in creator_elem.text.split(',')]
        else:
            authors = []
            
        # 提取分类
        cats = [c.text for c in item.findall('category') if c.text and c.text.startswith('astro-ph')]
        
        for cat in cats:
            subjects_counter[cat] += 1
            
        papers.append({
            'title': title,
            'authors': authors,
            'summary': summary,
            'categories': cats,
            'url': id_url
        })
        
    return papers, subjects_counter, latest_date

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', type=str, default=None, help='YYYYMMDD, e.g. 20260429')
    ap.add_argument('--rss-day', help='只接收指定公告日期的 RSS（YYYY-MM-DD）')
    ap.add_argument('--ca-bundle', type=str, default=None)
    ap.add_argument('--insecure', action='store_true')
    args = ap.parse_args()

    ca_bundle = resolve_ca_bundle_path(args.ca_bundle)
    opener = build_https_opener(ca_bundle, args.insecure)

    target_date = parse_cli_date_yyyymmdd(args.date)
    if args.date and not target_date:
        raise SystemExit("Invalid --date. Expected YYYYMMDD, e.g. 20260429")

    if target_date:
        from fetch_arxiv_list import sync_from_list
        verified = sync_from_list(
            target_date=target_date,
            max_papers=None,
            delay_base_s=1.2,
            delay_jitter_s=0.8,
            max_retries=6,
            timeout=30,
            cache_dir='.cache_raven_arxiv',
            use_cache=True,
            resume=True,
            ca_bundle=ca_bundle,
            insecure=args.insecure,
        )
    else:
        papers, counter, latest_date = fetch_latest_arxiv(opener)
        if args.rss_day and latest_date and (args.rss_day != latest_date or not papers):
            print(f'RSS 最近日期 {latest_date}，目标 {args.rss_day} 尚无论文')
            raise SystemExit(3)
        if not papers:
            raise SystemExit('RSS 尚无指定日期的论文')
        if complete(read_existing(latest_date)[0], latest_date):
            raise SystemExit(0)
        merge_save(latest_date, papers)
        print('RSS 数据可供阅读；下次启动将与 arXiv 周列表核对。')
    sync_latest()
    if target_date and not verified:
        raise SystemExit('部分结果已保存，仍待复查')
