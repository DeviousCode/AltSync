// SushiCode. AGPL-3.0-only. Behavioral counterpart of core.py; parity tested.
export type Profile={baseline:string|null;override:string|null;character:string;mode:string;enabled:boolean;scope:string;generated:string|null;owns_nick:boolean;suppressed:boolean;source:string};
const chars=(s:string)=>Array.from(s);
export function shorten(s:string,n:number):string {
  if(chars(s).length<=n)return s;
  if(n<=1)return chars(s).slice(0,Math.max(n,0)).join('');
  let cut=chars(s).slice(0,n-1).join('').trimEnd();
  const boundary=chars(cut).lastIndexOf(' ');
  if(boundary>=Math.max(2,Math.floor(n/2)))cut=chars(cut).slice(0,boundary).join('');
  return cut.trimEnd()+'…';
}
export function nickname(alias:string,character:string,mode='full',enabled=true,in_voice=true):string {
  alias=alias||'Player';character=character.trim().split(/\s+/u).filter(Boolean).join(' ');
  if(!enabled||!in_voice||!character)return alias;
  const first=character.split(' ')[0],last=character.slice(first.length).trim()||first;
  const fallback=mode==='last'?last:first,preferred=['full','adaptive'].includes(mode)?character:fallback;
  for(const name of [preferred,fallback])if(chars(alias).length+chars(name).length+3<=32)return `${alias} (${name})`;
  const name=shorten(fallback,32-3-Math.min(chars(alias).length,8));
  return `${shorten(alias,32-3-chars(name).length)} (${name})`;
}
export function newProfile(raw:string|null):Profile{return {baseline:raw,override:null,character:'',mode:'full',enabled:true,scope:'voice',generated:null,owns_nick:false,suppressed:false,source:'live'};}
export function observe(p:Profile,raw:string|null,inVoice:boolean):boolean {
  if(p.owns_nick&&raw===p.generated)return false;
  if(raw!==p.baseline||p.owns_nick){const ours=p.owns_nick;p.baseline=raw;p.generated=null;p.owns_nick=false;if(inVoice&&ours)p.suppressed=true;return true;}return false;
}
export function desired(p:Profile,raw:string|null,display:string,inVoice:boolean):string|null {
  const active=p.enabled&&p.character&&(p.scope==='always'||inVoice)&&!p.suppressed;
  if(active)return nickname(p.override||p.baseline||display,p.character,p.mode);
  return p.owns_nick?p.baseline:raw;
}
