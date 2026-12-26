# Retrieval experiments

## Can we find a particular page?

The 2,000 pages in part15 barely overlap with the course judgments. Across
all 30 queries there is just one judged query and document pair in the sample.
The 24 tuning queries gave zero course quality for every variant in local.json.
We needed a different check to see whether changing the ranking had any effect.

We picked 12 pages and wrote a short description for each before comparing
rankings. Each query has one target in part15.tsv. For example, the query
"Margaret Atwood remote signature" should find LongPen. Run python -m
scripts.known_items with the part15 index to reproduce known_items.json.

| Ranking | First | Top ten | Mean reciprocal rank |
| --- | ---: | ---: | ---: |
| Body cosine | 9/12 | 12/12 | 0.833 |
| BM25 | 12/12 | 12/12 | 1.000 |
| BM25 + title | 12/12 | 12/12 | 1.000 |
| BM25 + title + anchor | 12/12 | 12/12 | 1.000 |

For "Syfy science fiction series", cosine ranked The Goddess of Ganymede
and Dropship above Warehouse 13. The first two pages had 49 and 37 indexed
tokens and matched only science and fiction. Warehouse 13 had 1,706 tokens
and matched all four terms. The two shared words accounted for a larger
fraction of the short pages' vectors. BM25 ranked Warehouse 13 first.

These descriptions come from the articles. They are easier than open-ended
queries and favor wording found in the body. BM25 already found all 12 pages
first, so this test cannot tell us whether title and link matches help
on a larger collection. The two popularity files were absent.

## Course evaluation

Place the staff judgments at data/queries_train.json. The split uses 24
queries for tuning and six for validation, shuffled with seed 2027.
Compare models on the same machine and collection. Check failures and
timeouts before interpreting a score.

```sh
python -m scripts.eval_engine part15 experiments/local.json --sample
python -m scripts.eval_engine full experiments/tune.json
python -m pip install matplotlib
python scripts/graphs.py experiments/tune.json
```

The variants add title matches, then incoming anchor matches. Compare PageRank
alone, views alone and both against the same title and anchor baseline.
The weights are in search_backend.py. Query labels are only read by the evaluator.

After selecting a version, set VERSION on the server and pass the same name
to the HTTP evaluation. For example, a server running bm25 would use

```sh
python -m scripts.eval_engine full experiments/heldout.json --split validation \
  --version bm25 --url http://HOST:8080
```

The notebook computes precision over returned items up to the cutoff.
AP@10 averages precision at relevant hits. The course quality score averages
the per-query harmonic mean of P@5 and F1@30. Neither is the reciprocal
rank used for the 12 descriptions. http.json is an earlier local HTTP run
on part15. Its timings include the request and response.

## Full Wikipedia run

We compared eight configurations on the 24 tuning queries on one
e2-standard-4. The timings cover retrieval inside the Python process.
The experiment used the recovered Assignment 3 body index, new title and
incoming link indexes, and both popularity files. See full-tune-summary.json.

| Ranking | Course quality | AP@10 | Mean seconds |
| --- | ---: | ---: | ---: |
| Body cosine | 0.158 | 0.390 | 1.018 |
| BM25 | 0.321 | 0.616 | 0.720 |
| BM25 + title | 0.402 | 0.703 | 0.732 |
| BM25 + title + anchor | 0.422 | 0.742 | 0.902 |
| Add PageRank | 0.435 | 0.756 | 1.477 |
| Add PageViews | 0.440 | 0.752 | 1.491 |
| Add both | 0.447 | 0.773 | 2.142 |
| Add both to the first 300 candidates | 0.447 | 0.773 | 0.875 |

The last two versions returned identical top tens for all 24 queries.
We chose the last version for the server. Set VERSION=rerank after both
popularity files are available. The peak RSS of the evaluation process
was 5.23 GiB.

The public HTTP check used six held-out queries and the selected model.
Mean AP@10 was 0.662 and mean course quality was 0.403. Requests averaged
0.988 seconds. The maximum was 1.518 seconds. All six requests succeeded.
