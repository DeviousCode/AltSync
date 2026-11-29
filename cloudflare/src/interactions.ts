// Discord HTTP interaction authentication, without changing application routing.
export async function verifyInteraction(request:Request,keyHex:string):Promise<any>{
  const signature=request.headers.get('X-Signature-Ed25519')||'',timestamp=request.headers.get('X-Signature-Timestamp')||'';
  if(!/^[a-f0-9]{128}$/i.test(signature)||!/^\d{10}$/.test(timestamp)||Math.abs(Date.now()/1000-Number(timestamp))>60||!/^[a-f0-9]{64}$/i.test(keyHex))throw new Error('Invalid interaction signature');
  const bytes=await request.arrayBuffer();if(bytes.byteLength>4096)throw new Error('Interaction too large');
  const hex=(s:string)=>Uint8Array.from(s.match(/../g)!,h=>parseInt(h,16));
  const key=await crypto.subtle.importKey('raw',hex(keyHex),{name:'Ed25519'},false,['verify']);
  const prefix=new TextEncoder().encode(timestamp),message=new Uint8Array(prefix.length+bytes.byteLength);message.set(prefix);message.set(new Uint8Array(bytes),prefix.length);
  if(!await crypto.subtle.verify('Ed25519',key,hex(signature),message))throw new Error('Invalid interaction signature');
  return JSON.parse(new TextDecoder().decode(bytes));
}
