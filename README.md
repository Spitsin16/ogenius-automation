# OGEnius Automation

Внутренняя платформа команды OGEnius для автоматизации комментариев и Direct. В панели доступны редактор сценариев, тестовые комментарии и журнал. Тестовые сценарии работают через mock-клиент. Webhook может принимать комментарии в режиме наблюдения после настройки callback Meta. Отправка ответов пока работает в симуляции.

## Запуск

Установите Docker с Compose v2. На Windows и macOS можно использовать Docker Desktop.

```bash
cp .env.example .env
docker compose up --build --wait
docker compose ps -a
```

В PowerShell первая команда выглядит как `Copy-Item .env.example .env`. Файл содержит локальные настройки. Порты API и панели привязаны к loopback, PostgreSQL и Redis доступны внутри сети Compose.

| Компонент | Адрес или команда |
| --- | --- |
| Панель | http://localhost:3000 |
| OpenAPI | http://localhost:8000/docs |
| Проверка процесса API | http://localhost:8000/health |
| Готовность API и зависимостей | http://localhost:8000/ready |
| Готовность панели и API | http://localhost:3000/api/health |
| Версия схемы и проверка изменений | `docker compose exec api alembic current` и `docker compose exec api alembic check` |
| Проверка воркера | `docker compose exec worker celery -A app.worker:celery inspect ping` |

`/ready` выполняет запрос к PostgreSQL и Redis PING параллельно с таймаутами и возвращает HTTP 503 при отказе любой зависимости. Compose запускает API и воркер после миграций и проверки Redis. Контейнер `migrate` должен завершиться с кодом 0. Для логов используйте `docker compose logs -f api worker migrate`. Команда `docker compose down` останавливает сервисы, данные остаются в именованных томах.

## Структура

```text
backend/
  app/
    api/            HTTP-маршруты
    core/           настройки из окружения
    db/             async engine, фабрика сессий и metadata
    models/         ORM-модели
    repositories/   операции хранения в транзакции вызывающего кода
    schemas/        DTO сценариев и тестовых событий
    services/       правила совпадения, симуляция и проверка зависимостей
    integrations/   контракт и mock-клиент Instagram
    worker.py      конфигурация Celery
  migrations/       история схемы Alembic
  tests/            проверки HTTP-контракта
frontend/
  app/              редактор сценариев, тестовый комментарий и журнал
compose.yaml        db, redis, migrate, api, worker, web
```

Составной ключ `(source, event_key)` и вставка `ON CONFLICT DO NOTHING` позволяют атомарно зарегистрировать событие при параллельной доставке. Репозиторий не коммитит самостоятельно. В будущем регистрацию и запись работы для публикации в очередь следует выполнять в одной транзакции, чтобы сбой при постановке задачи не потерял событие. Обработка повторов доставки задачи и побочных эффектов Instagram появится вместе с обработчиком. Редактируемые сценарии хранятся в PostgreSQL и управляются через API панели.

`INSTAGRAM_MODE=mock` включает клиент, который записывает только тип действия в лог. Клиенту не нужны токены и он не использует сеть. Системные логи API и воркера идут в stdout/stderr. Readiness логирует имя недоступной зависимости и класс ошибки.

## Тесты backend

Из каталога `backend`, с Python 3.12:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

В Windows вместо `.venv/bin/python` используйте `.venv\Scripts\python.exe`. Тесты HTTP-контракта запускаются без сервисов Compose.

## Проверки первого этапа

Конфигурация Compose прошла `docker compose config --quiet`. Production-сборка Next.js, проверка типов и два теста pytest прошли успешно.

На PostgreSQL 17 и Redis 7 выполнен локальный запуск FastAPI, Celery и production-сервера Next.js. Проверены миграции upgrade/downgrade/upgrade, соответствие схемы ORM, параллельная регистрация дубликатов, ответы health-check и Celery ping. После остановки Redis проверки готовности API и панели вернули HTTP 503, а проверка процесса API сохранила HTTP 200.

Запуск контейнеров в среде проверки заблокирован системным запретом на создание Unix-сокета для Docker daemon.

## Сценарии комментариев в тестовом режиме

Панель позволяет создавать, редактировать, включать, выключать и удалять сценарии. Для правила указываются тип публикации, необязательный список ID публикаций, ключевые слова или фразы, условие сравнения и приоритет. Регистр и последовательности пробелов нормализуются. Если подходят несколько правил, выполняется одно с наименьшим числовым приоритетом. При равном приоритете первым идёт ранее созданное правило.

В сценарии нужен публичный ответ, сообщение в Direct или оба действия. Необязательная HTTPS-ссылка добавляется в конец сообщения в Direct.

1. Создайте сценарий с ключом `план` и заполните ответы.
2. В блоке «Тест комментария» введите `Можно план?` и выберите пост или Reel.
3. Проверьте сработавшее правило, ответы и журнал. Повторите запуск с тем же ID события, чтобы проверить защиту от дубликатов.

Журнал сохраняет исходный тестовый комментарий и результат даже после изменения или удаления сценария. Регистрация ID события и запись результата идут в одной транзакции. Тестовые действия выполняются синхронно в mock-клиенте. Воркер Celery запущен инфраструктурой. Реальный webhook, подключение аккаунта и отправка сообщений не входят в этот режим. Панель предназначена для запуска на loopback и пока работает без входа пользователей.

### Обновление первой версии без удаления данных

Распакуйте новую версию. Обновите содержимое существующей папки проекта из архива, сохранив свой `.env`. Если порт 8000 занят и ранее использовался 8001, установите в `.env` значение `API_PORT=8001`. Затем из этой папки:

```bash
docker compose up --build --wait
docker compose ps -a
```

Compose применит миграцию `0002_scenarios` к существующему тому PostgreSQL. После сборки откройте http://localhost:3000 и обновите страницу.

## Webhook Instagram в режиме наблюдения

`GET /webhooks/instagram` подтверждает callback Meta с помощью verify token. `POST /webhooks/instagram` проверяет HMAC-подпись исходного тела запроса и передаёт поддерживаемые комментарии указанного аккаунта в симуляцию. Журнал помечает эти записи как «Из Instagram». Повторы webhook и события из ручного теста учитываются отдельно. Ответы рассчитываются без запросов к Instagram.

В окружении API задайте `INSTAGRAM_ACCOUNT_ID`, `INSTAGRAM_APP_SECRET` (секрет приложения Meta) и `INSTAGRAM_WEBHOOK_VERIFY_TOKEN` (ваша отдельная случайная строка). Для этого режима Access Token не нужен. При проксировании к серверу используйте внешний HTTPS URL только для `/webhooks/instagram`. Остальные маршруты оставьте во внутренней сети. Отключите журналирование строки запроса на прокси для webhook, поскольку Meta передаёт verify token в параметрах URL.

Для подключения укажите HTTPS URL callback и тот же verify token в Meta и подпишитесь на поле `comments`. Перед включением подписки приложение должно быть развёрнуто и миграция `0003_run_sources` должна быть применена. После появления записей Instagram миграция блокирует откат, чтобы сохранить журнал.

### Проверка токена Unified Login

Для подключения OGEnius через `graph.facebook.com` добавьте в локальный `.env` значение `INSTAGRAM_ACCESS_TOKEN`, числовой Instagram Account ID из Meta в `INSTAGRAM_ACCOUNT_ID` и версию Graph API из Meta в `INSTAGRAM_GRAPH_VERSION`. Токен передаётся только в API-контейнер и не нужен для миграций или воркера. Сохраните локальный `.env` вне Git.

Из каталога проекта выполните:

```bash
docker compose build api
docker compose run --rm --no-deps api python -m app.integrations.instagram_graph --username ogenius.english
```

Команда делает один запрос на чтение `id,username` через Graph API и сверяет оба значения. Успех подтверждает доступ на чтение профиля. Доставку webhook и разрешения на ответы проверяют отдельно.

### Временный HTTPS-адрес для теста webhook

Локальный запуск можно дополнить Cloudflare Quick Tunnel. Caddy пропускает только GET и POST на `/webhooks/instagram`. Панель, документация и остальные маршруты API остаются локальными. Этот вариант для теста. После перезапуска туннеля адрес может измениться.

Добавьте App Secret приложения Meta в `INSTAGRAM_APP_SECRET` в локальном `.env`. Создайте отдельное случайное значение для `INSTAGRAM_WEBHOOK_VERIFY_TOKEN`, например с помощью `openssl rand -hex 32`. Затем выполните:

```bash
docker compose -f compose.yaml -f compose.webhook.yaml up -d --build
docker compose -f compose.yaml -f compose.webhook.yaml logs webhook-tunnel
```

Возьмите из логов адрес `https://…trycloudflare.com` и добавьте `/webhooks/instagram`. В Meta укажите этот callback URL, значение `INSTAGRAM_WEBHOOK_VERIFY_TOKEN` и подпишитесь на поле `comments`. Проверка callback подтверждает доступность URL. Доставку события проверяйте отдельно тестовым комментарием под своей публикацией.

Чтобы закрыть временный адрес и оставить приложение запущенным:

```bash
docker compose -f compose.yaml -f compose.webhook.yaml stop webhook-tunnel webhook-proxy
```
