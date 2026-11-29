import {test} from 'node:test';
import assert from 'node:assert/strict';
import {verifyInteraction} from '../src/interactions';

test('HTTP interactions verify Ed25519 signature and reject expired/tampered requests',async()=>{
  const pair=await crypto.subtle.generateKey({name:'Ed25519'},true,['sign','verify']) as CryptoKeyPair;
  const publicKey=Buffer.from(await crypto.subtle.exportKey('raw',pair.publicKey)).toString('hex');
  const timestamp=String(Math.floor(Date.now()/1000));const body=JSON.stringify({id:'123',type:1});
  const signature=Buffer.from(await crypto.subtle.sign('Ed25519',pair.privateKey,new TextEncoder().encode(timestamp+body))).toString('hex');
  const request=(data=body,time=timestamp)=>new Request('https://example.org/interactions',{method:'POST',headers:{'X-Signature-Ed25519':signature,'X-Signature-Timestamp':time},body:data});
  assert.equal((await verifyInteraction(request(),publicKey)).type,1);
  await assert.rejects(()=>verifyInteraction(request(body+' '),publicKey));
  await assert.rejects(()=>verifyInteraction(request(body,String(Number(timestamp)-120)),publicKey));
});
