"""SushiCode AltSync 0.7.0 host."""
import asyncio, getpass, hashlib, json, logging, os, secrets, time
from pathlib import Path
from account_store import Accounts
from urllib.parse import urlsplit
import discord
from discord import app_commands
from aiohttp import web
from core import new_profile, migrate, observe, desired
from oauth_local import OAuth
from secure_store import read as read_secure, write as write_secure
ROOT=Path(__file__).resolve().parent
STATE=Path(os.environ.get('ALTSYNC_HOST_STATE_DIR',str(ROOT)))/'profiles.json'
accounts=Accounts(STATE.parent/'accounts.json')
logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger('AltSync')
profiles=json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
lock=asyncio.Lock(); registrations=set(); heartbeats={}
TTL=75
RETRY_INTERVAL=30
next_retry={}
retry_count={}
APPROVED_IDS=set()
APPROVED_NAMES=set()
HOST_CONFIG={}
TEST_MODE=os.environ.get("ALTSYNC_TEST_MODE")=="1"

def key(m):return f'{m.guild.id}:{m.id}'
def save():
    STATE.parent.mkdir(parents=True,exist_ok=True)
    tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(profiles,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(STATE)
def token_hash(token):return hashlib.sha256(token.encode()).hexdigest()
def issue(m):
    if m.guild.id not in APPROVED_IDS:return 'This server is not approved by the AltSync host.'
    me=m.guild.me
    if me is None:return 'Bot membership unavailable.'
    if not me.guild_permissions.manage_nicknames:return 'AltSync is missing Manage Nicknames.'
    if m.id==m.guild.owner_id:return 'Discord does not allow bots to rename the server owner. Assisted sync is not yet implemented.'
    if m.bot or me.top_role<=m.top_role:return 'AltSync must be above your highest role and target a human member.'

def profile(m):
    k=key(m)
    if k not in profiles: profiles[k]=new_profile(m.nick)
    return migrate(profiles[k],m.nick)

intents=discord.Intents.none();intents.guilds=True;intents.voice_states=True
client=discord.Client(intents=intents);tree=app_commands.CommandTree(client)
group=app_commands.Group(name='altsync',description='SushiCode AltSync nickname preferences and diagnostics')

async def fresh(m):return await m.guild.fetch_member(m.id)
async def locate(k):
    gid,uid=map(int,k.split(':'));g=client.get_guild(gid)
    if g is None or g.unavailable:return None
    try:return await g.fetch_member(uid)
    except discord.HTTPException as e:log.warning('Member lookup failed: HTTP %s',e.status);return None

def voice(m):return bool(m.voice and m.voice.channel)

async def apply(m,p,transition=None,explicit=False,already_fresh=False):
    # Always reconcile with authoritative nickname, not a stale gateway member.
    try:
        if not already_fresh:m=await fresh(m)
        current_voice=voice(m) if transition is None else transition
        # No live name can survive a lost lease or a new voice session.
        if p.get('source')=='live' and time.monotonic()-heartbeats.get(key(m),-1e9)>TTL:p['character']=''
        migrate(p,m.nick)
        observe(p,m.nick,current_voice and transition is not True)
        if transition is not None or not current_voice or explicit:p['suppressed']=False
        problem=issue(m)
        if problem:save();return problem
        target=desired(p,m.nick,m.global_name or m.name,current_voice)
        if target!=m.nick:
            # Persist intent only after Discord confirms the write.
            await m.edit(nick=target,reason='AltSync: opted-in nickname synchronization')
            p['owns_nick']=target!=p['baseline'];p['generated']=target if p['owns_nick'] else None
        elif p['owns_nick'] and target==p['baseline']:
            p.update(owns_nick=False,generated=None)
        save()
        return 'Nickname: '+(target or m.global_name or m.name)
    except discord.HTTPException as e:
        save();log.warning('Nickname operation failed: HTTP %s',e.status)
        return 'Discord nickname operation failed; check permissions and retry.'

async def member_for(i):
    if not isinstance(i.user,discord.Member):
        await i.response.send_message('Use this command in a server where AltSync is installed.',ephemeral=True);return None
    return i.user

@group.command(name='check',description='Check nickname permissions')
async def check(i:discord.Interaction):
    m=await member_for(i)
    if m:await i.response.send_message(issue(m) or 'Permissions and role hierarchy are ready.',ephemeral=True)

async def change(i,updates,create=False,explicit=False):
    m=await member_for(i)
    if m is None:return
    await i.response.defer(ephemeral=True)
    async with lock:
        try:m=await fresh(m)
        except discord.HTTPException:return await i.followup.send('Could not retrieve your current nickname.',ephemeral=True)
        p=profiles.get(key(m))
        if (problem:=issue(m)):result=problem
        elif p is None and not create:result='Link the companion or run /altsync setup to opt in.'
        else:
            p=profile(m);p.update(updates);save();result=await apply(m,p,explicit=explicit,already_fresh=True)
    await i.followup.send(result,ephemeral=True)

@group.command(name='setup',description='Opt in; optionally set a primary nickname (otherwise auto-detect)')
async def setup(i:discord.Interaction,alias:str=None):
    if alias is not None and not 1<=len(alias.strip())<=32:return await i.response.send_message('Use a nickname of 1–32 characters.',ephemeral=True)
    await change(i,dict(enabled=True,override=alias.strip() if alias else None),create=True,explicit=True)

@group.command(name='primary',description='Optional primary nickname override; omit name to use automatic detection')
async def primary(i:discord.Interaction,name:str=None):
    if name is not None and not 1<=len(name.strip())<=32:return await i.response.send_message('Use 1–32 characters.',ephemeral=True)
    await change(i,dict(override=name.strip() if name else None),explicit=True)

@group.command(name='character',description='Simulate character for development testing')
async def character(i:discord.Interaction,name:str):
    if not TEST_MODE:return await i.response.send_message('Simulation is disabled on this host.',ephemeral=True)
    name=' '.join(name.split())
    if not 1<=len(name)<=100:return await i.response.send_message('Use 1–100 characters.',ephemeral=True)
    await change(i,dict(character=name,source='manual'),create=True)

@group.command(name='format',description='Choose full, first or last character name')
@app_commands.choices(mode=[app_commands.Choice(name='Full name',value='full'),app_commands.Choice(name='First name',value='first'),app_commands.Choice(name='Last name',value='last')])
async def format_name(i:discord.Interaction,mode:app_commands.Choice[str]):await change(i,dict(mode=mode.value),explicit=True)

@group.command(name='scope',description='Choose voice-only or whenever playing')
@app_commands.choices(mode=[app_commands.Choice(name='Voice only',value='voice'),app_commands.Choice(name='Whenever playing',value='always')])
async def scope(i:discord.Interaction,mode:app_commands.Choice[str]):await change(i,dict(scope=mode.value),explicit=True)

@group.command(name='pause',description='Pause synchronization')
async def pause(i:discord.Interaction):await change(i,dict(enabled=False))
@group.command(name='resume',description='Resume synchronization')
async def resume(i:discord.Interaction):await change(i,dict(enabled=True),explicit=True)
@group.command(name='clear',description='Simulate logout')
async def clear(i:discord.Interaction):
    if not TEST_MODE:return await i.response.send_message('Simulation is disabled on this host.',ephemeral=True)
    await change(i,dict(character='',source='manual'))

@group.command(name='unlink',description='Stop synchronization, restore if safe, and revoke companion access')
async def unlink(i:discord.Interaction):
    m=await member_for(i)
    if m is None:return
    await i.response.defer(ephemeral=True)
    async with lock:
        p=profiles.get(key(m))
        if p is None:result='No linked profile.'
        else:
            p['enabled']=False;p.pop('device_hash',None);save()
            result=await apply(m,p)
            if not p['owns_nick']:
                profiles.pop(key(m),None);save();result='Unlinked. Latest manual nickname preserved.'
            else:result+=' Access revoked; profile retained to retry restoration.'
    await i.followup.send(result,ephemeral=True)

@client.event
async def on_voice_state_update(member,before,after):
    if member.guild.id not in APPROVED_IDS or bool(before.channel)==bool(after.channel):return
    async with lock:
        p=profiles.get(key(member))
        if p is None:return
        joined=bool(after.channel)
        retry_count[key(member)]=0
        if p.get('source')=='live':
            # Restore without the companion on leave; require new live evidence on join.
            p['character']='';p['suppressed']=False;heartbeats.pop(key(member),None);save()
            if joined and not p.get('owns_nick'):return
        if not joined and not p.get('owns_nick'):p['suppressed']=False;save();return
        result=await apply(member,p,transition=joined)
        p['retry']=not result.startswith('Nickname:');save();log.info('Voice transition: %s',result)

registration_lock=asyncio.Lock()
async def register(g):
    async with registration_lock:
        if g.id in registrations or g.unavailable or g.id not in APPROVED_IDS:return
        try:tree.copy_global_to(guild=g);await tree.sync(guild=g)
        except discord.HTTPException as e:log.warning('Registration failed: %s HTTP %s',g.name,e.status)
        else:registrations.add(g.id);log.info('Registered commands in %s',g.name)

async def reconcile(g):
    if g.id not in APPROVED_IDS:return
    async with lock:
        for k,p in list(profiles.items()):
            if k.split(':')[0]!=str(g.id):continue
            m=await locate(k)
            if m:log.info('Reconciliation: %s',await apply(m,p,already_fresh=True))

@client.event
async def on_ready():
    # Resolve exact unique names on first host setup; duplicates fail closed.
    if HOST_CONFIG.get('select_servers'):
        HOST_CONFIG['select_servers']=False
        guilds=sorted(client.guilds,key=lambda g:g.name.casefold())
        for i,g in enumerate(guilds,1):print(f'{i}. {g.name}')
        choice=await asyncio.to_thread(input,'Approve server numbers separated by spaces (host only): ')
        try:chosen={guilds[int(i)-1].id for i in choice.split() if 1<=int(i)<=len(guilds)}
        except ValueError:chosen=set()
        if chosen:
            APPROVED_IDS.update(chosen);HOST_CONFIG['approved_ids']=sorted(APPROVED_IDS);write_secure('host.dat',HOST_CONFIG)
        else:log.warning('No servers selected; restart with --configure-servers to retry')
    if not HOST_CONFIG.get('approved_ids'):
        for name in APPROVED_NAMES:
            matches=[g for g in client.guilds if g.name==name]
            if len(matches)==1:APPROVED_IDS.add(matches[0].id)
            else:log.warning('Approved server name missing or ambiguous: %s',name)
        if APPROVED_IDS:
            HOST_CONFIG['approved_ids']=sorted(APPROVED_IDS);write_secure('host.dat',HOST_CONFIG)
    log.info('SushiCode AltSync v0.7.0 online as %s; discovered %s server(s)',client.user,len(client.guilds))
    for g in client.guilds:await register(g);await reconcile(g)
@client.event
async def on_guild_join(guild):log.info('Discovered new server: %s',guild.name);await register(guild)
@client.event
async def on_guild_available(guild):
    if client.is_ready():await register(guild);await reconcile(guild)
@client.event
async def on_guild_remove(guild):registrations.discard(guild.id)

# Account API. Tokens are opaque, per account, never Discord credentials.
def account_id(request):
    auth=request.headers.get('Authorization','')
    return accounts.identify(auth[7:]) if auth.startswith('Bearer ') else None

def deny():return web.json_response({'error':'Reconnect Discord with AltSync 0.7'},status=401)

async def apply_profile(k,p,clear=False):
    if clear:
        p.update(character='',source='live');heartbeats.pop(k,None);retry_count[k]=0
    m=await locate(k)
    result=await apply(m,p,already_fresh=True) if m else 'Member temporarily unavailable.'
    p['retry']=not result.startswith('Nickname:');next_retry[k]=time.monotonic()+RETRY_INTERVAL;save()
    return result

async def state(request):
    data=await request.json();name=data.get('character');realm=data.get('realm','')
    if not isinstance(name,str) or len(name)>100 or not isinstance(realm,str) or len(realm)>100 or any(not c.isprintable() for c in name+realm):return web.json_response({'error':'Invalid character data'},status=400)
    async with lock:
        uid=account_id(request)
        if uid is None:return deny()
        results=[]
        for gid in accounts.rows[uid]['guilds']:
            if int(gid) not in APPROVED_IDS:continue
            k=f'{gid}:{uid}';p=profiles.get(k)
            if p is None:continue
            if name:heartbeats[k]=time.monotonic()
            else:heartbeats.pop(k,None)
            changed=p.get('character')!=name or p.get('source')!='live'
            retry=p.get('retry') and time.monotonic()>=next_retry.get(k,0)
            if changed or retry or (not name and p.get('owns_nick')):
                p.update(character=name,source='live',realm=realm);save()
                results.append(await apply_profile(k,p))
        return web.json_response({'result':'; '.join(results) or 'Heartbeat accepted'})

async def account_view(uid):
    a=accounts.rows[uid];servers=await oauth_discover(uid,{str(g.id) for g in client.guilds})
    for g in servers:
        p=profiles.get(f"{g['id']}:{uid}",{})
        g.update(enabled=g['id'] in a['guilds'],mode=p.get('mode','first'),override=p.get('override') or '',baseline=p.get('baseline'),generated=p.get('generated'))
    return {'display':a['display'],'servers':servers}

async def account_info(request):
    async with lock:
        uid=account_id(request)
        if uid is None:return deny()
        return web.json_response(await account_view(uid))

async def account_server(request):
    d=await request.json();gid=d.get('guild');enabled=d.get('enabled');mode=d.get('mode');alias=d.get('override')
    if not isinstance(gid,str) or not gid.isdigit() or type(enabled) is not bool or mode not in ('first','last','full','adaptive') or not isinstance(alias,str) or len(alias)>32 or any(not c.isprintable() for c in alias):return web.json_response({'error':'Invalid server preference'},status=400)
    async with lock:
        uid=account_id(request)
        if uid is None:return deny()
        a=accounts.rows[uid];k=f'{gid}:{uid}';m=await locate(k)
        if enabled and (not m or issue(m)):return web.json_response({'error':'Server unavailable or role restriction'},status=403)
        if not enabled and gid not in a['guilds']:return web.json_response(await account_view(uid))
        p=profile(m) if m else profiles.get(k)
        if enabled:
            if gid not in a['guilds']:a['guilds'].append(gid)
            p.update(enabled=True,mode=mode,override=alias.strip() or None,source='live',scope='voice')
        else:
            a['guilds'].remove(gid)
            if p:p.update(enabled=False,character='');heartbeats.pop(k,None)
        accounts.save();save()
        if p:await apply_profile(k,p,clear=not enabled)
        return web.json_response(await account_view(uid))

async def expiry():
    while True:
        await asyncio.sleep(5)
        if not client.is_ready():continue
        async with lock:
            for k,p in list(profiles.items()):
                if int(k.split(':')[0]) not in APPROVED_IDS:continue
                if p.get('source')=='live' and (p.get('character') or p.get('owns_nick') or p.get('retry')) and time.monotonic()-heartbeats.get(k,-1e9)>TTL and time.monotonic()>=next_retry.get(k,0):
                    p['character']='';m=await locate(k)
                    result=await apply(m,p,already_fresh=True) if m else 'Member temporarily unavailable.'
                    p['retry']=not result.startswith('Nickname:');retry_count[k]=(retry_count.get(k,0)+1 if p['retry'] else 0);next_retry[k]=time.monotonic()+RETRY_INTERVAL;save();log.info('Companion timeout: %s',result)

async def oauth_discover(uid,gids):
    result=[]
    for g in client.guilds:
        if str(g.id) not in gids or g.id not in APPROVED_IDS:continue
        try:m=await g.fetch_member(int(uid))
        except discord.HTTPException:continue
        result.append(dict(id=str(g.id),name=g.name,problem=issue(m)))
    return result

async def oauth_activate(uid,display):
    async with lock:
        # New authorization invalidates the previous device for this account.
        for k,p in list(profiles.items()):
            if k.split(':')[1]==uid and int(k.split(':')[0]) in APPROVED_IDS:
                p.pop('device_hash',None);await apply_profile(k,p,clear=True)
        token=accounts.issue(uid,display)
        return {'token':token,**await account_view(uid)}

async def oauth_revoke(token):
    async with lock:
        uid=accounts.identify(token)
        if not uid:return False
        guilds=list(accounts.rows[uid]['guilds']);accounts.revoke(uid)
        for gid in guilds:
            k=f'{gid}:{uid}';p=profiles.get(k)
            if p:
                p['enabled']=False;await apply_profile(k,p,clear=True)
        return True

async def main():
    global APPROVED_NAMES,HOST_CONFIG
    token=os.environ.get('ALTSYNC_BOT_TOKEN','').strip()
    stored=read_secure('host.dat')
    token=token or stored.get('token','')
    secret=os.environ.get('ALTSYNC_CLIENT_SECRET','').strip() or stored.get('secret','')
    if not token:token=getpass.getpass('Discord bot token (hidden): ').strip()
    if not token:raise SystemExit('Bot token required.')
    if not secret:secret=getpass.getpass('Discord OAuth client secret (hidden): ').strip()
    if not secret:raise SystemExit('OAuth client secret required.')
    approved=stored.get('approved','')
    APPROVED_NAMES={x.strip() for x in approved.split('|') if x.strip()}
    HOST_CONFIG=dict(token=token,secret=secret,approved=approved,approved_ids=stored.get('approved_ids',[]))
    HOST_CONFIG['select_servers']='--configure-servers' in __import__('sys').argv or not (HOST_CONFIG['approved_ids'] or approved)
    APPROVED_IDS.update(int(x) for x in HOST_CONFIG['approved_ids'])
    write_secure('host.dat',HOST_CONFIG)
    # Live state is never trusted after host restart. Restore until new heartbeat.
    for p in profiles.values():
        p['character']='';p['suppressed']=False;p['scope']='voice'
    save()
    public=os.environ.get('ALTSYNC_PUBLIC_URL','http://127.0.0.1:8765').rstrip('/')
    u=urlsplit(public)
    if public!='http://127.0.0.1:8765' and (u.scheme!='https' or not u.hostname or u.username or u.password or u.path or u.query or u.fragment):raise SystemExit('ALTSYNC_PUBLIC_URL must be an HTTPS origin')
    @web.middleware
    async def local_only(request,handler):
        if request.host not in ('127.0.0.1:8765','localhost:8765',u.netloc):return web.Response(status=403)
        if request.method=='POST' and request.headers.get('Origin'):return web.Response(status=403)
        return await handler(request)
    app=web.Application(client_max_size=4096,middlewares=[local_only]);app.add_routes([web.post('/state',state),web.post('/account',account_info),web.post('/account/server',account_server)])
    async def health(request):return web.json_response({'ready':client.is_ready(),'version':'0.7.0'})
    app.router.add_get('/health',health)
    app.add_routes(OAuth(secret,oauth_discover,oauth_activate,oauth_revoke,public+'/oauth/callback').routes())
    runner=web.AppRunner(app,access_log=None);await runner.setup();await web.TCPSite(runner,'127.0.0.1',8765).start()
    log.info('Local companion API listening on 127.0.0.1:8765')
    task=asyncio.create_task(expiry())
    try:await client.start(token)
    finally:task.cancel();await client.close();await runner.cleanup()

group.remove_command('scope')
tree.add_command(group)
if __name__=='__main__':asyncio.run(main())
