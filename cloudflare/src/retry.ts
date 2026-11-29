// Short transient retries keep voice departure from waiting through minutes of
// exponential backoff. Permanent authorization errors use a longer interval.
export function retryDelay(status:number|undefined,discordRetry=0):number {
  if(status===429)return Math.min(86400,Math.max(1,Math.ceil(discordRetry)));
  if(status===401||status===403||status===404)return 300;
  return 30;
}
