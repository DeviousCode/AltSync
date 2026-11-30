export class APIError extends Error {constructor(public status:number,public code:number,public retry:number=60){super(`Discord HTTP ${status} (${code})`);}}
export interface DiscordEnv{DB:D1Database;DISCORD_BOT_TOKEN:string;APPLICATION_ID:string;discordLimitChecked?:boolean}
export async function discord(e:DiscordEnv,path:string,method='GET',body?:unknown,authorization?:string):Promise<any>{
  if(!e.discordLimitChecked){
    const global=await e.DB.prepare('SELECT until_ms FROM discord_limits WHERE key=?').bind('global').first<{until_ms:number}>();
    if(global&&global.until_ms>Date.now())throw new APIError(429,0,Math.ceil((global.until_ms-Date.now())/1000));
    e.discordLimitChecked=true;
  }
  const response=await fetch('https://discord.com/api/v10'+path,{method,headers:{Authorization:authorization||'Bot '+e.DISCORD_BOT_TOKEN,'Content-Type':'application/json','User-Agent':'SushiCodeAltSync/0.8'},body:body===undefined?undefined:JSON.stringify(body),redirect:'manual',signal:AbortSignal.timeout(8000)});
  if(response.status>=300&&response.status<400)throw new APIError(502,0);
  // Nickname callers need success/failure only, not the returned member object.
  if(response.ok&&method==='PATCH'){await response.body?.cancel();return {};}
  const data=response.status===204?{}:await response.json() as any;
  if(!response.ok){
    const retry=Math.max(1,Math.ceil(Number(data.retry_after)||60));
    if(response.status===429&&data.global)await e.DB.prepare('INSERT INTO discord_limits(key,until_ms) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET until_ms=excluded.until_ms').bind('global',Date.now()+retry*1000).run();
    throw new APIError(response.status,Number(data.code)||0,retry);
  }return data;
}
export async function voice(e:DiscordEnv,gid:string,uid:string):Promise<boolean>{
  try{return Boolean((await discord(e,`/guilds/${gid}/voice-states/${uid}`)).channel_id);}
  catch(error){if(error instanceof APIError&&error.status===404&&error.code===10065)return false;throw error;}
}
export async function eligibility(e:DiscordEnv,gid:string,uid:string){
  const approval=await e.DB.prepare('SELECT enabled FROM approved_guilds WHERE id=?').bind(gid).first<{enabled:number}>();
  if(approval?.enabled===0)return {problem:'Server is disabled by the service operator.'};
  const guild=await discord(e,`/guilds/${gid}`),member=await discord(e,`/guilds/${gid}/members/${uid}`),bot=await discord(e,`/guilds/${gid}/members/${e.APPLICATION_ID}`),roles=await discord(e,`/guilds/${gid}/roles`);
  const botRoles=roles.filter((r:any)=>r.id===gid||bot.roles.includes(r.id));
  const permissions=botRoles.reduce((p:bigint,r:any)=>p|BigInt(r.permissions),0n);
  const top=(ids:string[])=>roles.filter((r:any)=>ids.includes(r.id)||r.id===gid).sort((a:any,b:any)=>b.position-a.position||(BigInt(a.id)<BigInt(b.id)?-1:1))[0];
  const a=top(bot.roles),b=top(member.roles);
  let problem:string|null=null;
  if(guild.owner_id===uid)problem='Discord cannot rename a server owner.';
  else if(member.user.bot)problem='Only human members are eligible.';
  else if(!(permissions&8n)&&!(permissions&(1n<<27n)))problem='Bot needs Manage Nicknames.';
  else if(a.position<b.position||(a.position===b.position&&BigInt(a.id)>=BigInt(b.id)))problem='Bot role must be above your highest role.';
  // Discord verifies installation and membership; a browser-supplied guild ID
  // or OAuth membership alone never grants nickname authority. Preserve blocks.
  if(!problem)await e.DB.prepare('INSERT OR IGNORE INTO approved_guilds(id) VALUES(?)').bind(gid).run();
  return {problem,guild,member};
}
