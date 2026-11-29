"""Deterministic traffic estimates, not live load or CPU benchmarks."""
import math
import json

def estimate(accounts,hours,guilds=1,switches=0):
    interval=240 if accounts>60 else 120 if accounts>30 else 60
    minutes=hours*60
    renewals=math.ceil(accounts*hours*3600/interval)
    pairs=accounts*guilds
    pages=max(1,math.ceil(pairs/60))
    children=sum(math.ceil(min(60,max(0,pairs-(minute%pages)*60))/2) for minute in range(minutes))
    # Each switch commonly sends a clear followed by a positive identity; each
    # transition immediately reconciles each guild through a separate request.
    transitions=accounts*switches*2
    changes=transitions*(1+guilds)
    total=1440+renewals+children+changes
    writes=renewals*2+transitions*(4+4*guilds)
    return dict(accounts=accounts,hours=hours,guilds=guilds,switches_per_account=switches,renewal_interval=interval,estimated_worker_requests=total,with_existing_2500=total+2500,estimated_d1_writes_lower_bound=writes,cron_voice_rotation_seconds=pages*60,maximum_crash_lease_plus_rotation_seconds=interval*3+60+pages*60)

if __name__=='__main__':
    print('MODEL ONLY: does not measure runtime CPU, actual D1 overhead or Discord rate limits.')
    for case in [(15,4,1,2),(30,4,1,2),(100,8,1,5),(100,24,1,20),(100,24,3,20)]:print(json.dumps(estimate(*case)))
