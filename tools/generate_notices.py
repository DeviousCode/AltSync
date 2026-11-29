"""Collect installed dependency license texts for the Windows player bundle."""
import importlib.metadata as metadata
import json
from pathlib import Path
import sys
import ssl

ROOT=Path(__file__).resolve().parents[1]
PACKAGES=('Pillow','mss','psutil','pystray','six','pyinstaller')


def main():
    out=ROOT/'THIRD_PARTY_LICENSES';out.mkdir(exist_ok=True)
    inventory=[]
    for name in PACKAGES:
        dist=metadata.distribution(name);version=dist.version;copied=[]
        for entry in dist.files or []:
            if '.dist-info/' not in str(entry):continue
            if not any(s in entry.name.lower() for s in ('license','copying','notice')):continue
            source=Path(dist.locate_file(entry))
            if not source.is_file():continue
            target=out/(name+'-'+version+'-'+entry.name+'.txt')
            target.write_bytes(source.read_bytes());copied.append(target.name)
        if not copied:raise RuntimeError('No installed license text found for '+name)
        license_name=dist.metadata.get('License-Expression') or (dist.metadata.get('License') or 'See license text').splitlines()[0]
        inventory.append({'name':name,'version':version,'license':license_name,
                          'source':'https://pypi.org/project/'+name+'/'+version+'/#files','texts':copied})
    python_license=Path(sys.base_prefix)/'LICENSE.txt'
    if not python_license.exists():raise RuntimeError('Python distribution license not found')
    (out/'Python-LICENSE.txt').write_bytes(python_license.read_bytes())
    for component in ('tcl8.6','tk8.6'):
        source=Path(sys.base_prefix)/'tcl'/component/'license.terms'
        if source.exists():(out/(component+'-license.terms')).write_bytes(source.read_bytes())
    (out/'DEPENDENCIES.json').write_text(json.dumps({'python':sys.version.split()[0],'openssl':ssl.OPENSSL_VERSION,'packages':inventory},indent=2),encoding='utf-8')
    print('Collected license texts for',len(inventory),'packages and the Python/Tk runtime.')


if __name__=='__main__':main()
