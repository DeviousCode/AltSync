"""Correlate process samples with redacted handshake events, without identities."""
import argparse
import csv
import json
import statistics
from datetime import datetime,timedelta
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',type=Path,required=True)
    p.add_argument('--log',type=Path,required=True)
    args=p.parse_args()
    summary=json.loads(args.profile.with_suffix('.json').read_text())
    # Session log timestamps and process measurement run on this same computer.
    started=datetime.fromisoformat(summary['started_utc']).astimezone().replace(tzinfo=None)
    end=started+timedelta(seconds=summary['duration_seconds'])
    kinds=[('Handshake scan armed:','scanning'),('Handshake confirmed:','confirmed_capture_stopped'),
           ('Handshake timed out','scan_timed_out')]
    events=[]
    for line in args.log.read_text(encoding='utf-8').splitlines():
        try:stamp=datetime.strptime(line[:23],'%Y-%m-%d %H:%M:%S,%f')
        except ValueError:continue
        for match,kind in kinds:
            if match in line and started<=stamp<=end:
                events.append(dict(seconds=(stamp-started).total_seconds(),event=kind))
    rows=list(csv.DictReader(args.profile.with_suffix('.csv').open()))
    groups={};phase='waiting_or_unclassified';index=0
    for row in rows:
        while index<len(events) and events[index]['seconds']<=float(row['seconds']):
            phase=events[index]['event'];index+=1
        groups.setdefault(phase,[]).append(row)
    result={'scope':'One-second process samples correlated with companion log events; boundary samples may include both phases.',
            'events':events,'phases':{}}
    for phase,group in groups.items():
        cpu=[float(row['cpu_one_core_percent']) for row in group]
        result['phases'][phase]=dict(samples=len(group),cpu_one_core_mean_percent=statistics.mean(cpu),
            cpu_one_core_peak_percent=max(cpu),cpu_machine_mean_percent=statistics.mean(cpu)/summary['logical_processors'],
            rss_mean_mib=statistics.mean(float(row['rss_mib']) for row in group))
    out=args.profile.with_name(args.profile.stem+'-phases').with_suffix('.json')
    out.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
