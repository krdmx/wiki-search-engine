"""Run the Spark build on a small Parquet file without GCP."""
import tempfile
from pathlib import Path

from pyspark.sql import SparkSession
from scripts.build_indices import distributed
from scripts.prepare import prepare
from search_backend import Engine

spark = SparkSession.builder.master('local[2]').config('spark.ui.enabled', 'false').getOrCreate()
with tempfile.TemporaryDirectory() as folder:
    source = folder + '/pages'
    output = folder + '/index'
    rows = [(1, 'Alpha', 'fox fox red', [(2, 'fox fox')]),
            (2, 'Beta', 'green', []),
            (3, 'Gamma', 'yellow', [(2, 'fox')])]
    schema = 'id int, title string, text string, anchor_text array<struct<id:int,text:string>>'
    spark.createDataFrame(rows, schema).write.parquet(source)
    distributed(source, output, ['docs', 'title', 'body', 'anchor'], partitions=2)
    prepare(Path(output))
    engine = Engine(output, sample=True)
    assert list(engine.postings('anchor', 'fox')) == [(2, 3)]
    assert engine.search('fox', 'anchor') == [('2', 'Beta')]
    assert engine.search('fox', 'body') == [('1', 'Alpha')]
    assert engine.search('gamma', 'title') == [('3', 'Gamma')]
    print('Spark Parquet test passed')
