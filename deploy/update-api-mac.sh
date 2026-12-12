#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar --exclude=.git --exclude=.env --exclude=node_modules --exclude=.next --exclude=__pycache__ --exclude=.venv -czf "$work/api-source.tar.gz" .
scp "$work/api-source.tar.gz" root@168.113.168.142:/opt/ogenius-automation/api-source.tar.gz
ssh -o ServerAliveInterval=30 root@168.113.168.142 'cd /opt/ogenius-automation && tar -xzf api-source.tar.gz && docker cp backend/app/api/instagram_webhook.py ogenius-automation-api-1:/app/app/api/instagram_webhook.py && docker restart ogenius-automation-api-1 >/dev/null && for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do status=$(docker inspect -f "{{.State.Health.Status}}" ogenius-automation-api-1); if [ "$status" = healthy ]; then echo "API healthy"; exit 0; fi; sleep 2; done; echo "API не стал healthy"; exit 1'
