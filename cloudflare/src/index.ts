// SushiCode AltSync hosted backend. AGPL-3.0-only.
import {APIError,discord,eligibility,voice} from './discord';
import {newProfile,observe,desired,Profile} from './policy';
import {verifyInteraction} from './interactions';
import {retryDelay} from './retry';
interface Env {DB:D1Database;DISCORD_BOT_TOKEN:string;DISCORD_CLIENT_SECRET:string;INTERNAL_SECRET:string;APPLICATION_ID:string;DISCORD_PUBLIC_KEY:string;MODE:string;MAX_GUILDS:string;PUBLIC_ORIGIN?:string;discordLimitChecked?:boolean}
type Account={uid:string;token_hash:string;display:string;guilds:string;generation:number;session:string|null;sequence:number;expires:number;character:string;realm:string;last_state:number;active_count?:number};
type Row={uid:string;gid:string;policy:string;voice:number;retry_at:number;failures:number;pending:string|null;approved?:number;rate_until?:number};
class HTTPError extends Error{constructor(public status:number,message:string){super(message);}}
const now=()=>Math.floor(Date.now()/1000);
const json=(data:unknown,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}});
const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(32)),n=>n.toString(16).padStart(2,'0')).join('');
async function hash(s:string){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),n=>n.toString(16).padStart(2,'0')).join('');}
async function body(r:Request){if(r.headers.has('Origin'))throw new HTTPError(403,'Browser POST not permitted');if(Number(r.headers.get('Content-Length'))>4096)throw new HTTPError(413,'Body too large');const reader=r.body?.getReader();let size=0,parts:Uint8Array[]=[];if(reader)while(true){const x=await reader.read();if(x.done)break;size+=x.value.length;if(size>4096){await reader.cancel();throw new HTTPError(413,'Body too large');}parts.push(x.value);}try{const all=new Uint8Array(size);let i=0;for(const p of parts){all.set(p,i);i+=p.length;}const d=JSON.parse(new TextDecoder().decode(all)||'{}');if(!d||typeof d!=='object'||Array.isArray(d))throw 0;return d;}catch{throw new HTTPError(400,'Invalid JSON');}}
async function account(e:Env,r:Request,activeCount=false){const token=r.headers.get('Authorization')?.match(/^Bearer ([a-f0-9]{64})$/)?.[1];if(!token)throw new HTTPError(401,'Reconnect Discord');const digest=await hash(token);const statement=activeCount?e.DB.prepare('SELECT *, (SELECT count(*) FROM accounts WHERE expires>?) AS active_count FROM accounts WHERE token_hash=?').bind(now(),digest):e.DB.prepare('SELECT * FROM accounts WHERE token_hash=?').bind(digest);const a=await statement.first<Account>();if(!a)throw new HTTPError(401,'Reconnect Discord');return a;}
async function lock<T>(e:Env,uid:string,fn:()=>Promise<T>):Promise<T>{const owner=random();const acquired=await e.DB.prepare('INSERT INTO locks(uid,owner,expires) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET owner=excluded.owner,expires=excluded.expires WHERE locks.expires<? RETURNING owner').bind(uid,owner,now()+180,now()).first<{owner:string}>();if(!acquired)throw new HTTPError(409,'Operation in progress; retry');try{return await fn();}finally{await e.DB.prepare('DELETE FROM locks WHERE uid=? AND owner=?').bind(uid,owner).run();}}
async function fresh(e:Env,a:Account){const f=await e.DB.prepare('SELECT * FROM accounts WHERE uid=? AND token_hash=?').bind(a.uid,a.token_hash).first<Account>();if(!f)throw new HTTPError(401,'Authorization superseded');return f;}
async function limit(e:Env,key:string,max:number,seconds:number){const result=await e.DB.prepare('INSERT INTO throttles(key,count,expires) VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=CASE WHEN expires<? THEN 1 ELSE count+1 END,expires=CASE WHEN expires<? THEN excluded.expires ELSE expires END RETURNING count').bind(key,now()+seconds,now(),now()).first<{count:number}>();if(!result||result.count>max)throw new HTTPError(429,'Rate limited');}
function validText(v:unknown,max=100){return typeof v==='string'&&Array.from(v).length<=max&&!/[\p{Cc}\p{Cs}]/u.test(v);}
async function saveProfile(e:Env,row:Row,p:Profile,inVoice:boolean,pending:string|null=null){await e.DB.prepare('UPDATE profiles SET policy=?,voice=?,retry_at=0,failures=0,pending=? WHERE uid=? AND gid=?').bind(JSON.stringify(p),Number(inVoice),pending,row.uid,row.gid).run();}
function preparedProfile(row:Row,live:Account|null,current:string|null,inVoice:boolean):Profile{
  const p:Profile=JSON.parse(row.policy);
  if(row.pending){const intent=JSON.parse(row.pending);if(current===intent.target){p.generated=current;p.owns_nick=current!==p.baseline;}}
  p.character=live&&live.expires>now()&&JSON.parse(live.guilds).includes(row.gid)?live.character:'';
  const changedVoice=Number(inVoice)!==row.voice;
  observe(p,current,inVoice&&!changedVoice);
  if(changedVoice||!inVoice)p.suppressed=false;
  return p;
}

async function reconcile(e:Env,uid:string,gid:string,lockedAccount?:Account):Promise<string>{
  let row=await e.DB.prepare('SELECT p.*, COALESCE(g.enabled,0) AS approved, (SELECT until_ms FROM discord_limits WHERE key=\'global\') AS rate_until FROM profiles p LEFT JOIN approved_guilds g ON g.id=p.gid WHERE p.uid=? AND p.gid=?').bind(uid,gid).first<Row>();
  if(!row||row.retry_at>now())return 'Retry scheduled';
  try{
    // Full role/owner eligibility is checked on discovery and server opt-in.
    // Each mutation is independently permission-enforced by Discord itself.
    // Avoid re-downloading the entire guild role list on every unchanged poll.
    if(!row.approved)throw new HTTPError(403,'Server is not approved.');
    if(!e.discordLimitChecked){
      if(row.rate_until&&row.rate_until>Date.now())throw new APIError(429,0,Math.ceil((row.rate_until-Date.now())/1000));
      e.discordLimitChecked=true;
    }
    const inVoice=await voice(e,gid,uid);
    let member:any;
    if(lockedAccount&&!row.pending&&!row.failures){
      const stored:Profile=JSON.parse(row.policy),expected=stored.owns_nick?stored.generated:stored.baseline;
      const p=preparedProfile(row,lockedAccount,expected,inVoice);
      const target=desired(p,expected,lockedAccount.display,inVoice);
      if(target!==expected){
        // Persist an intent based on our last known nickname, then make the
        // member read immediately before PATCH. A changed nickname or display
        // falls back to the full observation path; never trust the prediction.
        await saveProfile(e,row,p,inVoice,JSON.stringify({target,generation:lockedAccount.generation}));
        member=await discord(e,`/guilds/${gid}/members/${uid}`);
        if((member.nick??null)===expected&&desired(p,expected,member.user.global_name||member.user.username,inVoice)===target){
          await discord(e,`/guilds/${gid}/members/${uid}`,'PATCH',{nick:target});
          p.owns_nick=target!==p.baseline;p.generated=p.owns_nick?target:null;
          await saveProfile(e,row,p,inVoice);return 'Nickname: '+(target||member.user.global_name||member.user.username);
        }
      }
    }
    member=member||await discord(e,`/guilds/${gid}/members/${uid}`);
    // Fast path: unchanged profiles do not acquire locks or write D1 rows.
    const a=lockedAccount||await e.DB.prepare('SELECT * FROM accounts WHERE uid=?').bind(uid).first<Account>();
    let p:Profile=JSON.parse(row.policy);const raw=member.nick??null;
    p.character=a&&a.expires>now()&&JSON.parse(a.guilds).includes(gid)?a.character:'';
    if(!row.pending&&!row.failures&&p.character===JSON.parse(row.policy).character&&Number(inVoice)===row.voice&&raw===(p.owns_nick?p.generated:p.baseline)&&desired(p,raw,member.user.global_name||member.user.username,inVoice)===raw)return 'Heartbeat accepted';
    const apply=async(live:Account|null,row:Row,member:any)=>{
      const current=member.nick??null,p=preparedProfile(row,live,current,inVoice);
      const target=desired(p,current,member.user.global_name||member.user.username,inVoice);
      if(target===current){if(p.owns_nick&&target===p.baseline){p.owns_nick=false;p.generated=null;}await saveProfile(e,row,p,inVoice);return 'Nickname unchanged';}
      // Persist before external mutation. Current member state is checked again
      // immediately before PATCH; Discord still has no atomic compare-and-swap.
      const intent=JSON.stringify({target,generation:live?.generation??0});
      await saveProfile(e,row,p,inVoice,intent);
      const recheck=await discord(e,`/guilds/${gid}/members/${uid}`);
      if((recheck.nick??null)!==current){observe(p,recheck.nick??null,inVoice);await saveProfile(e,row,p,inVoice);return 'Manual nickname preserved';}
      await discord(e,`/guilds/${gid}/members/${uid}`,'PATCH',{nick:target});
      p.owns_nick=target!==p.baseline;p.generated=p.owns_nick?target:null;
      await saveProfile(e,row,p,inVoice);return 'Nickname: '+(target||member.user.global_name||member.user.username);
    };
    // A character transition already holds this account's mutation lock. Reuse
    // its authenticated state and the member read made under that same lock.
    // Scheduled reconciliation still acquires a lock and refreshes its reads.
    if(lockedAccount)return await apply(lockedAccount,row,member);
    return await lock(e,uid,async()=>{
      const live=await e.DB.prepare('SELECT * FROM accounts WHERE uid=?').bind(uid).first<Account>();
      const currentRow=(await e.DB.prepare('SELECT * FROM profiles WHERE uid=? AND gid=?').bind(uid,gid).first<Row>())!;
      const currentMember=await discord(e,`/guilds/${gid}/members/${uid}`);
      return apply(live,currentRow,currentMember);
    });
  }catch(error){
    if(error instanceof HTTPError&&error.status===409)return 'Operation pending';
    console.error('Discord reconciliation diagnostic',error instanceof APIError?{status:error.status,code:error.code}:{name:error instanceof Error?error.name:'Error',message:error instanceof Error?error.message.slice(0,180):'Unknown failure'});
    const delay=retryDelay(error instanceof APIError||error instanceof HTTPError?error.status:undefined,error instanceof APIError?error.retry:0);
    await e.DB.prepare('UPDATE profiles SET failures=failures+1,retry_at=? WHERE uid=? AND gid=?').bind(now()+delay,uid,gid).run();
    return error instanceof HTTPError?error.message:'Discord temporarily unavailable; restoration retry persisted';
  }
}
async function view(e:Env,a:Account){const guilds=JSON.parse(a.guilds) as string[];const rows=await e.DB.prepare('SELECT id FROM approved_guilds WHERE enabled=1 LIMIT 10').all<{id:string}>();const servers=[];for(const {id} of rows.results){try{const check=await eligibility(e,id,a.uid);if(!check.guild)continue;const row=await e.DB.prepare('SELECT policy FROM profiles WHERE uid=? AND gid=?').bind(a.uid,id).first<{policy:string}>();const p=row?JSON.parse(row.policy):newProfile(check.member.nick??null);servers.push({id,name:check.guild.name,problem:check.problem,enabled:guilds.includes(id),mode:p.mode,override:p.override||'',baseline:p.baseline,generated:p.generated});}catch(error){if(error instanceof APIError&&error.status===404&&error.code===10007)continue;throw error;}}return {display:a.display,servers};}
async function clear(e:Env,a:Account,revoke=false){await lock(e,a.uid,async()=>{a=await fresh(e,a);await e.DB.prepare('UPDATE accounts SET character=?,realm=?,expires=0,generation=generation+1,session=NULL,token_hash=? WHERE uid=?').bind('','',revoke?await hash(random()):a.token_hash,a.uid).run();if(revoke){await e.DB.prepare('UPDATE profiles SET policy=json_set(policy,\'$.enabled\',json(\'false\')),retry_at=0 WHERE uid=?').bind(a.uid).run();await e.DB.prepare('UPDATE accounts SET guilds=? WHERE uid=?').bind('[]',a.uid).run();}});for(const gid of JSON.parse(a.guilds))await reconcile(e,a.uid,gid);}

async function route(r:Request,e:Env,ctx:ExecutionContext):Promise<Response>{
  const url=new URL(r.url),path=url.pathname,origin=e.PUBLIC_ORIGIN||url.origin;
  if(path==='/interactions'&&r.method==='POST'){
    let interaction:any;try{interaction=await verifyInteraction(r,e.DISCORD_PUBLIC_KEY);}catch{return json({error:'Invalid interaction signature'},401);}
    if(interaction.type===1)return json({type:1});
    if(interaction.type!==2||interaction.data?.name!=='altsync')return json({type:4,data:{content:'Unsupported command',flags:64}});
    const replay=await e.DB.prepare('INSERT OR IGNORE INTO interaction_replays(id,expires) VALUES(?,?) RETURNING id').bind(interaction.id,now()+300).first();
    if(!replay)return json({error:'Interaction replay'},409);
    ctx.waitUntil(handleInteraction(e,interaction));return json({type:5,data:{flags:64}});
  }
  if(path==='/health'&&r.method==='GET'){await e.DB.prepare('SELECT 1').first();return json({ready:Boolean(e.DISCORD_BOT_TOKEN&&e.DISCORD_CLIENT_SECRET),version:'0.8.0-dev',backend:'cloudflare',session_protocol:1,production_ready:false});}
  if(path==='/oauth/callback'&&r.method==='GET'){
    const state=await hash(url.searchParams.get('state')||'');
    const pending=await e.DB.prepare('UPDATE oauth SET status=? WHERE state_hash=? AND status=? AND expires>? RETURNING *').bind('exchanging',state,'pending',now()).first<any>();
    if(!pending)return json({error:'Invalid or expired authorization'},400);
    try{
      const code=url.searchParams.get('code');if(!code)throw new Error('Declined');
      const response=await fetch('https://discord.com/api/v10/oauth2/token',{method:'POST',body:new URLSearchParams({client_id:e.APPLICATION_ID,client_secret:e.DISCORD_CLIENT_SECRET,grant_type:'authorization_code',code,redirect_uri:origin+'/oauth/callback'}),signal:AbortSignal.timeout(10000)});
      if(!response.ok)throw new Error('Token exchange failed');
      const access=(await response.json() as any).access_token;
      const user=await discord(e,'/users/@me','GET',undefined,'Bearer '+access);
      const guilds=await discord(e,'/users/@me/guilds?limit=200','GET',undefined,'Bearer '+access);
      // OAuth tokens are used only within this invocation; never persisted.
      await e.DB.prepare('UPDATE oauth SET status=?,uid=?,display=?,guilds=? WHERE state_hash=?').bind('ready',user.id,user.global_name||user.username,JSON.stringify(guilds.map((g:any)=>g.id)),state).run();
      return new Response('AltSync linked. Return to the companion.',{headers:{'Cache-Control':'no-store','Referrer-Policy':'no-referrer','Content-Type':'text/plain; charset=utf-8'}});
    }catch{await e.DB.prepare('UPDATE oauth SET status=? WHERE state_hash=?').bind('failed',state).run();return json({error:'Discord authorization failed; return to companion'},400);}
  }
  if(r.method!=='POST')return json({error:'Not found'},404);
  const d=await body(r);
  if(path==='/internal/reconcile'){
    if(!e.INTERNAL_SECRET||r.headers.get('Authorization')!=='Bearer '+e.INTERNAL_SECRET)throw new HTTPError(401,'Unauthorized');
    if(!Array.isArray(d.rows)||d.rows.length>2)throw new HTTPError(400,'Invalid batch');
    const results=[];for(const row of d.rows){if(!/^\d+$/.test(row.uid)||!/^\d+$/.test(row.gid))throw new HTTPError(400,'Invalid batch');results.push(await reconcile(e,row.uid,row.gid));}return json({results});
  }
  if(path==='/oauth/start'){
    if(!e.DISCORD_CLIENT_SECRET)throw new HTTPError(503,'OAuth not configured');
    await limit(e,'oauth:'+await hash(r.headers.get('CF-Connecting-IP')||'local'),10,300);
    const state=random(),claim=random();await e.DB.prepare('INSERT INTO oauth(state_hash,claim_hash,expires) VALUES(?,?,?)').bind(await hash(state),await hash(claim),now()+300).run();
    const params=new URLSearchParams({client_id:e.APPLICATION_ID,response_type:'code',redirect_uri:origin+'/oauth/callback',scope:'identify guilds',state});return json({state,claim,url:'https://discord.com/oauth2/authorize?'+params});
  }
  if(path==='/oauth/poll'||path==='/oauth/select'){
    if(typeof d.state!=='string'||typeof d.claim!=='string'||d.state.length!==64||d.claim.length!==64)throw new HTTPError(403,'Invalid authorization');
    const state=await hash(d.state),claim=await hash(d.claim);
    const p=await e.DB.prepare('SELECT * FROM oauth WHERE state_hash=? AND claim_hash=? AND expires>?').bind(state,claim,now()).first<any>();if(!p)throw new HTTPError(404,'Authorization expired');
    if(path==='/oauth/poll')return json({status:p.status,display:p.display});
    const consumed=await e.DB.prepare('UPDATE oauth SET status=? WHERE state_hash=? AND claim_hash=? AND status=? AND expires>? RETURNING uid,display,guilds').bind('consumed',state,claim,'ready',now()).first<any>();if(!consumed)throw new HTTPError(403,'Authorization not ready or already used');
    const token=random();
    const a=await lock(e,p.uid,async()=>{
      await e.DB.prepare('INSERT INTO accounts(uid,token_hash,display) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET token_hash=excluded.token_hash,display=excluded.display,generation=generation+1,session=NULL,expires=0,character=?').bind(p.uid,await hash(token),p.display,'').run();
      return (await e.DB.prepare('SELECT * FROM accounts WHERE uid=?').bind(p.uid).first<Account>())!;
    });
    for(const gid of JSON.parse(a.guilds))await reconcile(e,a.uid,gid);
    return json({token,...await view(e,a)});
  }
  let a=await account(e,r,path==='/state');
  // One counter write per minute per account, only on uncommon control routes.
  if(path!=='/state')await limit(e,'account:'+a.uid,30,60);
  if(path==='/account')return json(await view(e,a));
  if(path==='/oauth/revoke'){await clear(e,a,true);return json({ok:true});}
  if(path==='/session'){
    return lock(e,a.uid,async()=>{a=await fresh(e,a);const session=random();await e.DB.prepare('UPDATE accounts SET generation=generation+1,session=?,sequence=-1,expires=0,character=? WHERE uid=?').bind(await hash(session),'',a.uid).run();return json({session,heartbeat_interval:60});});
  }
  if(path==='/state'){
    if(!validText(d.character)||!validText(d.realm??'')||typeof d.session!=='string'||d.session.length!==64||!Number.isSafeInteger(d.sequence)||d.sequence<0)throw new HTTPError(400,'Invalid character or session');
    const session=await hash(d.session);
    const changed=d.character!==a.character||(d.realm||'')!==a.realm;
    const interval=(a.active_count||0)>60?240:(a.active_count||0)>30?120:60;
    const results:string[]=[];
    if(d.character===a.character&&(d.realm||'')===a.realm){
      // Unchanged renewal uses a single conditional write, not acquire/release
      // lock writes. A held mutation lock prevents it racing a state transition.
      const renewed=await e.DB.prepare('UPDATE accounts SET sequence=?,expires=?,last_state=? WHERE uid=? AND token_hash=? AND session=? AND sequence<? AND character=? AND realm=? AND (last_state<=? OR character=\'\') AND NOT EXISTS(SELECT 1 FROM locks WHERE uid=? AND expires>?) RETURNING uid').bind(d.sequence,d.character?now()+interval*3+60:0,now(),a.uid,a.token_hash,session,d.sequence,d.character,d.realm||'',now()-2,a.uid,now()).first();
      if(!renewed){a=await fresh(e,a);if(a.session!==session||d.sequence<=a.sequence)throw new HTTPError(409,'Stale session or request');throw new HTTPError(429,'Renewal busy; retry');}
    }else await lock(e,a.uid,async()=>{
      const updated=await e.DB.prepare('UPDATE accounts SET character=?,realm=?,sequence=?,expires=?,last_state=? WHERE uid=? AND token_hash=? AND session=? AND sequence<? AND (last_state<=? OR ?=\'\') RETURNING *').bind(d.character,d.realm||'',d.sequence,d.character?now()+interval*3+60:0,now(),a.uid,a.token_hash,session,d.sequence,now()-2,d.character).first<Account>();
      if(!updated){a=await fresh(e,a);if(a.session!==session||d.sequence<=a.sequence)throw new HTTPError(409,'Stale session or request');throw new HTTPError(429,'State updates are limited to one every two seconds');}
      for(const gid of JSON.parse(updated.guilds))results.push(await reconcile(e,a.uid,gid,updated));
    });
    if(!changed&&!d.character){
      // Immediate updates use the direct REST path validated in live testing.
      // Public self-fetch can be rejected for an HTTP request even though cron
      // fanout works; do not let that delay a character switch until a cron pass.
      for(const gid of JSON.parse(a.guilds)){
        results.push(await reconcile(e,a.uid,gid));
      }
    }
    return json({result:results.join('; ')||'Heartbeat accepted',heartbeat_interval:interval});
  }
  if(path==='/account/server'){
    if(typeof d.guild!=='string'||!/^\d+$/.test(d.guild)||typeof d.enabled!=='boolean'||!['first','last','full','adaptive'].includes(d.mode)||!validText(d.override,32))throw new HTTPError(400,'Invalid server preferences');
    const check=await eligibility(e,d.guild,a.uid);if(d.enabled&&check.problem)throw new HTTPError(403,check.problem);
    await lock(e,a.uid,async()=>{a=await fresh(e,a);let guilds=JSON.parse(a.guilds) as string[];const old=await e.DB.prepare('SELECT policy FROM profiles WHERE uid=? AND gid=?').bind(a.uid,d.guild).first<{policy:string}>();
      if(!d.enabled&&!old)return;
      if(d.enabled&&!guilds.includes(d.guild)){if(guilds.length>=Number(e.MAX_GUILDS))throw new HTTPError(400,'Maximum enabled servers reached');guilds.push(d.guild);}if(!d.enabled)guilds=guilds.filter(g=>g!==d.guild);
      const p:Profile=old?JSON.parse(old.policy):newProfile(check.member.nick??null);p.enabled=d.enabled;p.mode=d.mode;p.override=d.override.trim()||null;p.suppressed=false;
      await e.DB.batch([e.DB.prepare('UPDATE accounts SET guilds=? WHERE uid=?').bind(JSON.stringify(guilds),a.uid),e.DB.prepare('INSERT INTO profiles(uid,gid,policy) VALUES(?,?,?) ON CONFLICT(uid,gid) DO UPDATE SET policy=excluded.policy,retry_at=0').bind(a.uid,d.guild,JSON.stringify(p))]);
    });await reconcile(e,a.uid,d.guild);a=await fresh(e,a);return json(await view(e,a));
  }
  return json({error:'Not found'},404);
}
async function handleInteraction(e:Env,i:any){
  let content='Command could not be completed.';
  try{
    const uid=i.member?.user?.id,gid=i.guild_id,command=i.data.options?.[0]?.name;
    if(!uid||!gid)throw new HTTPError(403,'Use this command in an approved server.');
    const check=await eligibility(e,gid,uid);if(check.problem)throw new HTTPError(403,check.problem);
    if(command==='check')content='Permissions and role hierarchy are ready.';
    else{
      const a=await e.DB.prepare('SELECT * FROM accounts WHERE uid=?').bind(uid).first<Account>();if(!a)throw new HTTPError(403,'Link your Discord account in the companion first.');
      if(['character','clear'].includes(command))throw new HTTPError(403,'Simulation is disabled on this host.');
      if(command==='unlink'){await clear(e,a,true);content='Unlinked; safe nickname restoration requested.';}
      else{
        await lock(e,uid,async()=>{
          const row=await e.DB.prepare('SELECT * FROM profiles WHERE uid=? AND gid=?').bind(uid,gid).first<Row>();
          const p:Profile=row?JSON.parse(row.policy):newProfile(check.member.nick??null);
          const argument=i.data.options?.[0]?.options?.[0]?.value;
          if(command==='setup'||command==='primary'){
            if(argument!==undefined&&!validText(argument,32))throw new HTTPError(400,'Use a name of at most 32 characters.');
            p.override=typeof argument==='string'?argument.trim()||null:null;
            if(command==='setup'){
              const guilds=JSON.parse(a.guilds) as string[];
              if(!guilds.includes(gid)){if(guilds.length>=Number(e.MAX_GUILDS))throw new HTTPError(400,'Maximum enabled servers reached');guilds.push(gid);await e.DB.prepare('UPDATE accounts SET guilds=? WHERE uid=?').bind(JSON.stringify(guilds),uid).run();}
              p.enabled=true;
            }
          }else if(command==='format'){
            if(!['first','last','full','adaptive'].includes(argument))throw new HTTPError(400,'Invalid format');p.mode=argument;
          }else if(command==='pause')p.enabled=false;
          else if(command==='resume')p.enabled=true;
          else throw new HTTPError(400,'Unsupported command');
          p.suppressed=false;
          await e.DB.prepare('INSERT INTO profiles(uid,gid,policy) VALUES(?,?,?) ON CONFLICT(uid,gid) DO UPDATE SET policy=excluded.policy,retry_at=0').bind(uid,gid,JSON.stringify(p)).run();
        });content=await reconcile(e,uid,gid);
      }
    }
  }catch(error){content=error instanceof HTTPError?error.message:'Discord temporarily unavailable; retry later.';}
  // Token is an ephemeral Discord interaction credential; never log or persist it.
  const response=await fetch(`https://discord.com/api/v10/webhooks/${e.APPLICATION_ID}/${i.token}/messages/@original`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({content,allowed_mentions:{parse:[]}}),redirect:'manual',signal:AbortSignal.timeout(8000)});
  if(!response.ok)console.error('Interaction reply HTTP',response.status);
}
export default {
  async fetch(r:Request,e:Env,ctx:ExecutionContext){try{return await route(r,{...e},ctx);}catch(error){if(error instanceof HTTPError)return json({error:error.message},error.status);if(error instanceof APIError)return json({error:error.message},error.status===429?429:503);console.error('Request diagnostic',error instanceof Error?error.name:'unknown',error instanceof Error?error.message.slice(0,180):'unknown');return json({error:'Service temporarily unavailable'},503);}},
  async scheduled(event:ScheduledController,e:Env,ctx:ExecutionContext){
    if(Math.floor(event.scheduledTime/60000)%60===0)await e.DB.batch([e.DB.prepare('DELETE FROM oauth WHERE expires<?').bind(now()),e.DB.prepare('DELETE FROM throttles WHERE expires<?').bind(now()-300),e.DB.prepare('DELETE FROM interaction_replays WHERE expires<?').bind(now())]);
    // Rotate a bounded slice. Fanout handlers each reconcile at most two profiles.
    const cursor=await e.DB.prepare('SELECT uid,gid FROM scheduler_cursor WHERE id=1').first<{uid:string;gid:string}>();
    const pick=(uid:string,gid:string)=>e.DB.prepare('SELECT p.uid,p.gid FROM profiles p JOIN accounts a ON a.uid=p.uid WHERE (p.uid>? OR (p.uid=? AND p.gid>?)) AND p.retry_at<=? AND (a.expires>? OR json_extract(p.policy,\'$.owns_nick\')=1 OR p.pending IS NOT NULL OR p.failures>0) ORDER BY p.uid,p.gid LIMIT 60').bind(uid,uid,gid,now(),now()).all<{uid:string;gid:string}>();
    let rows=await pick(cursor?.uid||'',cursor?.gid||'');
    if(!rows.results.length&&cursor?.uid)rows=await pick('','');
    if(!rows.results.length){if(cursor?.uid)await e.DB.prepare('UPDATE scheduler_cursor SET uid=?,gid=? WHERE id=1').bind('','').run();return;}
    const last=rows.results[rows.results.length-1];
    await e.DB.prepare('UPDATE scheduler_cursor SET uid=?,gid=? WHERE id=1').bind(last.uid,last.gid).run();
    // Test deployment remains bounded at 60 profiles; admission/capacity validation
    // must precede production. No existing project routes are used.
    const origin=e.PUBLIC_ORIGIN;if(!origin)return;
    for(let i=0;i<rows.results.length;i+=2){const batch=rows.results.slice(i,i+2);ctx.waitUntil(fetch(origin+'/internal/reconcile',{method:'POST',headers:{Authorization:'Bearer '+e.INTERNAL_SECRET,'Content-Type':'application/json'},body:JSON.stringify({rows:batch}),signal:AbortSignal.timeout(25000)}).then(async r=>{if(!r.ok)console.error('Reconcile batch HTTP',r.status);await r.body?.cancel();}));}
  }
};
