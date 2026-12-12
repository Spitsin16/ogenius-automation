#!/bin/bash
set -euo pipefail
cd /opt/ogenius-automation
test -f .env || { echo 'Не найдена конфигурация сервера'; exit 1; }
test -f /opt/vokiri/Caddyfile || { echo 'Не найден Caddyfile Vokiri'; exit 1; }

compose=(docker compose -f compose.yaml -f compose.prod.yaml)
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --no-deps --build --wait web

cp /opt/vokiri/Caddyfile /opt/vokiri/Caddyfile.before-ogenius-login
python3 - <<'PY'
from pathlib import Path

path = Path('/opt/vokiri/Caddyfile')
content = path.read_text()
start = content.find('    @ogenius_panel path /automation /automation/*\n')
end = content.find('    @ogenius_webhook {\n', start)
if start < 0 or end < 0:
    raise SystemExit('Маршруты OGEnius не найдены; Caddyfile не изменён')
old = content[start:end]
if 'basic_auth {' not in old or 'reverse_proxy ogenius-panel:3000' not in old:
    raise SystemExit('Текущая конфигурация отличается; Caddyfile не изменён')
replacement = Path('deploy/vokiri-ogenius.caddy').read_text().split('    @ogenius_webhook {', 1)[0]
path.write_text(content[:start] + replacement + content[end:])
PY

rollback() {
    cp /opt/vokiri/Caddyfile.before-ogenius-login /opt/vokiri/Caddyfile
    docker exec vokiri-web-1 caddy reload --config /etc/caddy/Caddyfile
    echo 'Маршрут Vokiri восстановлен после ошибки.'
}
if ! docker exec vokiri-web-1 caddy validate --config /etc/caddy/Caddyfile; then
    rollback
    exit 1
fi
if ! docker exec vokiri-web-1 caddy reload --config /etc/caddy/Caddyfile; then
    rollback
    exit 1
fi
check() { curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 15 "$1" || true; }
panel=$(check https://vokiri.ru/automation)
login=$(check https://vokiri.ru/automation/login)
api=$(check https://vokiri.ru/automation/api/automation/scenarios)
vokiri=$(check https://vokiri.ru/)
if [ "$panel" != 307 ] || [ "$login" != 200 ] || [ "$api" != 401 ] || [ "$vokiri" != 200 ]; then
    rollback
    echo "Проверка не прошла: панель=$panel (307), вход=$login (200), API=$api (401), Vokiri=$vokiri (200)."
    exit 1
fi
echo 'Вход готов: https://vokiri.ru/automation'
echo 'Логин: ogenius. Пароль остаётся прежним.'
