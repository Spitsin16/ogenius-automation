#!/usr/bin/env bash
set -euo pipefail

cd /opt/ogenius-automation
umask 077
for file in migration/server.env migration/database.dump migration/images.tar.gz compose.standalone.yaml deploy/standalone.Caddyfile; do
    test -f "$file" || { echo "Missing $file" >&2; exit 1; }
done
if docker volume inspect ogenius-automation_postgres-data >/dev/null 2>&1; then
    echo 'Existing database volume found; refusing to overwrite it.' >&2
    exit 1
fi

install -m 600 migration/server.env .env
python3 - <<'PY'
from pathlib import Path

path = Path('.env')
updates = {
    'API_PORT': '18001',
    'WEB_PORT': '13001',
    'PUBLIC_ASSET_BASE_URL': 'https://automation.vokiri.ru/automation',
    'INSTAGRAM_LIVE_SEND': 'false',
}
lines = path.read_text().splitlines()
present = set()
for index, line in enumerate(lines):
    key = line.partition('=')[0]
    if key in updates:
        lines[index] = f'{key}={updates[key]}'
        present.add(key)
lines.extend(f'{key}={value}' for key, value in updates.items() if key not in present)
path.write_text('\n'.join(lines) + '\n')
path.chmod(0o600)
PY

compose=(docker compose -f compose.yaml -f compose.standalone.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" up -d --wait db redis
"${compose[@]}" exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-acl' < migration/database.dump
"${compose[@]}" exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
UPDATE scenarios
SET opening_image_url = regexp_replace(
    opening_image_url,
    '^https://(vokiri[.]ru/automation|[a-z0-9-]+[.]trycloudflare[.]com)/assets/([0-9a-f]{32}[.](jpg|png|webp))$',
    'https://automation.vokiri.ru/automation/assets/\2'
)
WHERE opening_image_url ~ '^https://(vokiri[.]ru/automation|[a-z0-9-]+[.]trycloudflare[.]com)/assets/[0-9a-f]{32}[.](jpg|png|webp)$';
SQL
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --build --wait
"${compose[@]}" exec -T api python -c 'import sys, tarfile; t=tarfile.open(fileobj=sys.stdin.buffer, mode="r|gz"); t.extractall("/app", filter="data"); t.close()' < migration/images.tar.gz

"${compose[@]}" ps
curl --fail --silent --show-error http://127.0.0.1:18001/ready
echo
echo 'Deployment ready. Keep INSTAGRAM_LIVE_SEND=false until Meta verifies the new callback and a real flow is tested.'
