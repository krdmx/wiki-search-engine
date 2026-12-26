#!/bin/bash
set -eu
apt-get update -q
apt-get install -y python3-venv
python3 -m venv /opt/wiki-env
/opt/wiki-env/bin/pip install Flask gunicorn
mkdir -p /opt/wiki
cat >/etc/systemd/system/wiki.service <<'UNIT'
[Unit]
After=network.target
[Service]
WorkingDirectory=/opt/wiki
User=nobody
EnvironmentFile=-/etc/wiki.env
ExecStart=/opt/wiki-env/bin/gunicorn --workers 1 --threads 4 --timeout 40 --bind 0.0.0.0:8080 search_frontend:app
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable wiki
if test -f /opt/wiki/search_frontend.py; then systemctl start wiki; fi
