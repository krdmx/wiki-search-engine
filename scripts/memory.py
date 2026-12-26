"""Sample peak RSS of a command and its children on macOS or Linux."""
import subprocess
import sys
import time

start = time.monotonic()
job = subprocess.Popen(sys.argv[1:])
peak = 0
while job.poll() is None:
    lines = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,rss='], text=True)
    processes = [tuple(map(int, line.split())) for line in lines.splitlines()]
    family = {job.pid}
    while True:
        children = {pid for pid, parent, _ in processes if parent in family}
        if children <= family:
            break
        family.update(children)
    peak = max(peak, sum(rss for pid, _, rss in processes if pid in family))
    time.sleep(.15)
print(f'Peak summed RSS {peak / 1024:.1f} MiB in {time.monotonic() - start:.2f}s')
sys.exit(job.returncode)
