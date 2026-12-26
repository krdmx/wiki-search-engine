import bz2
import pickle
import sys
from collections import Counter


def pageviews(lines):
    counts = Counter()
    for line in lines:
        parts = line.split(maxsplit=5)
        if (len(parts) >= 5 and parts[0] == 'en.wikipedia'
                and parts[2].isdecimal() and parts[4].isdecimal()):
            counts[int(parts[2])] += int(parts[4])
    return counts


if __name__ == '__main__':
    with bz2.open(sys.argv[1], 'rt', errors='replace') as f:
        counts = pageviews(f)
    with open(sys.argv[2], 'wb') as f:
        pickle.dump(counts, f)
