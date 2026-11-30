import {APIError,discord,eligibility,DiscordEnv} from './discord';
import {newProfile} from './policy';

interface Env extends DiscordEnv {PUBLIC_ORIGIN?:string;INTERNAL_SECRET:string}
interface Account {uid:string;guilds:string}

// Only authenticated membership checks may expose a bot installation to a user.
export async function serverBatch(e:DiscordEnv,a:Account,ids:string[]){
  const enabled=JSON.parse(a.guilds) as string[],servers=[];
  for(const id of ids){
    try{
      const check=await eligibility(e,id,a.uid);
      if(!check.guild)continue;
      const row=await e.DB.prepare('SELECT policy FROM profiles WHERE uid=? AND gid=?').bind(a.uid,id).first<{policy:string}>();
      const p=row?JSON.parse(row.policy):newProfile(check.member.nick??null);
      servers.push({id,name:check.guild.name,problem:check.problem,enabled:enabled.includes(id),mode:p.mode,override:p.override||'',baseline:p.baseline,generated:p.generated});
    }catch(error){
      // Removed installations and non-members are expected. Authentication,
      // rate limits and outages must remain errors rather than an empty list.
      if(error instanceof APIError&&((error.status===404&&[10004,10007].includes(error.code))||(error.status===403&&error.code===50001)))continue;
      throw error;
    }
  }
  return servers;
}

export async function discoverServers(e:Env,a:Account){
  const installed=await discord(e,'/users/@me/guilds?limit=200') as {id:string}[];
  if(!Array.isArray(installed)||installed.some(g=>!/^\d+$/.test(g.id)))throw new Error('Invalid Discord server list');
  // This deployment serves an unverified bot (Discord's installation limit is
  // below 200). Fail explicitly at the page boundary instead of hiding servers.
  if(installed.length>=200)throw new Error('Server discovery capacity reached; operator must enable larger-bot pagination');
  const ids=[...new Set(installed.map(g=>g.id))];
  if(ids.length<=5)return serverBatch(e,a,ids);
  // Each child uses at most 20 Discord requests, below the free-tier per-request
  // subrequest budget. At most 40 children; only two connections run at a time.
  if(!e.PUBLIC_ORIGIN||!e.INTERNAL_SECRET)throw new Error('Discovery fanout is not configured');
  const batches=[];for(let i=0;i<ids.length;i+=5)batches.push(ids.slice(i,i+5));
  const servers:Awaited<ReturnType<typeof serverBatch>>=[];
  for(let i=0;i<batches.length;i+=2){
    const results=await Promise.all(batches.slice(i,i+2).map(async guilds=>{
      const response=await fetch(e.PUBLIC_ORIGIN+'/internal/servers',{method:'POST',headers:{Authorization:'Bearer '+e.INTERNAL_SECRET,'Content-Type':'application/json'},body:JSON.stringify({uid:a.uid,guilds}),redirect:'manual',signal:AbortSignal.timeout(25000)});
      if(!response.ok)throw new APIError(response.status,0);
      return (await response.json() as {servers:Awaited<ReturnType<typeof serverBatch>>}).servers;
    }));
    for(const batch of results)servers.push(...batch);
  }
  return servers;
}
