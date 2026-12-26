"""Plot recorded results for one comparable run."""
import json
import sys
from pathlib import Path
import matplotlib.pyplot as plt

path = Path(sys.argv[1])
run = json.loads(path.read_text())
results = run['results']
for key, label in [('quality', 'Mean course quality'), ('seconds', 'Mean retrieval time (ms)')]:
    values = [v['summary'][key] for v in results.values()]
    if key == 'seconds':
        values = [1000 * x for x in values]
    fig, ax = plt.subplots(figsize=(8, 4))
    bars = ax.bar(list(results), values, color='#146760')
    ax.bar_label(bars, fmt='%.3f', padding=4)
    ax.set_ylim(0, max(values) * 1.25 or 1)
    ax.set_ylabel(label)
    ax.set_title(f"{run['config']['dataset']} / {run['config']['split']} / " +
                 ('HTTP' if run['config']['url'] else 'in process'))
    fig.tight_layout()
    fig.savefig(path.with_suffix('.' + key + '.png'), dpi=160)
