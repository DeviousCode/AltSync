"""Hidden operator prompt; secrets go to the production Worker through stdin only."""
import getpass
import json
from pathlib import Path
import secrets
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    config=ROOT/'cloudflare/wrangler.production.local.jsonc'
    if not config.exists():raise SystemExit('Production configuration has not been prepared.')
    settings=json.loads(config.read_text(encoding='utf-8'))
    if settings.get('name')!='altsync':raise SystemExit('Refusing to configure any other Worker.')
    token=getpass.getpass('AltSync Discord bot token (hidden): ').strip()
    secret=getpass.getpass('AltSync Discord OAuth client secret (hidden): ').strip()
    if not token or not secret:raise SystemExit('Both credentials are required; nothing uploaded.')
    payload={'DISCORD_BOT_TOKEN':token,'DISCORD_CLIENT_SECRET':secret,'INTERNAL_SECRET':secrets.token_urlsafe(48)}
    wrangler=ROOT/'cloudflare/node_modules/wrangler/bin/wrangler.js'
    result=subprocess.run(['node',str(wrangler),'secret','bulk','--config',str(config)],
        input=json.dumps(payload),capture_output=True,text=True,encoding='utf-8',errors='replace',cwd=ROOT/'cloudflare')
    if result.returncode:raise SystemExit('Secret upload failed. Values and raw diagnostics were not logged.')
    print('Configured three secrets for altsync. No secret files or local bot store were written.')


if __name__=='__main__':main()
