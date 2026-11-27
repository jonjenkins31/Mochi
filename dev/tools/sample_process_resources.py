"""Bounded host/backend CPU/RSS sample; excludes WebKit GPU/content processes."""
import json, subprocess, sys, time
from pathlib import Path

pids = [int(value) for value in sys.argv[1:]]
if not pids:
    raise SystemExit('Pass the native host and companion PIDs')

def sample(pid):
    row = subprocess.check_output(['ps','-p',str(pid),'-o','time=,rss='],text=True).split()
    fields = row[0].split(':')
    seconds = 0.0
    for field in fields:
        seconds = seconds*60+float(field)
    return seconds,int(row[1])*1024

start = time.monotonic()
first = {pid:sample(pid) for pid in pids}
peak = {pid:values[1] for pid,values in first.items()}
for _ in range(30):
    time.sleep(1)
    current = {pid:sample(pid) for pid in pids}
    for pid,values in current.items():peak[pid]=max(peak[pid],values[1])
seconds=time.monotonic()-start
report={'duration_s':round(seconds,2),'scope':'Only specified native host and Python backend. Excludes WebKit renderer/GPU processes, compressed memory and model readiness/startup. Not whole-app memory or GPU efficiency.','processes':[{'pid':pid,'cpu_percent_of_one_core':round(100*(current[pid][0]-first[pid][0])/seconds,2),'first_rss_bytes':first[pid][1],'last_rss_bytes':current[pid][1],'peak_sampled_rss_bytes':peak[pid]} for pid in pids]}
print(json.dumps(report,indent=2))
