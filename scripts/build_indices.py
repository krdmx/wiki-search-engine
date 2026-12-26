"""Build posting shards from Parquet with Spark or a small trusted course pickle."""
import argparse
import hashlib
import pickle
from collections import Counter
from itertools import groupby
from pathlib import Path

from inverted_index_gcp import InvertedIndex
from tokenizer import tokenize


def token2bucket_id(token):
    return int(hashlib.blake2b(token.encode(), digest_size=5).hexdigest(), 16) % 124


def word_count(text, doc):
    return [((word, int(doc)), tf) for word, tf in Counter(tokenize(text)).items()]


def terms(row, field):
    doc, title, text, links = row
    if field == 'anchor':
        for target, label in links or []:
            if target is not None:
                yield from word_count(label, target)
    else:
        yield from word_count(text if field == 'body' else title, doc)


def reduce_word_counts(items):
    # Keys are sorted by term and target. Sum repeated incoming links.
    for (_, doc), group in groupby(items, key=lambda pair: pair[0]):
        yield doc, sum(tf for key, tf in group)


def partition_postings_and_write(part, rows, folder, bucket=None):
    def postings():
        for word, group in groupby(rows, key=lambda pair: pair[0][0]):
            counts = reduce_word_counts(group)
            if Path(folder).name == 'anchor':
                # Only presence matters for binary search. Keep large counts positive.
                counts = ((doc, min(tf, 65535)) for doc, tf in counts)
            yield word, counts
    InvertedIndex.write_a_posting_list((part, postings()), folder, bucket)
    yield part


def metadata(row):
    return int(row[0]), row[1], len(tokenize(row[2]))


def sample(pages, root):
    root = Path(root)
    root.mkdir(parents=True)
    with (root / 'docs.pkl').open('wb') as f:
        pickle.dump(list(map(metadata, pages)), f)
    for field in ('body', 'title', 'anchor'):
        (root / field).mkdir()
        pairs = sorted(pair for row in pages for pair in terms(row, field))
        list(partition_postings_and_write(0, pairs, root / field))


def distributed(source, output, fields, partitions=124):
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.appName('Wiki index').getOrCreate()
    frame = spark.read.parquet(source)
    bucket, prefix = None, output
    if output.startswith('gs://'):
        bucket, prefix = output[5:].split('/', 1)
    for field in fields:
        if field == 'docs':
            docs = frame.select('id', 'title', 'text').rdd.map(metadata)
            docs.toDF(['id', 'title', 'length']).write.json(output + '/docs')
            continue
        if field == 'anchor':
            links = frame.select('anchor_text').rdd.flatMap(lambda row: row[0] or [])
            pairs = links.filter(lambda link: link[0] is not None).flatMap(
                lambda link: word_count(link[1], link[0]))
        else:
            column = 'text' if field == 'body' else 'title'
            pairs = frame.select('id', column).rdd.flatMap(lambda row: word_count(row[1], row[0]))
        if not bucket:
            (Path(prefix) / field).mkdir(parents=True)
        ordered = pairs.repartitionAndSortWithinPartitions(
            partitions, lambda key: token2bucket_id(key[0]))
        parts = ordered.mapPartitionsWithIndex(
            lambda i, rows: partition_postings_and_write(i, rows, prefix + '/' + field, bucket)
        ).collect()
        assert len(parts) == partitions
    spark.stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    parser.add_argument('output')
    parser.add_argument('--fields', nargs='+', default=['docs', 'title', 'anchor', 'body'],
                        choices=['docs', 'title', 'anchor', 'body'])
    args = parser.parse_args()
    if not args.source.endswith('.pkl'):
        distributed(args.source, args.output, args.fields)
    else:
        with open(args.source, 'rb') as f:
            sample(pickle.load(f), args.output)
