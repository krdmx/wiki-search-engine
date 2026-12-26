import pickle
from collections import Counter
from math import log1p, log10, sqrt
from pathlib import Path

from inverted_index_gcp import InvertedIndex
from tokenizer import tokenize

# Each experiment changes one signal. The two popularity signals can be tested separately.
VERSIONS = {
    'cosine': {},
    'bm25': {},
    'title': {'title': 3},
    'anchor': {'title': 3, 'anchor': 1},
    'pagerank': {'title': 3, 'anchor': 1, 'pagerank': 0.1},
    'views': {'title': 3, 'anchor': 1, 'views': 0.1},
    'popularity': {'title': 3, 'anchor': 1, 'pagerank': 0.1, 'views': 0.1},
    'rerank': {'title': 3, 'anchor': 1, 'pagerank': 0.1, 'views': 0.1, 'candidates': 300},
}


class Engine:
    def __init__(self, root, version='bm25', sample=False):
        self.root = Path(root)
        with (self.root / 'metadata.pkl').open('rb') as f:
            self.titles, self.lengths, self.norms, *old_ranks = pickle.load(f)
        # Early sample builds included ranks in metadata.pkl.
        self.ranks = old_ranks[0] if old_ranks else {}
        if (self.root / 'pagerank.pkl').exists():
            with (self.root / 'pagerank.pkl').open('rb') as f:
                self.ranks = pickle.load(f)
        self.views = {}
        views_path = self.root / 'pageviews.pkl'
        if views_path.exists():
            with views_path.open('rb') as f:
                self.views = pickle.load(f)
        if not sample and (not self.ranks or not self.views):
            raise ValueError('Missing PageRank or PageViews')
        self.n = len(self.titles)
        self.avg_length = sum(self.lengths.values()) / self.n
        self.indices = {field: InvertedIndex.read_index(self.root / field, 'index')
                        for field in ('body', 'title', 'anchor')}
        self.set_version(version)

    def set_version(self, name):
        weights = VERSIONS[name]
        if 'pagerank' in weights and not self.ranks:
            raise ValueError('Missing PageRank')
        if 'views' in weights and not self.views:
            raise ValueError('Missing PageViews')
        self.version = name

    def postings(self, field, word):
        return self.indices[field].iter_postings(self.root / field, word)

    def binary(self, query, field):
        scores = Counter()
        for word in query:
            scores.update(doc for doc, _ in self.postings(field, word) if doc in self.titles)
        return scores

    def cosine(self, query):
        scores = Counter()
        squared = 0
        for word, count in query.items():
            df = self.indices['body'].df.get(word, 0)
            if not df or df == self.n:
                continue
            idf = log10(self.n / df)
            weight = count * idf
            squared += weight ** 2
            for doc, tf in self.postings('body', word):
                scores[doc] += weight * tf / self.lengths[doc] * idf
        query_norm = sqrt(squared)
        for doc in scores:
            scores[doc] /= query_norm * self.norms[doc]
        return scores

    def bm25(self, query, k1=1.5, b=0.75):
        scores = Counter()
        for word in query:
            df = self.indices['body'].df.get(word, 0)
            if not df:
                continue
            idf = log1p((self.n - df + 0.5) / (df + 0.5))
            for doc, tf in self.postings('body', word):
                factor = k1 * (1 - b + b * self.lengths[doc] / self.avg_length)
                scores[doc] += idf * tf * (k1 + 1) / (tf + factor)
        return scores

    def rank(self, query):
        if self.version == 'cosine':
            return self.cosine(query)
        scores = self.bm25(query)
        weights = VERSIONS[self.version]
        for field in ('title', 'anchor'):
            if field in weights:
                for doc, matches in self.binary(query, field).items():
                    scores[doc] += weights[field] * matches
        if 'candidates' in weights:
            scores = Counter(dict(scores.most_common(weights['candidates'])))
        for signal, values in [('pagerank', self.ranks), ('views', self.views)]:
            if signal in weights:
                for doc in scores:
                    scores[doc] += weights[signal] * log1p(values.get(doc, 0))
        return scores

    def search(self, text, field='main'):
        query = Counter(tokenize(text))
        if field in ('anchor', 'title'):
            hits = self.binary(query, field).most_common()
        elif field == 'body':
            hits = self.cosine(query).most_common(100)
        else:
            hits = self.rank(query).most_common(100)
        return [(str(doc), self.titles[doc]) for doc, score in hits]
