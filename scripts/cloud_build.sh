#!/bin/bash
# Run from the project root in Cloud Shell.
set -euo pipefail
: "${PROJECT:?}" "${SOURCE:?}" "${DEST:?}"
region=us-central1
name=wiki-build-$(date +%s)
gcp() { gcloud --quiet --project="$PROJECT" "$@"; }

gcp storage cp tokenizer.py inverted_index_gcp.py scripts/build_indices.py "gs://$DEST/code/$name/"
gcp dataproc clusters create "$name" --region="$region" \
    --master-machine-type=e2-standard-4 --worker-machine-type=e2-standard-4 \
    --num-workers=2 --master-boot-disk-size=100GB --worker-boot-disk-size=100GB \
    --master-boot-disk-type=pd-standard --worker-boot-disk-type=pd-standard \
    --max-age=3h --max-idle=15m --image-version=2.2-debian12
cleanup() { gcp dataproc clusters delete "$name" --region="$region"; }
trap cleanup EXIT

code="gs://$DEST/code/$name"
output="gs://$DEST/$name"
gcp dataproc jobs submit pyspark "$code/build_indices.py" --cluster="$name" --region="$region" \
    --py-files="$code/tokenizer.py,$code/inverted_index_gcp.py" \
    --properties=spark.speculation=false,spark.executor.cores=2,spark.executor.memoryOverhead=1536m \
    -- "gs://$SOURCE/multistream*.parquet" "$output" --fields docs title anchor
gcp storage ls "$output/docs/_SUCCESS"
for field in title anchor; do
    count=$(gcp storage ls "$output/$field/*_posting_locs.pickle" | wc -l)
    echo "$field $count"
    test "$count" -eq 124
done
echo "Completed $output"
