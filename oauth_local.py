"""Local confidential OAuth flow. Discord access token stays on host and is discarded after discovery."""
import secrets,time,hashlib,urllib.parse
from aiohttp import web,ClientSession,ClientTimeout
CLIENT_ID='1576505764334411826'
REDIRECT='http://127.0.0.1:8765/oauth/callback'
API='https://discord.com/api/v10'

class OAuth:
    def __init__(self,secret,discover,activate,revoke,redirect=REDIRECT):
        self.redirect=redirect;self.secret=secret;self.discover=discover;self.activate=activate;self.revoke=revoke;self.pending={}
    def routes(self):return [web.post('/oauth/start',self.start),web.get('/oauth/callback',self.callback),web.post('/oauth/poll',self.poll),web.post('/oauth/select',self.select),web.post('/oauth/revoke',self.disconnect)]
    def get(self,state,claim=None):
        if not isinstance(state,str):return None
        p=self.pending.get(state)
        if not p or p['expiry']<time.monotonic():return None
        if claim is not None and (not isinstance(claim,str) or not secrets.compare_digest(claim,p['claim'])):return None
        return p
    async def start(self,request):
        if not self.secret:return web.json_response({'error':'Host OAuth client secret not configured'},status=503)
        self.pending={k:v for k,v in self.pending.items() if v['expiry']>time.monotonic()}
        if len(self.pending)>=20:return web.json_response({'error':'Too many requests'},status=429)
        state=secrets.token_urlsafe(32);claim=secrets.token_urlsafe(32)
        self.pending[state]={'claim':claim,'expiry':time.monotonic()+300,'status':'pending'}
        url='https://discord.com/oauth2/authorize?'+urllib.parse.urlencode(dict(client_id=CLIENT_ID,response_type='code',redirect_uri=self.redirect,scope='identify guilds',state=state))
        return web.json_response(dict(state=state,claim=claim,url=url))
    async def callback(self,request):
        p=self.get(request.query.get('state'))
        if not p or p['status']!='pending':return web.Response(text='Invalid or expired AltSync authorization. Return to the app.',status=400)
        p['status']='exchanging'
        try:
            if not request.query.get('code'):raise RuntimeError('Authorization declined')
            async with ClientSession(timeout=ClientTimeout(total=20)) as s:
                async with s.post(API+'/oauth2/token',data=dict(client_id=CLIENT_ID,client_secret=self.secret,grant_type='authorization_code',code=request.query['code'],redirect_uri=self.redirect)) as r:
                    r.raise_for_status();token=(await r.json())['access_token']
                headers={'Authorization':'Bearer '+token}
                async with s.get(API+'/users/@me',headers=headers) as r:r.raise_for_status();user=await r.json()
                async with s.get(API+'/users/@me/guilds',headers=headers,params={'limit':200}) as r:r.raise_for_status();guilds=await r.json()
            p['user']=str(user['id']);p['display']=user.get('global_name') or user['username'];p['servers']=await self.discover(p['user'],{str(g['id']) for g in guilds});p['status']='ready'
        except Exception:
            p['status']='failed';return web.Response(text='Authorization could not be completed. Return to AltSync and retry.',status=400)
        return web.Response(text='AltSync authorization complete. You may close this tab and return to the app.',headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})
    async def poll(self,request):
        d=await request.json();p=self.get(d.get('state'),d.get('claim',''))
        if not p:return web.json_response({'error':'Expired authorization'},status=404)
        return web.json_response({k:p[k] for k in ('status','display','servers') if k in p})
    async def select(self,request):
        d=await request.json();state=d.get('state');p=self.get(state,d.get('claim',''))
        if not p or p['status']!='ready':return web.json_response({'error':'Authorization unavailable'},status=403)
        p['status']='activating'
        try:result=await self.activate(p['user'],p['display'])
        except Exception:p['status']='ready';return web.json_response({'error':'Could not activate account'},status=503)
        self.pending.pop(state,None);return web.json_response(result)
    async def disconnect(self,request):
        auth=request.headers.get('Authorization','')
        if not auth.startswith('Bearer ') or not await self.revoke(auth[7:]):return web.json_response({'error':'Unauthorized'},status=401)
        return web.json_response({'ok':True})
