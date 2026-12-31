"""GitHub release updates. Only application files are replaced."""
import hashlib
import json
import re
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

REPO = '44hemuz4/ReznyaBot'
API = f'https://api.github.com/repos/{REPO}/releases/latest'
ROOT_FILES = {'VERSION','START.bat','DIAGNOSTICS.bat','README.md','CHANGELOG.md','CONFIG.md','ARCHITECTURE.md','HANDOFF.md','PROJECT.md','PROGRESS.md','PUBLISHING_SETUP.md'}
DIRS = {'clipbot','scripts','requirements','tests','docs'}

def version(s):
    if not re.fullmatch(r'v?\d+\.\d+\.\d+', s):
        raise ValueError('Неподдерживаемая версия')
    return tuple(map(int,s.lstrip('v').split('.')))

def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'ReznyaBot-Updater','Accept':'application/vnd.github+json'}),timeout=30)

def check(current,stop=None):
    if stop and stop.is_set(): raise InterruptedError("Обновление отменено.")
    with fetch(API) as response:
        release = json.load(response)
    if stop and stop.is_set(): raise InterruptedError('Обновление отменено.')
    tag = release['tag_name']
    if version(tag) <= version(current):
        return None
    name = f'ReznyaBot_Desktop_v{tag.lstrip("v")}.zip'
    assets = {a['name']:a for a in release['assets']}
    for key in (name,name+'.sha256'):
        if assets[key]['browser_download_url'] != f'https://github.com/{REPO}/releases/download/{tag}/{key}':
            raise ValueError('Неожиданный адрес обновления')
    return tag, release.get('body',''), assets[name]['browser_download_url'], assets[name+'.sha256']['browser_download_url']

def download(info, destination, stop=None):
    if stop and stop.is_set(): raise InterruptedError("Обновление отменено.")
    tag, _, url, checksum = info
    with fetch(checksum) as r:
        expected = r.read(4096).decode().split()[0].lower()
    if not re.fullmatch('[a-f0-9]{64}',expected):
        raise ValueError('Некорректная контрольная сумма')
    digest = hashlib.sha256()
    with fetch(url) as r, open(destination,'wb') as out:
        total=0
        while chunk := r.read(1024*1024):
            if stop and stop.is_set(): raise InterruptedError("Обновление отменено.")
            total += len(chunk)
            if total > 200*1024*1024: raise ValueError('Слишком большой архив')
            digest.update(chunk); out.write(chunk)
    if stop and stop.is_set(): raise InterruptedError('Обновление отменено.')
    if digest.hexdigest()!=expected: raise ValueError('Контрольная сумма не совпадает')
    with zipfile.ZipFile(destination) as z:
        if version(z.read('VERSION').decode().strip()) != version(tag): raise ValueError('Версия архива не совпадает')

def apply(root, archive):
    root=Path(root).resolve()
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage=Path(temp)/'stage'; backup=Path(temp)/'backup'; stage.mkdir(); backup.mkdir()
        paths=[]; seen=set(); total=0
        with zipfile.ZipFile(archive) as z:
            for entry in z.infolist():
                name=entry.filename; parts=name.rstrip('/').split('/')
                if any(not p or p in ('.','..') or ':' in p or '\\' in p or p.rstrip(' .')!=p for p in parts): raise ValueError('Опасный путь в архиве')
                if entry.is_dir(): continue
                if not (name in ROOT_FILES or len(parts)>1 and parts[0] in DIRS): continue
                if name.casefold() in seen: raise ValueError('Дублирующийся путь')
                seen.add(name.casefold()); total+=entry.file_size
                if total>500*1024*1024: raise ValueError('Архив слишком большой')
                target=root.joinpath(*parts)
                if not target.resolve().is_relative_to(root) or any(p.is_symlink() for p in [target,*target.parents] if p!=root): raise ValueError('Небезопасный путь установки')
                dest=stage/name; dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open(entry) as src, dest.open('wb') as out: shutil.copyfileobj(src,out)
                paths.append(name)
        if not {'VERSION','clipbot/__init__.py','START.bat'}.issubset(paths): raise ValueError('Неполная сборка')
        changed=[]
        try:
            for name in paths:
                target=root/name; old=backup/name
                if target.exists():
                    old.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(target,old)
                changed.append(name)
                target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(stage/name,target)
        except Exception:
            for name in reversed(changed):
                target=root/name; old=backup/name
                if old.exists(): shutil.copy2(old,target)
                else: target.unlink(missing_ok=True)
            raise
