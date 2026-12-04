"""Select an archive directory; optionally move legacy data without overwriting it."""
import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from daily_archive import staged


def layout(project):
    daily = re.compile(r'RAVEN_(\d{8})\.json$'); md = re.compile(r'astroph_(\d{4})-(\d{2})-\d{2}\.md$')
    public = project/'public'
    for folder in (project, public, *sorted((public/'archive').glob('[0-9]'*6))):
        for p in sorted(folder.iterdir()) if folder.is_dir() else []:
            if p.is_symlink() or not p.is_file(): continue
            if m := daily.fullmatch(p.name): yield p, Path(m[1][:6])/p.name
            elif m := md.fullmatch(p.name): yield p, Path(m[1]+m[2])/p.name
            elif p.name == 'latest_arxiv_astro_ph.md':
                m = re.search(r'\d{4}-\d{2}-\d{2}',p.read_text().splitlines()[0]); day=date.fromisoformat(m[0]).isoformat()
                yield p, Path(day[:7].replace('-',''))/f'astroph_{day}.md'
            elif p.name == 'papers.json' or re.fullmatch(r'RAVEN_IDS_[\w-]+\.json',p.name):
                day = date.fromisoformat(json.loads(p.read_bytes())['date']); yield p, Path(day.strftime('%Y%m'))/p.name
    # Preserve older build copies too; they may predate unsaved-on-export changes.
    dist = project/'dist'
    if dist.is_dir():
        for p in dist.rglob('*'):
            if not p.is_file() or p.is_symlink(): continue
            if m := daily.fullmatch(p.name): yield p, Path(m[1][:6])/p.name
            elif m := md.fullmatch(p.name): yield p, Path(m[1]+m[2])/p.name
            elif p.name == 'papers.json' or re.fullmatch(r'RAVEN_IDS_[\w-]+\.json',p.name):
                day=date.fromisoformat(json.loads(p.read_bytes())['date']); yield p,Path(day.strftime('%Y%m'))/p.name
    for d in (public,dist):
        index=d/'latest.json'
        if index.is_file():
            ref=json.loads(index.read_bytes()).get('latest_file','')
            m=re.search(r'(\d{6})\d{2}',ref)
            if m: yield index,Path(m[1])/'recovery'/f'{d.name}-latest.json'
    for p in sorted((project/'reports').glob('*/*.md')):
        if not p.parent.is_symlink() and not p.is_symlink():
            day=date.fromisoformat(p.parent.name); yield p, Path(day.strftime('%Y%m'))/'reports'/day.isoformat()/p.name
    for p in sorted((project/'.raven-reports').glob('*/*')):
        if p.is_file() and p.name != 'lock':
            day=date.fromisoformat(p.parent.name); yield p, Path(day.strftime('%Y%m'))/'.raven-reports'/day.isoformat()/p.name
    for p in sorted((project/'logs/archive-recovery').glob('*.bak')):
        m=re.search(r'(\d{4})-?(\d{2})-?\d{2}',p.name)
        if m: yield p,Path(m[1]+m[2])/'recovery'/p.name
    for p in sorted((project/'.cache_raven_arxiv').glob('resume_????????.json')):
        yield p,Path(p.name[7:13])/'.cache'/p.name


def move_data(project, root):
    root = root.resolve()
    pairs = list(layout(project)); checked=[]; alternatives=[]
    for src, rel in pairs:
        data=src.read_bytes(); sha=hashlib.sha256(data).hexdigest(); dest=root/rel
        if dest.is_file() and dest.read_bytes()!=data:
            dest=dest.parent/'imports'/f'{dest.stem}-{sha[:16]}{dest.suffix}'; alternatives.append(dest.relative_to(root))
        if root not in dest.resolve().parents: raise ValueError('存档中存在指向其他目录的链接')
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists():
            # Publish a fully written file without replacing a concurrent writer's copy.
            with staged(dest,data) as tmp: os.link(tmp,dest)
        if hashlib.sha256(dest.read_bytes()).hexdigest()!=sha: raise ValueError(f'目标不同，保留原件：{src.name}')
        checked.append((src,dest,sha))
    for src,dest,sha in checked:
        if not all(hashlib.sha256(p.read_bytes()).hexdigest()==sha for p in (src,dest)):
            raise ValueError(f'文件在迁移中发生变化，保留原件：{src.name}')
        src.unlink()
    # Compatibility for consumers that already read project/reports/YYYY-MM-DD.
    for folder in (project/'reports').glob('????-??-??'):
        target=root/folder.name[:7].replace('-','')/'reports'/folder.name
        if folder.is_dir() and not folder.is_symlink() and not any(folder.iterdir()) and target.is_dir():
            folder.rmdir(); folder.symlink_to(target,target_is_directory=True)
    for alt in alternatives: print('已保留不同版本（未覆盖现有文件）：',alt)
    return len(checked)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('directory',nargs='?');p.add_argument('--migrate',action='store_true');a=p.parse_args()
    project=Path(__file__).resolve().parent; default=Path.home()/'RAVEN Papers'; config=project/'.raven-archive'
    selection=a.directory if a.directory is not None else input(f'论文和阅读记录保存在哪里？[回车：{default}] ').strip() or str(default)
    root=Path(selection).expanduser().resolve()
    if project==root or project in root.parents or root in project.parents: raise SystemExit('请选择项目目录以外的专用存档文件夹。')
    root.mkdir(parents=True,exist_ok=True)
    migrate = a.migrate
    if not migrate and sys.stdin.isatty() and next(layout(project), None) is not None:
        migrate = input("发现本机旧归档。校验并迁入所选目录？[Y/n] ").strip().lower() not in ("n", "no")
    if migrate:
        count=move_data(project,root); print(f'已逐文件验证并迁移 {count} 个文件。')
    with staged(config,(str(root)+'\n').encode()) as tmp: os.replace(tmp,config)
    print('存档目录：',root)


if __name__=='__main__': main()
