#!/bin/bash
# Temporary smoke test only. Use a fresh name for each run.
set -eu
: "${PROJECT:?Set PROJECT}"
name=wiki-smoke-$(date +%s)
zone=us-central1-c
region=us-central1
compute() { gcloud --quiet --project="$PROJECT" compute "$@"; }
cleanup() {
    set +e
    if test -n "${vm:-}"; then compute instances delete "$name" --zone="$zone"; fi
    if test -n "${rule:-}"; then compute firewall-rules delete "$name"; fi
    if test -n "${ip:-}"; then compute addresses delete "$name" --region="$region"; fi
}
trap cleanup EXIT
compute addresses create "$name" --region="$region"
ip=$(compute addresses describe "$name" --region="$region" --format='value(address)')
compute firewall-rules create "$name" --allow=tcp:8080 --target-tags="$name" --source-ranges=0.0.0.0/0
rule=1
compute instances create "$name" --zone="$zone" --machine-type=e2-micro \
    --address="$ip" --tags="$name" --boot-disk-type=pd-standard --boot-disk-size=10GB \
    --image-family=debian-12 --image-project=debian-cloud --no-service-account --no-scopes \
    --max-run-duration=30m --instance-termination-action=DELETE \
    --metadata-from-file=startup-script=smoke-start.sh
vm=1
for attempt in $(seq 1 60); do
    if curl -fsS --max-time 4 "http://$ip:8080/search?query=hello"; then
        for route in search_body search_title search_anchor; do
            curl -fsS --max-time 4 "http://$ip:8080/$route?query=hello"
        done
        for route in get_pagerank get_pageview; do
            curl -fsS --max-time 4 -H 'Content-Type: application/json' -d '[1]' "http://$ip:8080/$route"
        done
        echo SMOKE_OK
        exit 0
    fi
    sleep 6
done
exit 1
