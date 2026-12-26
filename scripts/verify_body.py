"""Read a local body index in file order and report malformed posting lists."""
import json
import sys
from pathlib import Path

from inverted_index_gcp import InvertedIndex

root = Path(sys.argv[1])
index = InvertedIndex.read_index(root, 'index')
bad = dict(index.check_postings(root))
print('Checked', len(index.df), 'invalid', len(bad))
Path(sys.argv[2]).write_text(json.dumps(bad, ensure_ascii=False, indent=2))
