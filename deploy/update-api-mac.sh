#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar --exclude=.git --exclude=.env --exclude=node_modules --exclude=.next --exclude=__pycache__ --exclude=.venv -czf "$work/api-source.tar.gz" .
scp "$work/api-source.tar.gz" root@168.113.168.142:/opt/ogenius-automation/api-source.tar.gz
ssh -o ServerAliveInterval=30 root@168.113.168.142 'cd /opt/ogenius-automation && tar -xzf api-source.tar.gz && docker compose -f compose.yaml -f compose.prod.yaml up -d --no-deps --build --wait api'
