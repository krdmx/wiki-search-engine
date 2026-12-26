"""Find one specific article from a description of its subject."""
import csv
import json
import platform
import statistics
import subprocess
import time
from pathlib import Path

from search_backend import Engine


def measure(engine, cases):
    rows = []
    for target, query in cases:
        assert int(target) in engine.titles
        start = time.perf_counter()
        results = engine.search(query)
        elapsed = time.perf_counter() - start
        rank = next((i for i, (doc, _) in enumerate(results, 1) if doc == target), None)
        rows.append(dict(query=query, target=target, rank=rank, seconds=elapsed, top=results[:10]))
    ranks = [row['rank'] for row in rows if row['rank']]
    return dict(top1=ranks.count(1), top10=sum(r <= 10 for r in ranks),
                mrr=statistics.mean(1 / r if r else 0 for r in (row['rank'] for row in rows)),
                seconds=statistics.mean(row['seconds'] for row in rows), rows=rows)


if __name__ == '__main__':
    with open('experiments/part15.tsv') as f:
        cases = list(csv.reader(f, delimiter='\t'))
    engine = Engine('artifacts', sample=True)
    run = dict(commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
               platform=platform.platform(), documents=engine.n, results={})
    for version in ('cosine', 'bm25', 'title', 'anchor'):
        engine.set_version(version)
        result = measure(engine, cases)
        run['results'][version] = result
        print(version, result['top1'], result['top10'], round(result['mrr'], 3))
    Path('experiments/known_items.json').write_text(json.dumps(run, indent=2))
