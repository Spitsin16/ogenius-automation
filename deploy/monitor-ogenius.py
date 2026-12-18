"""One monitoring tick. Schedule on a different host and persist OGENIUS_MONITOR_STATE."""

import fcntl
import json
import os
import urllib.request
from pathlib import Path


LABELS = {
    "site": "Панель, API или хранилища недоступны",
    "monitor": "Не удалось получить закрытый отчёт мониторинга",
    "meta": "Meta отклонила чтение аккаунта или не ответила",
    "queue": "Запуски за последний час ждут отправки дольше пяти минут",
    "delivery": "Три или больше запусков за час с ошибкой отправки",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        return None


opener = urllib.request.build_opener(NoRedirect())


def request_json(url, *, headers=None, body=None, timeout=12):
    request = urllib.request.Request(url, data=body, headers=headers or {})
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def probe(base, secret):
    try:
        health = request_json(f"{base}/api/health", timeout=5)
        site_ok = health.get("status") == "ok"
    except (OSError, ValueError):
        site_ok = False
    if not site_ok:
        return {"site": False}
    try:
        report = request_json(
            f"{base}/api/automation/monitor-status",
            headers={"Authorization": f"Bearer {secret}"},
        )
    except (OSError, ValueError):
        return {"site": True, "monitor": False}
    checks = {"site": True, "monitor": True, "meta": report["meta_account_read"] == "ok"}
    delivery = report.get("delivery")
    if delivery is not None:
        checks["queue"] = delivery["runs_pending_over_five_minutes"] == 0
        checks["delivery"] = delivery["runs_with_delivery_issues"] < 3
    return checks


def notify(text):
    token = os.environ["OGENIUS_TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["OGENIUS_TELEGRAM_CHAT_ID"]
    body = json.dumps({"chat_id": chat_id, "text": text}).encode()
    try:
        result = request_json(
            f"https://api.telegram.org/bot{token}/sendMessage",
            headers={"Content-Type": "application/json"}, body=body,
        )
        return result.get("ok") is True
    except (OSError, ValueError):
        return False


def main():
    base = os.environ["OGENIUS_MONITOR_URL"].rstrip("/")
    if not base.startswith("https://"):
        raise SystemExit("OGENIUS_MONITOR_URL must use HTTPS")
    secret = os.environ["OGENIUS_MONITOR_TOKEN"]
    state_path = Path(os.environ["OGENIUS_MONITOR_STATE"])
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with state_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
        failed_notice = False
        for key, healthy in probe(base, secret).items():
            item = state.setdefault(key, {"consecutive_failures": 0, "alerted": False})
            item["consecutive_failures"] = 0 if healthy else item["consecutive_failures"] + 1
            should_alert = item["consecutive_failures"] >= 2
            if (healthy and item["alerted"]) or (should_alert and not item["alerted"]):
                title = "Восстановилось" if healthy else "Сбой"
                if notify(f"OGEnius · {title}\n{LABELS[key]}"):
                    item["alerted"] = not healthy
                else:
                    failed_notice = True
        temporary = state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state), encoding="utf-8")
        temporary.replace(state_path)
    return int(failed_notice)


if __name__ == "__main__":
    raise SystemExit(main())
