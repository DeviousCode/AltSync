import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import worker from '../src/index';
import {voice,APIError} from '../src/discord';
import {newProfile} from '../src/policy';

class DB {
  db=new DatabaseSync(':memory:');
  constructor(){this.db.exec(readFileSync('migrations/0001.sql','utf8'));this.db.exec(readFileSync('migrations/0002_scheduler_cursor.sql','utf8'));this.db.exec("INSERT INTO approved_guilds(id) VALUES ('865426173584212038')");}
  prepare(sql:string){
    const db=this.db;
    const make=(values:any[]=[])=>({
      bind:(...args:any[])=>make(args),
      first:async()=>db.prepare(sql).get(...values)??null,
      all:async()=>({results:db.prepare(sql).all(...values),success:true}),
      run:async()=>({success:true,meta:db.prepare(sql).run(...values)}),
    });return make();
  }
  async batch(statements:any[]){this.db.exec('BEGIN');try{const result=[];for(const s of statements)result.push(await s.run());this.db.exec('COMMIT');return result;}catch(error){this.db.exec('ROLLBACK');throw error;}}
}
const ctx={waitUntil:()=>{},passThroughOnException:()=>{}} as any;
const sha=async(s:string)=>Buffer.from(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))).toString('hex');

test('real SQL session fencing, nickname apply/restore and manual protection (mock Discord)',async()=>{
  const DB1=new DB(),uid='123',gid='865426173584212038',token='a'.repeat(64);
  const env:any={DB:DB1,DISCORD_BOT_TOKEN:'mock-only',DISCORD_CLIENT_SECRET:'mock-only',APPLICATION_ID:'999',INTERNAL_SECRET:'internal',MAX_GUILDS:'3'};
  DB1.db.prepare('INSERT INTO accounts(uid,token_hash,display) VALUES(?,?,?)').run(uid,await sha(token),'Sushi');
  let nick:string|null=null,inVoice=true,patches=0;
  const secondary='222222222222222222';let secondaryNick:string|null=null;
  const original=globalThis.fetch;
  globalThis.fetch=async(input:any,init:any={})=>{
    assert.notEqual(init.redirect,'error','Cloudflare supports only follow/manual redirect modes');
    const path=new URL(String(input)).pathname;
    if(path==='/api/v10/users/@me/guilds')return Response.json([{id:gid},{id:secondary}]);
    if(path==='/internal/reconcile')return worker.fetch(new Request(String(input),init),env,ctx);
    if(path.endsWith('/voice-states/'+uid))return Response.json(inVoice?{channel_id:'voice'}:{code:10065},{status:inVoice?200:404});
    if(path.endsWith('/members/999'))return Response.json({roles:['bot']});
    if(path.endsWith('/members/'+uid)){
      const second=path.includes('/guilds/'+secondary+'/');
      if(init.method==='PATCH'){if(second)secondaryNick=JSON.parse(init.body).nick;else nick=JSON.parse(init.body).nick;patches++;}
      return Response.json({nick:second?secondaryNick:nick,roles:['member'],user:{id:uid,username:'Sushi',bot:false}});
    }
    if(path.endsWith('/roles'))return Response.json([{id:gid,position:0,permissions:'0'},{id:'bot',position:10,permissions:String(1n<<27n)},{id:'member',position:1,permissions:'0'}]);
    if(path.endsWith('/guilds/'+gid))return Response.json({id:gid,name:'Test',owner_id:'other'});
    if(path.endsWith('/guilds/'+secondary))return Response.json({id:secondary,name:'Second mock server',owner_id:'other'});
    throw new Error('Unexpected Discord route');
  };
  // Role tie comparison only converts snowflakes when positions are equal.
  const call=async(path:string,data:any,auth=token)=>worker.fetch(new Request('https://test.example'+path,{method:'POST',headers:{Authorization:'Bearer '+auth,'Content-Type':'application/json'},body:JSON.stringify(data)}),env,ctx);
  try{
    assert.equal((await call('/account',{},'bad')).status,401);
    assert.equal((await call('/account/server',{guild:gid,enabled:true,mode:'first',override:''})).status,200);
    const first=await (await call('/session',{})).json() as any;
    const applied=await call('/state',{session:first.session,sequence:1,character:'Barely Hurt',realm:''});
    assert.equal(applied.status,200,await applied.text());assert.equal(nick,'Sushi (Barely)');assert.equal(patches,1);
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    assert.equal((await call('/state',{session:first.session,sequence:2,character:'Barely Hurt',realm:''})).status,200);
    assert.equal(patches,1,'unchanged nickname must not be rewritten');
    await call('/state',{session:first.session,sequence:3,character:'',realm:''});
    assert.equal(nick,null,'an originally unset nickname must restore as null');
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    await call('/state',{session:first.session,sequence:4,character:'Barely Hurt',realm:''});
    assert.equal(nick,'Sushi (Barely)');
    inVoice=false;
    await call('/internal/reconcile',{rows:[{uid,gid}]},'internal');
    assert.equal(nick,null,'voice departure restores even without a companion state request');
    inVoice=true;
    await call('/internal/reconcile',{rows:[{uid,gid}]},'internal');
    assert.equal(nick,'Sushi (Barely)');
    DB1.db.prepare('UPDATE accounts SET expires=0').run();
    await call('/internal/reconcile',{rows:[{uid,gid}]},'internal');
    assert.equal(nick,null,'expired lease restores without the companion');
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    await call('/state',{session:first.session,sequence:5,character:'Barely Hurt',realm:''});
    await call('/internal/reconcile',{rows:[{uid,gid}]},'internal');
    assert.equal(nick,'Sushi (Barely)','renewed expired lease is reconciled before testing a manual edit');
    const beforeManual=patches;
    nick='Manual name';DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    await call('/state',{session:first.session,sequence:6,character:'Barely Hurt',realm:''});
    assert.equal(nick,'Manual name');assert.equal(patches,beforeManual);
    await call('/state',{session:first.session,sequence:7,character:'',realm:''});
    assert.equal(nick,'Manual name','shutdown must preserve manual edit');
    assert.equal(JSON.parse((DB1.db.prepare('SELECT policy FROM profiles WHERE uid=? AND gid=?').get(uid,gid) as any).policy).suppressed,true,'manual edit suppression persists after shutdown');
    const next=await (await call('/session',{})).json() as any;
    assert.equal((await call('/state',{session:first.session,sequence:8,character:'Old Session',realm:''})).status,409);
    assert.equal(nick,'Manual name');
    assert.ok(DB1.db.prepare('SELECT id FROM approved_guilds WHERE id=?').get(secondary),'verified installation is discovered without a seed');
    assert.equal((await call('/account/server',{guild:secondary,enabled:true,mode:'full',override:''})).status,200);
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    await call('/state',{session:next.session,sequence:1,character:'Another Character',realm:''});
    assert.equal(nick,'Manual name','first server keeps its manual-name protection');
    assert.equal(secondaryNick,'Sushi (Another Character)','second server has independent formatting/baseline');
    await call('/state',{session:next.session,sequence:2,character:'',realm:''});
    assert.equal(secondaryNick,null,'second server independently restores its unset baseline');
    assert.equal(nick,'Manual name');
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    await call('/state',{session:next.session,sequence:3,character:'Another Character',realm:''});
    assert.equal(secondaryNick,'Sushi (Another Character)');
    assert.equal((await call('/account/server',{guild:secondary,enabled:true,mode:'last',override:''})).status,200);
    assert.equal(secondaryNick,'Sushi (Character)','last-name preference is accepted and applied by the hosted API');
    assert.equal((await call('/account/server',{guild:secondary,enabled:false,mode:'full',override:''})).status,200);
    assert.equal(secondaryNick,null,'server opt-out restores its baseline');
    assert.equal((await call('/oauth/revoke',{})).status,200);
    assert.equal((await call('/account',{})).status,401,'revoked credential is unusable');
    assert.equal((await call('/state',{session:next.session,sequence:4,character:'Stale',realm:''})).status,401);
    assert.equal(nick,'Manual name','revocation must preserve external nickname');
  }finally{globalThis.fetch=original;DB1.db.close();}
});

test('voice disconnected is distinct from permission and transient failures',async()=>{
  const DB1=new DB(),env:any={DB:DB1,DISCORD_BOT_TOKEN:'mock'};const original=globalThis.fetch;
  try{
    globalThis.fetch=async()=>Response.json({code:10065},{status:404});assert.equal(await voice(env,'1','2'),false);
    globalThis.fetch=async()=>Response.json({code:50001},{status:403});await assert.rejects(()=>voice(env,'1','2'),APIError);
    globalThis.fetch=async()=>Response.json({code:0},{status:503});await assert.rejects(()=>voice(env,'1','2'),APIError);
  }finally{globalThis.fetch=original;DB1.db.close();}
});

test('discovers mutual bot installations without seeds, preserves blocks and bounds fanout',async()=>{
  const db=new DB(),uid='123',token='c'.repeat(64);
  db.db.exec('DELETE FROM approved_guilds');
  db.db.prepare('INSERT INTO accounts(uid,token_hash,display) VALUES(?,?,?)').run(uid,await sha(token),'Synthetic');
  const env:any={DB:db,DISCORD_BOT_TOKEN:'mock-only',APPLICATION_ID:'999',INTERNAL_SECRET:'internal',PUBLIC_ORIGIN:'https://test.invalid',MAX_GUILDS:'3'};
  let ids=Array.from({length:20},(_,i)=>String(1000+i)),outage=false,patches=0;
  const blocked=ids[1],nonmember=ids[2],missingBot=ids[3],hierarchy=ids[4],permission=ids[5];
  db.db.prepare('INSERT INTO approved_guilds(id,enabled) VALUES(?,0)').run(blocked);
  const original=globalThis.fetch;
  const call=(path:string,data:any,auth=token)=>worker.fetch(new Request('https://test.invalid'+path,{method:'POST',headers:{Authorization:'Bearer '+auth,'Content-Type':'application/json'},body:JSON.stringify(data)}),env,ctx);
  const children:number[]=[];
  globalThis.fetch=async(input:any,init:any={})=>{
    const url=new URL(String(input)),path=url.pathname;
    if(url.origin==='https://test.invalid'){
      children.push(JSON.parse(init.body).guilds.length);
      return worker.fetch(new Request(String(input),init),env,ctx);
    }
    assert.equal(init.headers.Authorization,'Bot mock-only');
    if(path==='/api/v10/users/@me/guilds')return Response.json(outage?{code:0}:ids.map(id=>({id})),{status:outage?503:200});
    const gid=path.split('/')[4];
    if(init.method==='PATCH'){patches++;throw new Error('Discovery must never change nicknames');}
    if(path.endsWith('/members/'+uid))return gid===nonmember?Response.json({code:10007},{status:404}):Response.json({nick:null,roles:['2'],user:{id:uid,bot:false}});
    if(path.endsWith('/members/999'))return gid===missingBot?Response.json({code:50001},{status:403}):Response.json({roles:['3']});
    if(path.endsWith('/roles'))return Response.json([{id:gid,position:0,permissions:'0'},{id:'2',position:gid===hierarchy?20:1,permissions:'0'},{id:'3',position:10,permissions:gid===permission?'0':String(1n<<27n)}]);
    if(path.endsWith('/guilds/'+gid))return Response.json({id:gid,name:'Server '+gid,owner_id:'other'});
    throw new Error('Unexpected discovery route '+path);
  };
  try{
    assert.equal((await call('/internal/servers',{uid,guilds:ids},'wrong')).status,401);
    const response=await call('/account',{});assert.equal(response.status,200);
    const result=await response.json() as any;
    assert.equal(result.servers.length,17);
    assert.ok(result.servers.every((s:any)=>!s.enabled),'discovery must not opt users in');
    assert.ok(!result.servers.some((s:any)=>[blocked,nonmember,missingBot].includes(s.id)));
    assert.match(result.servers.find((s:any)=>s.id===hierarchy).problem,/above/);
    assert.match(result.servers.find((s:any)=>s.id===permission).problem,/Manage Nicknames/);
    assert.ok(children.length>1&&children.every(n=>n<=5));
    assert.equal(db.db.prepare('SELECT enabled FROM approved_guilds WHERE id=?').get(blocked)?.enabled,0);
    assert.equal((await call('/account/server',{guild:blocked,enabled:true,mode:'full',override:''})).status,403);
    assert.equal((await call('/account/server',{guild:nonmember,enabled:true,mode:'full',override:''})).status,503);
    assert.equal(db.db.prepare('SELECT count(*) AS n FROM profiles').get()?.n,0);
    ids.push('2000');
    const refreshed=await (await call('/account',{})).json() as any;
    assert.ok(refreshed.servers.some((s:any)=>s.id==='2000'),'new installations appear on refresh without relinking');
    outage=true;assert.equal((await call('/account',{})).status,503,'outages must not masquerade as no eligible servers');
    assert.equal(patches,0);
  }finally{globalThis.fetch=original;db.db.close();}
});

test('character mutation holds one account lock and rechecks a racing manual edit',async()=>{
  const DB1=new DB(),uid='123',gid='865426173584212038',token='b'.repeat(64);
  const env:any={DB:DB1,DISCORD_BOT_TOKEN:'mock-only',APPLICATION_ID:'999',INTERNAL_SECRET:'internal'};
  DB1.db.prepare('INSERT INTO accounts(uid,token_hash,display,guilds) VALUES(?,?,?,?)').run(uid,await sha(token),'Synthetic',JSON.stringify([gid]));
  DB1.db.prepare('INSERT INTO profiles(uid,gid,policy) VALUES(?,?,?)').run(uid,gid,JSON.stringify(newProfile(null)));
  const call=(path:string,data:any)=>worker.fetch(new Request('https://test.invalid'+path,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(data)}),env,ctx);
  const session=(await (await call('/session',{})).json() as any).session;
  let entered!:()=>void,release!:()=>void;
  const blocked=new Promise<void>(resolve=>{entered=resolve;});
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let nick:string|null=null,patches=0,reads=0,manualAt=0,display='Synthetic',failPatch=false;
  const original=globalThis.fetch;
  globalThis.fetch=async(input:any,init:any={})=>{
    const path=new URL(String(input)).pathname;
    if(path.includes('/voice-states/'))return Response.json({channel_id:'voice'});
    if(path.includes('/members/')){
      if(init.method==='PATCH'){nick=JSON.parse(init.body).nick;patches++;if(failPatch){failPatch=false;return Response.json({code:0},{status:503});}}
      else{reads++;if(reads===1){assert.ok((DB1.db.prepare('SELECT pending FROM profiles WHERE uid=? AND gid=?').get(uid,gid) as any).pending);entered();await gate;}if(reads===manualAt)nick='Manual during switch';}
      return Response.json({nick,user:{id:uid,username:display}});
    }
    throw new Error('Unexpected mock route');
  };
  try{
    const pending=call('/state',{session,sequence:1,character:'First Alt',realm:''});
    await blocked;
    assert.equal((await call('/session',{})).status,409,'new session cannot race a locked mutation');
    assert.equal((await call('/state',{session,sequence:2,character:'Racing Alt',realm:''})).status,409);
    assert.equal(patches,0);release();
    assert.equal((await pending).status,200);assert.equal(nick,'Synthetic (First Alt)');
    assert.equal(reads,1,'the final member check follows the persisted intent');
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();manualAt=reads+1;
    const response=await call('/state',{session,sequence:3,character:'Second Alt',realm:''});
    assert.equal(response.status,200);assert.equal(nick,'Manual during switch');assert.equal(patches,1);
    assert.equal(JSON.parse((DB1.db.prepare('SELECT policy FROM profiles WHERE uid=? AND gid=?').get(uid,gid) as any).policy).suppressed,true);
    // OAuth's display can become stale; a prediction must never override the
    // freshly retrieved Discord member's actual display name.
    nick=null;display='Updated display';manualAt=0;
    DB1.db.prepare('UPDATE profiles SET policy=?,voice=0,pending=NULL,failures=0,retry_at=0').run(JSON.stringify(newProfile(null)));
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();
    assert.equal((await call('/state',{session,sequence:4,character:'Display Alt',realm:''})).status,200);
    assert.equal(nick,'Updated display (Display Alt)');
    // Discord can apply a PATCH even if its response fails. The prior persisted
    // intent must allow scheduled recovery without overwriting or PATCHing twice.
    DB1.db.prepare('UPDATE accounts SET last_state=0').run();failPatch=true;
    assert.equal((await call('/state',{session,sequence:5,character:'Recovery Alt',realm:''})).status,200);
    assert.equal(nick,'Updated display (Recovery Alt)');
    const uncertain=DB1.db.prepare('SELECT pending,failures FROM profiles WHERE uid=? AND gid=?').get(uid,gid) as any;
    assert.ok(uncertain.pending);assert.equal(uncertain.failures,1);
    const beforeRecovery=patches;DB1.db.prepare('UPDATE profiles SET retry_at=0').run();
    const recovered=await worker.fetch(new Request('https://test.invalid/internal/reconcile',{method:'POST',headers:{Authorization:'Bearer internal','Content-Type':'application/json'},body:JSON.stringify({rows:[{uid,gid}]})}),env,ctx);
    assert.equal(recovered.status,200);assert.equal(patches,beforeRecovery);
    const final=DB1.db.prepare('SELECT pending,failures,policy FROM profiles WHERE uid=? AND gid=?').get(uid,gid) as any;
    assert.equal(final.pending,null);assert.equal(final.failures,0);assert.equal(JSON.parse(final.policy).owns_nick,true);
  }finally{release();globalThis.fetch=original;DB1.db.close();}
});
