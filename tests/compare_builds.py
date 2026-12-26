"""Compare the Spark and Python builds on every posting in the course sample."""
import pickle
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from scripts.build_indices import distributed
from scripts.prepare import prepare
from search_backend import Engine

source, dest, reference = sys.argv[1:]
with open(source, 'rb') as f:
    pages = pickle.load(f)
spark = SparkSession.builder.master('local[6]').config('spark.ui.enabled', 'false').getOrCreate()
schema = 'id int, title string, text string, anchor_text array<struct<id:int,text:string>>'
spark.createDataFrame(pages, schema).repartition(8).write.parquet(dest + '/pages')
distributed(dest + '/pages', dest, ['docs', 'title', 'anchor', 'body'])
prepare(Path(dest))
a = Engine(reference, sample=True)
b = Engine(dest, sample=True)
assert a.titles == b.titles and a.lengths == b.lengths
assert all(abs(a.norms[d] - b.norms[d]) < 1e-10 for d in a.norms)
for field, index in a.indices.items():
    assert index.df == b.indices[field].df
    for word in index.df:
        assert list(a.postings(field, word)) == list(b.postings(field, word)), word
    print(field, len(index.df), sum(index.df.values()), 'OK')
