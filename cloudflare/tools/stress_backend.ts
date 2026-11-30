// Offline load harness: real Worker/policy/SQLite, exclusively mocked Discord.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import worker from '../src/index';
import {newProfile} from '../src/policy';

const db=new DatabaseSync(':memory:');
db.exec(readFileSync('migrations/0001.sql','utf8'));
db.exec(readFileSync('migrations/0002_scheduler_cursor.sql','utf8'));
let statements=0,gets=0,patches=0,unavailable=false;
const DB:any={prepare(sql:string){
  const make=(values:any[]=[])=>({bind:(...args:any[])=>make(args),
    first:async()=>{statements++;return db.prepare(sql).get(...values)||null;},
    all:async()=>{statements++;return {results:db.prepare(sql).all(...values)};},
    run:async()=>{statements++;return db.prepare(sql).run(...values);}});
  return make();
}};
const env:any={DB,APPLICATION_ID:'999',DISCORD_BOT_TOKEN:'mock-only',INTERNAL_SECRET:'mock-only'};
const ctx:any={waitUntil:()=>{}};
const gid='865426173584212038';
db.prepare('INSERT INTO approved_guilds(id) VALUES(?)').run(gid);
const users=Array.from({length:100},(_,i)=>String(100000+i));
const tokens=new Map<string,string>(),sessions=new Map<string,string>();
const nicks=new Map<string,string|null>();
const hash=async(s:string)=>Buffer.from(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))).toString('hex');
for(const uid of users){
  const token=uid.padEnd(64,'a');tokens.set(uid,token);nicks.set(uid,null);
  db.prepare('INSERT INTO accounts(uid,token_hash,display,guilds) VALUES(?,?,?,?)').run(uid,await hash(token),'Synthetic',JSON.stringify([gid]));
  db.prepare('INSERT INTO profiles(uid,gid,policy) VALUES(?,?,?)').run(uid,gid,JSON.stringify(newProfile(null)));
}
const original=globalThis.fetch;
globalThis.fetch=async(input:any,init:any={})=>{
  const url=new URL(String(input));
  assert.equal(url.origin,'https://discord.com');
  gets++;
  if(unavailable)return Response.json({code:0},{status:503});
  const uid=url.pathname.split('/').at(-1)!;
  if(url.pathname.includes('/voice-states/'))return Response.json({channel_id:'mock-voice'});
  if(url.pathname.includes('/members/')){
    assert.ok(nicks.has(uid));
    if(init.method==='PATCH'){nicks.set(uid,JSON.parse(init.body).nick);patches++;}
    return Response.json({nick:nicks.get(uid),roles:[],user:{id:uid,username:'Synthetic'}});
  }
  throw new Error('Unexpected mock route');
};
const reports:any[]=[];
async function call(uid:string,path:string,body:any){
  return worker.fetch(new Request('https://offline.invalid'+path,{method:'POST',
    headers:{Authorization:'Bearer '+tokens.get(uid),'Content-Type':'application/json'},body:JSON.stringify(body)}),env,ctx);
}
async function phase(label:string,fn:(uid:string)=>Promise<void>){
  const sqlBefore=statements,getBefore=gets,patchBefore=patches;
  const cpu=process.cpuUsage(),start=performance.now();
  // Deliberately dispatch 100 requests at once, beyond the deployed burst of 20.
  await Promise.all(users.map(fn));
  const elapsed=performance.now()-start,used=process.cpuUsage(cpu);
  reports.push({label,users:100,concurrency:100,local_wall_ms:elapsed,
    local_node_cpu_ms:(used.user+used.system)/1000,sql_statements:statements-sqlBefore,
    mock_discord_requests:gets-getBefore,nickname_patches:patches-patchBefore});
}
try{
  await phase('simultaneous session startup',async uid=>{
    const r=await call(uid,'/session',{});assert.equal(r.status,200);
    sessions.set(uid,(await r.json() as any).session);
  });
  await phase('100 character confirmations',async uid=>{
    const r=await call(uid,'/state',{session:sessions.get(uid),sequence:1,character:'First Alt',realm:''});
    assert.equal(r.status,200);assert.equal(nicks.get(uid),'Synthetic (First Alt)');
  });
  assert.equal(patches,100);
  db.prepare('UPDATE accounts SET last_state=0').run();
  await phase('unchanged renewals',async uid=>{
    assert.equal((await call(uid,'/state',{session:sessions.get(uid),sequence:2,character:'First Alt',realm:''})).status,200);
  });
  assert.equal(patches,100,'unchanged renewals must not PATCH');
  for(let i=0;i<10;i++){
    db.prepare('UPDATE accounts SET last_state=0').run(); // simulate valid elapsed time
    await phase('switch wave '+(i+1),async uid=>{
      const c=i%2?'Third Alt':'Second Alt';
      assert.equal((await call(uid,'/state',{session:sessions.get(uid),sequence:3+i,character:c,realm:''})).status,200);
      assert.equal(nicks.get(uid),'Synthetic ('+c+')');
    });
  }
  unavailable=true;db.prepare('UPDATE accounts SET last_state=0').run();
  await phase('Discord outage persists retries',async uid=>{
    assert.equal((await call(uid,'/state',{session:sessions.get(uid),sequence:13,character:'Recovery Alt',realm:''})).status,200);
  });
  assert.equal((db.prepare('SELECT count(*) AS n FROM profiles WHERE failures>0 AND retry_at>0').get() as any).n,100);
  unavailable=false;db.prepare('UPDATE profiles SET retry_at=0').run();
  await phase('normal shutdown restores after outage',async uid=>{
    assert.equal((await call(uid,'/state',{session:sessions.get(uid),sequence:14,character:'',realm:''})).status,200);
    assert.equal(nicks.get(uid),null);
  });
  assert.equal((db.prepare('SELECT count(*) AS n FROM locks').get() as any).n,0);
  const result={scope:'Local Node CPU and SQLite statement counts; mocked Discord; not Cloudflare CPU or D1 rows scanned.',
    scenarios:reports,total_nickname_patches:patches};
  mkdirSync('../reports/performance',{recursive:true});
  writeFileSync('../reports/performance/backend-mocked-load.json',JSON.stringify(result,null,2));
  console.log(JSON.stringify(result,null,2));
}finally{globalThis.fetch=original;db.close();}
