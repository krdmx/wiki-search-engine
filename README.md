# Wikipedia search

The Flask app searches a local copy of the English Wikipedia index. The default
ranking is BM25. Set VERSION to change how the main search combines signals.

## Run locally

Use a Python virtual environment. The small example uses the course file
part15_preprocessed.pkl. Use a new directory for the first build.

```sh
python -m pip install -r requirements.txt
python -m scripts.build_indices /path/to/part15_preprocessed.pkl artifacts
python -m scripts.prepare artifacts
SAMPLE=1 python search_frontend.py
```

Once the files exist, only the last command is needed. SAMPLE allows the app
to start without PageRank or PageViews. For a complete index, omit SAMPLE
and set INDEX_DIR to the local directory containing the files. The
[final index](https://storage.googleapis.com/wiki-search-67-final-index/) includes
the three posting indexes and the metadata needed to run the service. The
deployed configuration uses VERSION=rerank.

```sh
curl 'http://127.0.0.1:8080/search?query=science+museum'
curl -H 'Content-Type: application/json' -d '[1,5,8]' http://127.0.0.1:8080/get_pagerank
```

| Route | Result |
| --- | --- |
| GET /search | Up to 100 articles using the selected ranking |
| GET /search_body | Up to 100 articles by body TF-IDF cosine similarity |
| GET /search_title | All title matches by distinct query terms |
| GET /search_anchor | All incoming link matches by distinct query terms |
| POST /get_pagerank | PageRank scores in request order |
| POST /get_pageview | August 2021 views in request order |

GET routes take a query parameter and return pairs of string IDs and titles.
POST routes take an array of IDs. Missing IDs get zero.

## Code

- search_frontend.py handles requests. search_backend.py reads the relevant
  posting lists and scores articles.
- tokenizer.py contains the Assignment 3 tokenizer and stopwords.
- inverted_index_gcp.py reads and writes the course binary format.
- scripts/build_indices.py groups terms by article. scripts/prepare.py builds
  the term dictionaries and calculates document norms.
- scripts/build_pageviews.py sums monthly views by article ID.
- scripts/eval_engine.py measures retrieval quality and time. scripts/metrics.py
  contains the functions from the course notebook.

## Tests and experiments

```sh
python -m unittest discover -s tests
python -m scripts.known_items
```

The second command uses the part15 sample. See [experiment notes](experiments/README.md)
for the queries, results and full evaluation commands. See [indexing and deployment](SETUP.md)
for the Spark build and server setup.
