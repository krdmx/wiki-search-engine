import os
import gzip
import tempfile
import unittest
from collections import Counter
from math import log, sqrt
from pathlib import Path
from unittest.mock import patch

import inverted_index_gcp as ii
from scripts.build_indices import sample
from scripts.build_pageviews import pageviews
from scripts.prepare import prepare, prepare_ranks
from scripts.metrics import average_precision, precision_at_k
from tokenizer import tokenize
from search_backend import Engine, VERSIONS


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name) / 'index'
        sample([(1, 'Blue Blue', 'blue blue red', [(2, 'fish fish')]),
                (2, 'Blue Fish', 'green', [(1, 'fish')]),
                (3, 'Lake', 'white', [(2, 'fish blue')])], root)
        prepare(root)
        with patch.dict(os.environ, INDEX_DIR=str(root), SAMPLE='1'):
            from search_frontend import app, engine
        cls.client = app.test_client()
        cls.e = engine
        engine.views, engine.ranks = {2: 4}, {1: 0.25}

    def test_tokenizer(self):
        self.assertEqual(tokenize("THE Cat-cat links History ab Cats"), ['cat-cat', 'cats'])

    def test_scores(self):
        q = Counter(['blue'])
        self.assertAlmostEqual(self.e.cosine(q)[1], 2 / sqrt(5))

    def test_bm25(self):
        # N=3, df=1, tf=2, length=3 and mean length=5/3.
        expected = log(1 + 2.5 / 1.5) * 5 / 4.4
        self.assertAlmostEqual(self.e.bm25(Counter(['blue']))[1], expected)

    def test_fixed_routes(self):
        paths = ['/search_' + field + '?query=blue+fish' for field in ('body', 'title', 'anchor')]
        original = [self.client.get(path).json for path in paths]
        self.addCleanup(self.e.set_version, self.e.version)
        for version in VERSIONS:
            self.e.set_version(version)
            self.assertEqual(original, [self.client.get(path).json for path in paths])

    def test_popularity(self):
        self.addCleanup(self.e.set_version, self.e.version)
        query = Counter(['fish'])
        self.e.set_version('anchor')
        baseline = self.e.rank(query)
        self.e.set_version('pagerank')
        self.assertAlmostEqual(self.e.rank(query)[1] - baseline[1], .1 * log(1.25))
        self.e.set_version('views')
        self.assertAlmostEqual(self.e.rank(query)[2] - baseline[2], .1 * log(5))
        with patch.object(self.e, 'views', {}):
            with self.assertRaises(ValueError):
                self.e.set_version('popularity')

    def test_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'many'
            pages = [(i, 'Blue Blue', 'blue', [(i, 'blue')]) for i in range(1, 106)]
            sample(pages + [(106, 'Red', 'red', [])], root)
            prepare(root)
            with patch('search_frontend.engine', Engine(root, sample=True)):
                for route, limit in [('search', 100), ('search_body', 100),
                                     ('search_title', 105), ('search_anchor', 105)]:
                    hits = self.client.get('/' + route + '?query=blue+blue').json
                    self.assertEqual(len(hits), limit)
                    self.assertEqual(len(set(doc for doc, _ in hits)), limit)

    def test_anchor(self):
        self.assertEqual(list(self.e.postings('anchor', 'fish')), [(1, 1), (2, 3)])
        self.assertEqual(self.e.indices['anchor'].df['fish'], 2)

    def test_get(self):
        for route in ('search', 'search_body', 'search_title', 'search_anchor'):
            for query in ('', 'the and', 'unseen'):
                self.assertEqual(self.client.get('/' + route, query_string={'query': query}).json, [])
            expected = '2' if route in ('search_title', 'search_anchor') else '1'
            self.assertEqual(self.client.get('/' + route + '?query=blue+blue+fish').json[0][0], expected)

    def test_post(self):
        for path, expected in [('pagerank', [.25, 0., 0., .25]), ('pageview', [0, 4, 0, 0])]:
            self.assertEqual(self.client.post('/get_' + path, json=['1', 2, 77, 1]).json, expected)

    def test_views(self):
        self.assertEqual(pageviews(['en.wikipedia a 2 web 3', 'en.wikipedia b 2 web 5',
                                    'en.wikipedia c null web 1']), {2: 8})

    def test_blocks(self):
        with tempfile.TemporaryDirectory() as root, patch.object(ii, 'BLOCK_SIZE', 12):
            pl = [(i, 65535) for i in range(1, 6)]
            ii.InvertedIndex.write_a_posting_list((0, [('a', [(0, 1)]), ('b', pl)]), root)
            from scripts.prepare import calculate_df
            with patch('scripts.prepare.BLOCK_SIZE', 12):
                index = calculate_df(Path(root))
            index.posting_locs['b'] = [('old/' + f, pos) for f, pos in index.posting_locs['b']]
            self.assertEqual(index.read_a_posting_list(root, 'b'), pl)

    def test_update_ranks(self):
        root = self.e.root
        (root / 'pr').mkdir(exist_ok=True)
        metadata = (root / 'metadata.pkl').read_bytes()
        with gzip.open(root / 'pr/part-0.csv.gz', 'wt') as f:
            f.write('1,2.75\n')
        prepare_ranks(root)
        self.assertEqual(Engine(root, sample=True).ranks, {1: 2.75})
        self.assertEqual((root / 'metadata.pkl').read_bytes(), metadata)

    def test_metrics(self):
        self.assertEqual(average_precision(['1'], ['1','2'], 10), 1)
        self.assertEqual(precision_at_k(['1'], ['1','2'], 10), .5)

    def test_large_anchor_count(self):
        from scripts.build_indices import partition_postings_and_write
        from scripts.prepare import calculate_df
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'anchor'
            folder.mkdir()
            rows = [(('fox', 2), 65000), (('fox', 2), 536), (('fox', 3), 1)]
            list(partition_postings_and_write(0, rows, folder))
            index = calculate_df(folder)
            self.assertEqual(index.read_a_posting_list(folder, 'fox'), [(2, 65535), (3, 1)])

    def test_block_audit(self):
        from scripts.audit_blocks import audit_blocks
        index = ii.InvertedIndex({1: ['fox', 'bear']})
        index.posting_locs = {'fox': [('old/0.bin', 0)], 'bear': [('0.bin', 6)]}
        self.assertEqual(audit_blocks(index, {'0.bin': 12}), {})
        self.assertIn('0.bin', audit_blocks(index, {'0.bin': 6}))
        index.posting_locs['bear'] = [('0.bin', 0)]
        self.assertIn('0.bin', audit_blocks(index, {'0.bin': 12}))

    def test_damaged_lists(self):
        with tempfile.TemporaryDirectory() as root:
            ii.InvertedIndex.write_a_posting_list(
                (0, [('red', [(7, 3), (2, 1)]), ('fox', [(5, 2)])]), root)
            from scripts.prepare import calculate_df
            index = calculate_df(Path(root))
            block = Path(root) / '0_000.bin'
            block.write_bytes(block.read_bytes()[:-6])
            self.assertEqual(dict(index.check_postings(root)), {'red': 'order', 'fox': 'short'})

    def test_repair_legacy_metadata(self):
        from scripts.repair_body import repair
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            index = ii.InvertedIndex({1: ['fox', 'bear']})
            index.posting_locs = {'fox': [('0_000.bin', 0)], 'bear': [('0_000.bin', 6)]}
            index.write_index(folder, 'index')
            (folder / '0_000.bin').write_bytes(ii.POSTING.pack(1, 1))
            self.assertEqual(repair(folder, folder / 'repaired.pkl'), ['bear'])
            fixed = ii.InvertedIndex.read_index(folder, 'repaired')
            self.assertEqual(fixed.read_a_posting_list(folder, 'fox'), [(1, 1)])
            self.assertEqual(ii.InvertedIndex.read_index(folder, 'index').df['bear'], 1)
