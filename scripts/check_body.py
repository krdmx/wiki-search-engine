"""Check trusted Assignment 3 metadata and read sample postings from GCS."""
import resource
import sys
from scripts.audit_blocks import audit_blocks
from pathlib import Path

from inverted_index_gcp import InvertedIndex, get_bucket

bucket_name, folder = sys.argv[1:3]
bucket = get_bucket(bucket_name)
index = InvertedIndex.read_index(folder, 'index', bucket_name)
blobs = bucket.list_blobs(prefix=folder + '/', page_size=200,
                          fields='items(name,size),nextPageToken', timeout=12)
sizes = {Path(blob.name).name: blob.size for blob in blobs if blob.name.endswith('.bin')}
print('blocks', len(sizes), 'bytes', sum(sizes.values()), 'largest', max(sizes.values()))
print('terms', len(index.df), 'df range', min(index.df.values()), max(index.df.values()))
print('peak RSS (Linux KiB)', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
errors = audit_blocks(index, sizes)
for name, error in list(errors.items())[:5]:
    print(name, error)
if errors:
    raise SystemExit(f'{len(errors)} inconsistent blocks')
