"""Read-only process sampling; stores performance counters, never credentials."""
import argparse
import csv
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
import psutil


def percentile(values, fraction):
    return sorted(values)[min(len(values)-1, int((len(values)-1)*fraction))]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid',type=int,required=True)
    parser.add_argument('--seconds',type=int,default=120)
    parser.add_argument('--label',default='idle')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    process=psutil.Process(args.pid)
    started=datetime.now(timezone.utc).isoformat()
    logical=psutil.cpu_count() or 1
    process.cpu_percent();psutil.cpu_percent()
    rows=[];begin=time.monotonic()
    for _ in range(args.seconds):
        time.sleep(1)
        try:
            with process.oneshot():
                cpu=process.cpu_percent()
                mem=process.memory_info()
                cpu_time=process.cpu_times()
                io=process.io_counters()
                rows.append(dict(seconds=round(time.monotonic()-begin,3),
                    cpu_one_core_percent=cpu,cpu_machine_percent=cpu/logical,
                    system_cpu_percent=psutil.cpu_percent(),rss_mib=mem.rss/1048576,
                    private_mib=getattr(mem,'private',mem.vms)/1048576,
                    threads=process.num_threads(),handles=process.num_handles(),
                    cpu_seconds=cpu_time.user+cpu_time.system,
                    io_read_bytes=io.read_bytes,io_write_bytes=io.write_bytes))
        except psutil.NoSuchProcess:
            break
    if not rows:raise SystemExit('No performance samples collected')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
    def avg(key,values=rows):return statistics.mean(r[key] for r in values)
    summary=dict(label=args.label,pid=args.pid,executable=process.exe() if process.is_running() else None,
        started_utc=started,duration_seconds=rows[-1]['seconds'],samples=len(rows),
        logical_processors=logical,cpu_one_core_mean_percent=avg('cpu_one_core_percent'),
        cpu_one_core_p95_percent=percentile([r['cpu_one_core_percent'] for r in rows],.95),
        cpu_one_core_peak_percent=max(r['cpu_one_core_percent'] for r in rows),
        cpu_machine_mean_percent=avg('cpu_machine_percent'),system_cpu_mean_percent=avg('system_cpu_percent'),
        cpu_seconds_delta=rows[-1]['cpu_seconds']-rows[0]['cpu_seconds'],
        rss_mean_mib=avg('rss_mib'),rss_peak_mib=max(r['rss_mib'] for r in rows),
        private_peak_mib=max(r['private_mib'] for r in rows),
        rss_first_10_mean_mib=avg('rss_mib',rows[:10]),rss_last_10_mean_mib=avg('rss_mib',rows[-10:]),
        handles_first=rows[0]['handles'],handles_last=rows[-1]['handles'],
        threads_first=rows[0]['threads'],threads_last=rows[-1]['threads'])
    args.output.with_suffix('.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
