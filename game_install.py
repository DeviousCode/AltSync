"""Bounded discovery; user always confirms selected client before copying."""
import os,tempfile
from pathlib import Path

def candidates(folder):
    p=Path(folder).expanduser(); out=[]
    try:
        if not (p/'Interface'/'AddOns').is_dir():return out
        for f in p.iterdir():
            if f.is_file() and f.suffix.lower()=='.exe' and ('wow' in f.stem.lower() or 'forever' in f.stem.lower()):out.append(f.resolve())
    except OSError:pass
    return out

def scan():
    import psutil
    found=set()
    for proc in psutil.process_iter(['exe']):
        try:
            exe=proc.info['exe']
            if exe and ('wow' in Path(exe).stem.lower() or 'forever' in Path(exe).stem.lower()):found.update(candidates(Path(exe).parent))
        except (OSError,psutil.Error):pass
    roots=[Path.home()/'Games',Path.home()/'Downloads']
    if os.name=='nt':
        for part in psutil.disk_partitions(all=False):
            if 'fixed' in part.opts.lower() or part.fstype in ('NTFS','ReFS','exFAT'):
                r=Path(part.mountpoint);roots.extend([r/'Games',r/'WoW',r/'World of Warcraft',r/'Forever',r/'Program Files',r/'Program Files (x86)'])
    for root in roots:
        found.update(candidates(root))
        try:
            for child in root.iterdir():
                if child.is_dir() and any(x in child.name.lower() for x in ('wow','warcraft','forever')):
                    found.update(candidates(child))
                    for sub in ('_forever_','_classic_','_retail_'):found.update(candidates(child/sub))
        except OSError:pass
    return sorted(found,key=str)

def install(exe,source,position='TOPLEFT',marker_size=1):
    from positions import POSITIONS, MARKER_SIZES
    if position not in POSITIONS.values():raise ValueError('Invalid marker position')
    if type(marker_size) is not int or marker_size not in MARKER_SIZES.values():raise ValueError('Invalid marker size')
    exe=Path(exe).resolve()
    if exe not in candidates(exe.parent):
        raise ValueError('Select a WoW executable beside Interface/AddOns.')
    source=Path(source)
    names=('AltSync.toc','AltSync.lua')
    # Validate the complete bundle before touching the selected game folder.
    payload={}
    for name in names:
        path=source/name
        try:
            payload[name]=path.read_bytes()
        except OSError as exc:
            raise ValueError(f'Missing or unreadable bundled addon file: {path}\nExtract the complete AltSync package, including addon/AltSync, then retry.') from exc
        if not payload[name]:
            raise ValueError(f'Bundled addon file is empty: {path}\nExtract the complete package and retry.')
    if b'AltSync.lua' not in payload['AltSync.toc'] or b'## Interface: 16001' not in payload['AltSync.toc']:
        raise ValueError('The bundled AltSync manifest is not the expected Forever addon.')
    payload['AltSync.lua']=payload['AltSync.lua'].replace(
        b'local markerPosition="TOPLEFT"', ('local markerPosition="'+position+'"').encode('ascii'))
    payload['AltSync.lua']=payload['AltSync.lua'].replace(
        b'local cellPixels=1', ('local cellPixels='+str(marker_size)).encode('ascii'))
    target=exe.parent/'Interface'/'AddOns'/'AltSync'
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError('Unexpected AltSync folder; repair it manually.')
    for name in names:
        dest=target/name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f'Unexpected addon destination: {dest}')
    target.mkdir(exist_ok=True)
    staged={}
    try:
        for name,data in payload.items():
            with tempfile.NamedTemporaryFile(mode='wb',dir=target,prefix='.'+name+'.',suffix='.tmp',delete=False) as out:
                staged[name]=Path(out.name)
                out.write(data)
        for name in names:
            staged[name].replace(target/name)
        # The original installer could leave an empty .new file after a missing
        # source error. Remove only that known empty regular file, never user data.
        for name in names:
            legacy=target/(name+'.new')
            if not legacy.is_symlink() and legacy.is_file() and legacy.stat().st_size==0:
                legacy.unlink()
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)
    return target
