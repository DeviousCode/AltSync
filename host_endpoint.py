"""A release contains only the public service origin, never credentials."""
import json,os
from urllib.parse import urlsplit
from pathlib import Path

def validate_origin(value):
    value=value.strip().rstrip('/')
    if value=='http://127.0.0.1:8765':return value
    u=urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.path or u.query or u.fragment:
        raise ValueError('AltSync host must be an HTTPS origin (or the local test service).')
    return value

def load_origin(root):
    if os.environ.get('ALTSYNC_SERVICE_ORIGIN'):
        return validate_origin(os.environ['ALTSYNC_SERVICE_ORIGIN'])
    return validate_origin(json.loads((Path(root)/'service.json').read_text(encoding='utf-8'))['origin'])
