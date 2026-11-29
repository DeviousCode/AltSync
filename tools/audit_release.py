"""Audit Git-selected source and an optional player bundle without printing secrets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
FORBIDDEN={'accounts.json','profiles.json','settings.json','host.dat','credentials.dat',
           'pending-revocations.dat','wrangler.local.jsonc','wrangler.production.local.jsonc'}
PATTERNS=(re.compile(rb'[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{20,}'),
          re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'))
TEXT={'.py','.ts','.json','.jsonc','.sql','.md','.txt','.bat','.yml','.yaml','.iss','.manifest'}


def source_paths():
    result=subprocess.run(['git','ls-files','-z','--cached'],cwd=ROOT,capture_output=True,check=True)
    paths={Path(os.fsdecode(p)) for p in result.stdout.split(b'\0') if p}
    paths.update(p.relative_to(ROOT) for p in (ROOT/'THIRD_PARTY_LICENSES').glob('*') if p.is_file())
    if not paths:raise RuntimeError('No tracked/staged source files; review and stage the intended source first')
    return sorted(paths)


def audit_source(check_local_secrets=False):
    needles=[]
    if check_local_secrets and os.name=='nt':
        sys.path.insert(0,str(ROOT))
        from secure_store import read
        host=read('host.dat')
        needles=[value.encode() for key,value in host.items() if key in ('token','secret') and isinstance(value,str) and value]
    paths=source_paths()
    for relative in paths:
        path=ROOT/relative
        if not path.resolve().is_relative_to(ROOT):raise RuntimeError('Source path leaves the workspace')
        if any(part in {'.git','node_modules','.wrangler','build','dist','release','__pycache__'} or part.startswith('.venv') for part in relative.parts):
            raise RuntimeError('Excluded generated/private directory selected: '+str(relative))
        if path.name in FORBIDDEN or path.suffix in ('.dat','.log') or (path.name.startswith('.env') and path.name!='.env.example'):
            raise RuntimeError('Private runtime/configuration file selected: '+str(relative))
        if path.suffix in TEXT:
            data=path.read_bytes()
            if any(pattern.search(data) for pattern in PATTERNS) or any(value in data for value in needles):
                raise RuntimeError('Possible credential material in '+str(relative)+' (value redacted)')
    for required in ('LICENSE','companion.py','dashboard.py','cloudflare/src/index.ts','installer/AltSync.iss','assets/ui/header-horde.png'):
        if Path(required) not in paths:raise RuntimeError('Missing required corresponding source: '+required)
    print('Source audit passed:',len(paths),'files; no forbidden paths or detected credentials.')
    return paths


def audit_bundle(folder):
    folder=folder.resolve()
    if not (folder/'AltSync.exe').is_file():raise RuntimeError('Player executable missing')
    config=json.loads((folder/'_internal/service.json').read_text())
    if set(config)!={'origin'}:raise RuntimeError('Player service config contains unexpected fields')
    for required in ('altsync.ico','addon/AltSync/AltSync.lua','assets/ui/header-horde.png'):
        if not (folder/'_internal'/required).is_file():raise RuntimeError('Player asset missing: '+required)
    for path in folder.rglob('*'):
        if not path.is_file():continue
        if path.name in FORBIDDEN or path.name in ('bot.py','account_store.py','oauth_local.py') or path.suffix in ('.dat','.log'):
            raise RuntimeError('Backend/private file in player bundle: '+str(path.relative_to(folder)))
    from PyInstaller.archive.readers import CArchiveReader
    archive=CArchiveReader(str(folder/'AltSync.exe'))
    pyz=archive.open_embedded_archive('PYZ.pyz')
    for module in ('bot','account_store','oauth_local','discord','aiohttp','lupa'):
        if module in pyz.toc:raise RuntimeError('Backend-only module in player executable: '+module)
    print('Player bundle audit passed; public origin:',config['origin'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--check-local-secrets',action='store_true')
    args=p.parse_args();audit_source(args.check_local_secrets)
    if args.bundle:audit_bundle(args.bundle)


if __name__=='__main__':main()
