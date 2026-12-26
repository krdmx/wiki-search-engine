"""Verify Assignment 3 in small batches on the cluster's primary node."""
import json
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from inverted_index_gcp import InvertedIndex, get_bucket


def check_shard(index):
    files = {name for locations in index.posting_locs.values() for name, _ in locations}
    with tempfile.TemporaryDirectory() as folder:
        for name in files:
            blob = bucket.blob('postings_gcp/' + name)
            blob.download_to_filename(Path(folder) / Path(name).name, timeout=30)
        return list(index.check_postings(folder))


source, destination = sys.argv[1:]
bucket = get_bucket(source)
body = InvertedIndex.read_index('postings_gcp', 'index', source)
shards = defaultdict(InvertedIndex)
for word, locations in body.posting_locs.items():
    part = locations[0][0].split('_')[0]
    shards[part].df[word] = body.df[word]
    shards[part].posting_locs[word] = locations

errors = []
with ThreadPoolExecutor(max_workers=6) as pool:
    for i, result in enumerate(pool.map(check_shard, shards.values()), 1):
        errors.extend(result)
        if i % 10 == 0:
            print('Checked shards', i, flush=True)
print('Invalid lists', len(errors), 'out of', len(body.df))
get_bucket(destination).blob('checks/body-errors.json').upload_from_string(json.dumps(errors))
