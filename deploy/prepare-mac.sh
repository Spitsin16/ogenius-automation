#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

test -f .env || { echo "Не найден .env"; exit 1; }
docker compose -f compose.yaml -f compose.webhook.yaml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$work/database.dump"
docker compose -f compose.yaml -f compose.webhook.yaml exec -T api python -c 'import sys, tarfile; t=tarfile.open(fileobj=sys.stdout.buffer, mode="w|gz"); t.add("/app/uploads", arcname="uploads"); t.close()' > "$work/images.tar.gz"
tar --exclude=.git --exclude=.env --exclude=node_modules --exclude=.next --exclude=__pycache__ --exclude=.venv -czf "$work/source.tar.gz" .
cp .env "$work/.env"
tar -C "$work" -czf "$work/transfer.tar.gz" source.tar.gz database.dump images.tar.gz .env

ssh root@168.113.168.142 'mkdir -p /opt/ogenius-automation && chmod 700 /opt/ogenius-automation'
scp "$work/transfer.tar.gz" root@168.113.168.142:/opt/ogenius-automation/transfer.tar.gz
echo "Файлы перенесены в /opt/ogenius-automation/transfer.tar.gz"
