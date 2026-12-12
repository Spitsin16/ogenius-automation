#!/bin/bash
set -euo pipefail

cd /opt/ogenius-automation
umask 077
test -f transfer.tar.gz || { echo "Не найден transfer.tar.gz"; exit 1; }
if docker volume inspect ogenius-automation_postgres-data >/dev/null 2>&1; then
    echo "На сервере уже есть база OGEnius Automation. Остановлено, чтобы сохранить данные."
    exit 1
fi

tar -xzf transfer.tar.gz
tar -xzf source.tar.gz
python3 - <<'PY'
from pathlib import Path
from secrets import token_urlsafe

source = Path('.env').read_text().splitlines()
updates = {
    'API_PORT': '18001',
    'WEB_PORT': '13001',
    'PUBLIC_ASSET_BASE_URL': 'https://vokiri.ru/automation',
    'INSTAGRAM_LIVE_SEND': 'false',
    'POSTGRES_PASSWORD': token_urlsafe(32),
    'OGENIUS_ADMIN_PASSWORD': token_urlsafe(24),
}
lines = [line for line in source if line.split('=', 1)[0] not in updates]
Path('.env').write_text('\n'.join(lines + [f'{key}={value}' for key, value in updates.items()]) + '\n')
Path('.env').chmod(0o600)
print('Данные для входа в панель — пользователь ogenius, пароль', updates['OGENIUS_ADMIN_PASSWORD'])
PY

compose=(docker compose -f compose.yaml -f compose.prod.yaml)
"${compose[@]}" up -d --wait db redis
"${compose[@]}" exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-acl' < database.dump
"${compose[@]}" exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < deploy/normalize-assets.sql
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --build --wait
"${compose[@]}" exec -T api python -c 'import tarfile; t=tarfile.open(fileobj=__import__("sys").stdin.buffer, mode="r|gz"); t.extractall("/app", filter="data"); t.close()' < images.tar.gz

cp /opt/vokiri/Caddyfile /opt/vokiri/Caddyfile.before-ogenius
admin_password=$(python3 - <<'PY'
from pathlib import Path
for line in Path('.env').read_text().splitlines():
    if line.startswith('OGENIUS_ADMIN_PASSWORD='):
        print(line.partition('=')[2])
        break
PY
)
test -n "$admin_password"
admin_hash=$(printf '%s' "$admin_password" | docker exec -i vokiri-web-1 caddy hash-password)
export OGENIUS_CADDY_HASH="$admin_hash"
python3 - <<'PY'
from pathlib import Path
import os

file = Path('/opt/vokiri/Caddyfile')
content = file.read_text()
if '@ogenius_panel' not in content:
    marker = '    handle {\n'
    if marker not in content:
        raise SystemExit('Не найден блок Vokiri для вставки маршрутов Caddy')
    routes = Path('/opt/ogenius-automation/deploy/vokiri-ogenius.caddy').read_text()
    routes = routes.replace('__OGENIUS_BCRYPT_HASH__', os.environ['OGENIUS_CADDY_HASH'])
    file.write_text(content.replace(marker, routes + '\n' + marker, 1))
PY
if ! docker exec vokiri-web-1 caddy validate --config /etc/caddy/Caddyfile; then
    cp /opt/vokiri/Caddyfile.before-ogenius /opt/vokiri/Caddyfile
    echo "Caddy не принял конфигурацию. Исходный файл восстановлен."
    exit 1
fi
docker exec vokiri-web-1 caddy reload --config /etc/caddy/Caddyfile
"${compose[@]}" ps
status=$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 15 https://vokiri.ru/automation || true)
vokiri_status=$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 15 https://vokiri.ru/ || true)
webhook_status=$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 15 https://vokiri.ru/webhooks/instagram || true)
if [ "$status" != 401 ] || [ "$vokiri_status" != 200 ] || [ "$webhook_status" != 422 ]; then
    cp /opt/vokiri/Caddyfile.before-ogenius /opt/vokiri/Caddyfile
    docker exec vokiri-web-1 caddy reload --config /etc/caddy/Caddyfile
    echo "Проверка маршрутов не прошла: панель=$status (ожидалось 401), Vokiri=$vokiri_status (200), webhook=$webhook_status (422). Маршруты OGEnius отменены."
    exit 1
fi
echo 'Панель доступна на https://vokiri.ru/automation'
echo 'Webhook для Meta — https://vokiri.ru/webhooks/instagram'
echo 'Отправка на VPS пока выключена. Переключите callback Meta перед включением.'
