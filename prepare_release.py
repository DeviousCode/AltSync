import os,json
from pathlib import Path
from host_endpoint import validate_origin
p=Path('build-config/service.json');p.parent.mkdir(exist_ok=True)
origin=validate_origin(os.environ.get('ALTSYNC_PUBLIC_URL') or 'https://altsync.nametaken.net')
p.write_text(json.dumps({'origin':origin}),encoding='utf-8')
print('Building for '+origin)
