"""Finalize trusted shards on the VM. Reuse an existing body index if present."""
import csv
import gzip
import json
import pickle
import argparse
from collections import Counter
from math import log10, sqrt
from pathlib import Path

from inverted_index_gcp import InvertedIndex, BLOCK_SIZE, TUPLE_SIZE


def documents(root):
    if (root / 'docs.pkl').exists():
        yield from pickle.loads((root / 'docs.pkl').read_bytes())
    else:
        for part in sorted((root / 'docs').glob('part-*')):
            with part.open() as f:
                for line in f:
                    row = json.loads(line)
                    yield row['id'], row['title'], row['length']


def calculate_df(folder):
    index = InvertedIndex()
    for shard in sorted(folder.glob('*_posting_locs.pickle')):
        with shard.open('rb') as f:
            locations = pickle.load(f)
        # Use the next term offset or the final file size to recover each length.
        end = None
        for word, locs in reversed(list(locations.items())):
            last = Path(locs[-1][0]).name
            limit = end[1] if end and end[0] == last else (folder / last).stat().st_size
            size = (len(locs) - 1) * BLOCK_SIZE + limit - locs[0][1]
            if size <= 0 or size % TUPLE_SIZE or word in index.df:
                raise ValueError(word)
            index.df[word] = size // TUPLE_SIZE
            index.posting_locs[word] = locs
            end = Path(locs[0][0]).name, locs[0][1]
    if not index.df:
        raise ValueError(folder)
    index.write_index(folder, 'index')
    return index


def prepare_ranks(root):
    ranks = {}
    for part in (root / 'pr').glob('part-*.gz'):
        with gzip.open(part, 'rt') as f:
            for doc, score in csv.reader(f):
                ranks[int(doc)] = float(score)
    if not ranks:
        raise ValueError('No PageRank rows in pr/')
    with (root / 'pagerank.pkl').open('wb') as f:
        pickle.dump(ranks, f)


def prepare(root):
    titles, lengths = {}, {}
    for doc, title, length in documents(root):
        if doc in titles:
            raise ValueError(f'Duplicate document {doc}')
        titles[doc], lengths[doc] = title, length
    n = len(titles)
    if not n:
        raise ValueError('No document metadata')
    print('Documents', n)
    for field in ('title', 'anchor', 'body'):
        folder = root / field
        if not (folder / 'index.pkl').exists():
            calculate_df(folder)

    folder = root / 'body'
    index = InvertedIndex.read_index(folder, 'index')
    norms = Counter()
    for word, postings in index.posting_lists_iter(folder):
        idf = log10(n / index.df[word])
        for doc, tf in postings:
            norms[doc] += (tf / lengths[doc] * idf) ** 2
    for doc in norms:
        norms[doc] = sqrt(norms[doc])
    with (root / 'metadata.pkl').open('wb') as f:
        pickle.dump((titles, lengths, norms), f)
    if (root / 'pr').is_dir():
        prepare_ranks(root)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--only', choices=['pagerank', 'title', 'anchor'])
    args = parser.parse_args()
    if args.only == 'pagerank':
        prepare_ranks(args.root)
    elif args.only:
        calculate_df(args.root / args.only)
    else:
        prepare(args.root)
