import argparse
import json
import platform
import random
import resource
import statistics
import subprocess
import time
from math import ceil
from pathlib import Path

from scripts.metrics import average_precision, precision_at_k, f1_at_k, results_quality
from search_backend import Engine, VERSIONS


def evaluate(search, queries):
    rows = []
    for q, truth in queries:
        start = time.perf_counter()
        error = None
        try:
            hits = search(q)
            ids = [doc for doc, title in hits]
            if any(type(doc) != str for doc in ids) or len(set(ids)) != len(ids):
                raise ValueError('Invalid result IDs')
        except Exception as exc:
            error, ids, hits = str(exc), [], []
        elapsed = time.perf_counter() - start
        rows.append(dict(query=q, seconds=elapsed, error=error, top=hits[:10],
                         p5=precision_at_k(truth, ids, 5), p10=precision_at_k(truth, ids, 10),
                         ap10=average_precision(truth, ids, 10), f30=f1_at_k(truth, ids, 30),
                         quality=results_quality(truth, ids)))
    times = sorted(r['seconds'] for r in rows)
    stats = {k: statistics.mean(r[k] for r in rows)
             for k in ('seconds', 'p5', 'p10', 'ap10', 'f30', 'quality')}
    stats.update(median=statistics.median(times), p95=times[ceil(.95 * len(times))-1],
                 maximum=max(times), failures=sum(r['error'] is not None for r in rows),
                 over_limit=sum(t > 35 for t in times))
    return dict(summary=stats, rows=rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dataset')
    p.add_argument('output')
    p.add_argument('--split', choices=['tune', 'validation'], default='tune')
    p.add_argument('--root', default='artifacts')
    p.add_argument('--queries', type=Path, default=Path('data/queries_train.json'))
    p.add_argument('--revision', help='Git revision of the deployed code')
    p.add_argument('--sample', action='store_true')
    p.add_argument('--url')
    p.add_argument('--version', choices=VERSIONS)
    args = p.parse_args()
    queries = sorted(json.loads(args.queries.read_text()).items())
    random.Random(2027).shuffle(queries)
    queries = queries[:24] if args.split == 'tune' else queries[24:]
    if args.split == 'validation' and not args.version:
        p.error('Select one version before using the holdout')
    if args.url:
        import requests
        if not args.version:
            p.error('Specify the version running on the server')

        def search(q):
            r = requests.get(args.url + '/search', params={'query': q}, timeout=35)
            r.raise_for_status()
            return r.json()
    else:
        engine = Engine(args.root, sample=args.sample)
        search = engine.search
    revision = args.revision or subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    run = dict(config={**vars(args), 'queries': args.queries.name}, client=platform.uname()._asdict(),
               commit=revision,
               results={})
    del run['client']['node']
    versions = [args.version] if args.version else list(VERSIONS)
    for v in versions:
        if not args.url:
            if not args.version and args.sample:
                if 'pagerank' in VERSIONS[v] and not engine.ranks:
                    continue
                if 'views' in VERSIONS[v] and not engine.views:
                    continue
            engine.set_version(v)
        result = evaluate(search, queries)
        result['weights'] = VERSIONS[v]
        result['top10_hits'] = sum(any(doc in truth for doc, _ in row['top'])
                                   for row, (_, truth) in zip(result['rows'], queries))
        run['results'][v] = result
        print(v, result['summary'])
    run['peak_rss_native'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    Path(args.output).write_text(json.dumps(run, indent=2))


if __name__ == '__main__':
    main()
