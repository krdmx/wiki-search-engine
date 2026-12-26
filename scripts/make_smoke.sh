#!/bin/bash
set -eu
# Pass the original staff frontend, which has no data dependencies.
test -f "$1"
cp startup_script_gcp.sh smoke-start.sh
echo "cat >/opt/wiki/search_frontend.py <<'PY'" >> smoke-start.sh
sed 's/debug=True/debug=False/' "$1" >> smoke-start.sh
printf '\nPY\nsystemctl start wiki\n' >> smoke-start.sh
COPYFILE_DISABLE=1 tar -czf wiki-smoke.tgz run_frontend_in_gcp.sh smoke-start.sh
