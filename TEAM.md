# How the engine works

Assignment 1 supplies the PageViews rule. scripts/build_pageviews.py sums column five by
numeric page ID across access methods for en.wikipedia. It streams the compressed file.
Assignment 2 demonstrated Porter stemming. We leave it out because the staff requires
unstemmed terms for all three field routes.

Assignment 3 supplies the regex, corpus stopwords, English NLTK stopwords and hash.
tokenizer.tokenize lowercases before matching. scripts/build_indices.word_count emits
one frequency per term and article. For links, terms uses the target ID. Sorting by
(term, ID) within each hash partition lets reduce_word_counts combine repeated links
without collecting every link on the driver. The new build retains rare words.
The old notebook kept only df above 50. This may miss rare names in body search.
Test coverage before deciding whether the cost of rebuilding is justified.

The staff MultiFileWriter stores four bytes of document ID and two of frequency,
big endian. Overflow raises an error rather than wrapping. If a full run encounters
a large anchor count, switch explicitly to binary presence for that field or widen
its format and retest. Locations hold file names and byte offsets. The reader
uses the file name relative to the selected field directory. This fixes the
duplicated path seen with relative output folders. scripts.prepare.calculate_df
uses consecutive offsets in insertion order and the size of the final block.
A location pickle must come from the same run as its blocks.

Assignment 4 supplies the ranking formulas. Engine.cosine uses tf divided by body
length times log10(N/df). scripts.prepare.prepare sums the squared weights over
the entire indexed vocabulary and takes the square root. The query uses count
times the same IDF. Dividing by query length would cancel in cosine normalization.
A query containing only zero-weight terms returns no cosine hits.
BM25 uses ln(1 + (N-df+0.5)/(df+0.5)), k1 of 1.5 and b of 0.75.
Each distinct query term contributes once to BM25. Engine.binary counts one match
per query term and document. Title and anchor routes return all matching titles.

Engine.rank adapts the weighted merge from Assignment 4. The title variant adds
three points per distinct title match. The anchor variant adds one more per anchor
match. The popularity variant adds 0.1 times the sum of log1p of each popularity value.
These are hypotheses. The sample lacks both popularity files. The evaluator skips variants that need missing files. The original graph job already produced a compressed rank file.
Use it after checking ID coverage. Do not recompute ranks just to change the file format.

The server holds dictionaries in memory and reads only matching lists from disk.
There is no result cache. Common words, Python object overhead and the size of
unlimited binary responses are the main performance risks. Measure full data
before choosing a VM. See experiments for raw runs. BM25 remains provisional.
