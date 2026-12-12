#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar --exclude=.git --exclude=.env --exclude=node_modules --exclude=.next --exclude=__pycache__ --exclude=.venv -czf "$work/login-source.tar.gz" .
scp "$work/login-source.tar.gz" root@168.113.168.142:/opt/ogenius-automation/login-source.tar.gz
ssh -o ServerAliveInterval=30 root@168.113.168.142 'cd /opt/ogenius-automation && tar -xzf login-source.tar.gz && bash deploy/update-login-vps.sh'
