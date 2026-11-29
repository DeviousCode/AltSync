"""Short Workers tail capture that emits timing fields only, never request URLs.
OAuth codes, bearer tokens, headers and bodies are not printed or persisted.
"""
import json
import argparse
import os
import queue
import subprocess
import threading
import time
from urllib.parse import urlsplit
from pathlib import Path
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--seconds',type=int,default=60)
parser.add_argument('--output',type=Path)
parser.add_argument('--config',type=Path)
args=parser.parse_args()
if not 1<=args.seconds<=600:parser.error('Duration must be 1–600 seconds')
wrangler=Path(os.environ.get('ALTSYNC_WRANGLER_JS') or root/'cloudflare'/'node_modules'/'wrangler'/'bin'/'wrangler.js')
config=args.config or (root/'cloudflare'/'wrangler.local.jsonc' if (root/'cloudflare'/'wrangler.local.jsonc').exists() else root/'cloudflare'/'wrangler.jsonc')
if not wrangler.exists():raise SystemExit('Run npm ci in cloudflare first, or set ALTSYNC_WRANGLER_JS.')
process=subprocess.Popen(['node',str(wrangler),'tail','--config',str(config),'--format','json'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',errors='replace')
events=queue.Queue()
def read():
    buffer=''
    for line in process.stdout:
        if not buffer and not line.lstrip().startswith('{'):continue
        buffer+=line
        if len(buffer)>1000000:buffer='';continue
        try:row=json.loads(buffer)
        except ValueError:continue
        buffer='';events.put(row)
threading.Thread(target=read,daemon=True).start()
deadline=time.monotonic()+args.seconds;metrics=[]
print(f'Measuring test Worker for {args.seconds} seconds; request details redacted.',flush=True)
try:
    while time.monotonic()<deadline:
        try:event=events.get(timeout=1)
        except queue.Empty:continue
        summary={k:event.get(k) for k in ('outcome','cpuTime','wallTime')}
        request=(event.get('event') or {}).get('request') or {}
        path=urlsplit(request.get('url','')).path
        summary['route']=path if path in ('/health','/state','/session','/account','/account/server','/oauth/start','/oauth/poll','/oauth/select','/oauth/callback','/internal/reconcile') else 'scheduled-or-other'
        summary['exceptions']=[x.get('name','Error') for x in event.get('exceptions',[])]
        summary['diagnostics']=[x.get('message') for x in event.get('logs',[]) if any('diagnostic' in str(m) for m in x.get('message',[]))]
        metrics.append(summary);print(json.dumps(summary),flush=True)
finally:
    process.terminate()
    try:process.wait(timeout=5)
    except subprocess.TimeoutExpired:process.kill()
print('Measured invocations:',len(metrics))
if args.output:
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({'scope':'Sampled deployed staging invocations, not complete traffic coverage','seconds':args.seconds,'metrics':metrics},indent=2),encoding='utf-8')
