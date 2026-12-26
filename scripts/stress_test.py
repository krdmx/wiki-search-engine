"""Measure a frequent term on a synthetic index without copying Wikipedia."""
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter

from inverted_index_gcp import InvertedIndex
from scripts.prepare import calculate_df
from search_backend import Engine

count = int(sys.argv[1])
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / 'body').mkdir()
    folder = root / 'body'
    postings = ((i, 1 + i % 7) for i in range(count))
    InvertedIndex.write_a_posting_list((0, [('example', postings)]), folder)
    index = calculate_df(folder)
    assert index.df['example'] == count
    # Use the same scorer, with a fixed length for every synthetic article.
    class Sample:
        n = count * 3
        avg_length = 250
        lengths = [250] * count
        indices = {'body': index}
        def postings(self, field, word):
            return index.iter_postings(folder, word)

    start = perf_counter()
    hits = Engine.bm25(Sample(), Counter(['example'])).most_common(100)
    assert hits[0][0] == 6
    print(count, 'postings', round(perf_counter() - start, 3), 'seconds')
