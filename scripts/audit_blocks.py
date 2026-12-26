"""Check every term boundary without downloading the corpus."""
from collections import defaultdict
from pathlib import Path

from inverted_index_gcp import BLOCK_SIZE, TUPLE_SIZE


def audit_blocks(index, sizes):
    if set(index.df) != set(index.posting_locs):
        raise ValueError('Posting locations and vocabulary differ')
    spans = defaultdict(list)
    errors = {}
    for word, locations in index.posting_locs.items():
        remaining = index.df[word] * TUPLE_SIZE
        if not locations:
            raise ValueError(f'No locations for {word}')
        for filename, start in locations:
            name = Path(filename).name
            count = min(BLOCK_SIZE - start, remaining)
            if start < 0 or start % TUPLE_SIZE or count <= 0:
                errors[name] = f'Invalid offset for {word}'
            spans[name].append((start, start + count))
            remaining -= count
        if remaining:
            errors[name] = f'Short posting for {word}'
    for name, ranges in spans.items():
        end = 0
        for start, stop in sorted(ranges):
            if start != end:
                errors[name] = f'Gap or overlap at {start}, expected {end}'
                break
            end = stop
        if end != sizes.get(name):
            errors.setdefault(name, f'Expected {end} bytes, found {sizes.get(name)}')
    for name in sizes.keys() - spans.keys():
        errors[name] = 'Unreferenced block'
    return errors


if __name__ == '__main__':
    import pickle
    import sys
    with open(sys.argv[1], 'rb') as f:
        index = pickle.load(f)
    with open(sys.argv[2], 'rb') as f:
        sizes = pickle.load(f)
    errors = audit_blocks(index, sizes)
    print('Affected blocks', len(errors))
    print('Partitions', sorted({f.split('_')[0] for f in errors}))
    for item in list(errors.items())[:5]:
        print(*item)
