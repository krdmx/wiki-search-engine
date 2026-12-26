"""Write a copy of the legacy metadata with unreadable terms removed."""
import argparse
import pickle
from pathlib import Path

from inverted_index_gcp import BLOCK_SIZE, TUPLE_SIZE, InvertedIndex
from scripts.audit_blocks import audit_blocks


def repair(folder, output):
    index = InvertedIndex.read_index(folder, 'index')
    sizes = {p.name: p.stat().st_size for p in folder.glob('*.bin')}
    skipped = []
    for word, locations in list(index.posting_locs.items()):
        remaining = index.df[word] * TUPLE_SIZE
        for filename, offset in locations:
            available = sizes.get(Path(filename).name, 0)
            count = min(BLOCK_SIZE - offset, remaining)
            if offset < 0 or offset % TUPLE_SIZE or count <= 0 or offset + count > available:
                break
            remaining -= count
        if remaining:
            skipped.append(word)
            del index.df[word], index.posting_locs[word]
    errors = audit_blocks(index, sizes)
    if errors:
        raise ValueError(f'{len(errors)} blocks still disagree with the metadata')
    with output.open('xb') as f:
        pickle.dump(index, f)
    return skipped


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    skipped = repair(args.folder, args.output)
    print('Removed', len(skipped), 'unreadable terms')
