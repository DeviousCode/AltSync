import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import worker from '../src/index';

test('scheduler revisits small sets every minute and rotates larger sets without starvation',async()=>{
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(readFileSync('migrations/0001.sql','utf8'));
  sqlite.exec(readFileSync('migrations/0002_scheduler_cursor.sql','utf8'));
  const DB:any={prepare(sql:string){
    const statement=(args:any[]=[])=>({bind:(...v:any[])=>statement(v),first:async()=>sqlite.prepare(sql).get(...args)||null,all:async()=>({results:sqlite.prepare(sql).all(...args)}),run:async()=>sqlite.prepare(sql).run(...args)});
    return statement();
  }};
  const t=Math.floor(Date.now()/1000);
  const seen:string[]=[];const original=globalThis.fetch;
  globalThis.fetch=async(_url:any,init:any)=>{for(const row of JSON.parse(init.body).rows)seen.push(row.uid);return Response.json({results:[]});};
  const env:any={DB,PUBLIC_ORIGIN:'https://test.example',INTERNAL_SECRET:'synthetic'};
  const run=async()=>{
    const jobs:Promise<any>[]=[];
    await worker.scheduled({scheduledTime:(Math.floor(Date.now()/60000)*60000)+60000} as any,env,{waitUntil:(p:Promise<any>)=>jobs.push(p)} as any);
    await Promise.all(jobs);
  };
  try{
    for(let i=0;i<100;i++){
      const uid=String(i).padStart(4,'0');
      sqlite.prepare('INSERT INTO accounts(uid,token_hash,display,expires) VALUES(?,?,?,?)').run(uid,'hash'+i,'synthetic',t+3600);
      sqlite.prepare('INSERT INTO profiles(uid,gid,policy) VALUES(?,?,?)').run(uid,'865426173584212038','{}');
    }
    await run();assert.equal(seen.length,60);
    await run();assert.equal(new Set(seen).size,100);
    await run();assert.equal(seen.length,160);
    sqlite.prepare("DELETE FROM profiles WHERE uid!='0000'").run();seen.length=0;
    await run();await run();
    assert.deepEqual(seen,['0000','0000']);
  }finally{globalThis.fetch=original;sqlite.close();}
});
