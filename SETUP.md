# Building the full index

The source Parquet files need id, title, text and anchor_text. Each link contains
the target ID and its label. The local integration test uses Java 17 and PySpark 3.5.5.

```sh
python -m pip install pyspark==3.5.5
python -m tests.spark_check
```

On a Spark cluster with the GCS connector, install google-cloud-storage on each
worker. Use a fresh output prefix and disable speculative tasks because each
partition writes its own files.

```sh
spark-submit --conf spark.speculation=false --py-files tokenizer.py,inverted_index_gcp.py \
  scripts/build_indices.py 'gs://SOURCE/multistream*.parquet' gs://OUTPUT/run1
```

To reuse a verified body index, add --fields docs title anchor. Check that the
old index uses the same document IDs, tokenizer and six-byte posting format.
The Assignment 3 index retained words appearing in more than 50 articles.
The saved metadata also referenced incomplete postings in 112 blocks.
On a local copy, run `python -m scripts.repair_body artifacts/body body-fixed.pkl`
to write a new metadata file. Verify the output before using it as body/index.pkl.
The original GCS objects can stay as they are. Recompute body norms after
replacing the metadata.

Copy docs, body, title and anchor under artifacts on the VM. For each newly
built field, check that all 124 location files and their binary blocks arrived.
If reusing the body index, put index.pkl and its blocks in artifacts/body.
Use only trusted files. Copy the compressed PageRank CSV files into artifacts/pr.
Use the August 2021 user dump for page views.

```sh
python -m scripts.prepare artifacts
python -m scripts.build_pageviews pageviews-202108-user.bz2 artifacts/pageviews.pkl
```

Changing ranking weights requires only a restart. Replace a rebuilt field as
a whole directory so an old index.pkl cannot point to new blocks. Run
python -m scripts.prepare artifacts --only title or --only anchor to update one
dictionary. Use --only pagerank to import a new CSV. A change to body weights
in the TF-IDF formula requires recalculating norms with the full prepare command.

## Serving

The temporary connectivity check uses the original staff frontend. Run
bash scripts/make_smoke.sh /path/to/staff/search_frontend.py and extract
wiki-smoke.tgz in Cloud Shell. PROJECT=your-project bash run_frontend_in_gcp.sh
creates a billable temporary VM, opens TCP 8080 and removes the test resources
on exit. Check the instance, firewall and address lists afterwards.

For a persistent server use startup_script_gcp.sh on a Debian VM with a
reserved regional address. Scope the TCP 8080 rule to its network tag.
Copy the four root Python files and artifacts into /opt/wiki. The service user
needs read access. Set VERSION in /etc/wiki.env and restart with
sudo systemctl restart wiki. Use journalctl -u wiki to check startup.
Verify all routes externally after reboot and check memory and disk usage.

To stop the server use gcloud compute instances stop NAME --zone ZONE.
Disks and reserved addresses can still incur charges. Back up the index
before removing the VM, its disks, the address and the dedicated rule.
