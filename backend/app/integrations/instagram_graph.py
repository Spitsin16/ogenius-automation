"""Read-only account verification for Instagram on graph.facebook.com."""

import argparse
import re
import sys

import httpx
from pydantic import BaseModel, ValidationError

from app.core.settings import Settings, get_settings


GRAPH_ORIGIN = "https://graph.facebook.com"


class GraphCheckError(Exception):
    pass


class InstagramAccount(BaseModel):
    id: str
    username: str


def graph_error_codes(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
    except (ValueError, AttributeError):
        return ""
    if not isinstance(error, dict):
        return ""
    return "".join(
        f", {key} {value}"
        for key in ("code", "error_subcode")
        if type(value := error.get(key)) is int
    )


def verify_account(
    client: httpx.Client, settings: Settings, expected_username: str
) -> InstagramAccount:
    account_id = settings.instagram_account_id
    version = settings.instagram_graph_version
    token = settings.instagram_access_token.get_secret_value()
    if not re.fullmatch(r"[0-9]{1,32}", account_id):
        raise GraphCheckError("Укажите числовой Instagram account ID в INSTAGRAM_ACCOUNT_ID.")
    if not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,3}", version):
        raise GraphCheckError("Укажите версию Graph API в формате v27.0.")
    if not token:
        raise GraphCheckError("Укажите INSTAGRAM_ACCESS_TOKEN в окружении API.")

    try:
        response = client.get(
            f"{GRAPH_ORIGIN}/{version}/{account_id}",
            params={"fields": "id,username"},
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=False,
        )
    except httpx.RequestError:
        raise GraphCheckError("Не удалось подключиться к Graph API.") from None

    if not response.is_success:
        raise GraphCheckError(
            f"Graph API вернул HTTP {response.status_code}{graph_error_codes(response)}."
        )
    try:
        account = InstagramAccount.model_validate_json(response.content)
    except ValidationError:
        raise GraphCheckError("Graph API не вернул ожидаемые поля id и username.") from None

    if account.id != account_id or account.username.casefold() != expected_username.casefold():
        raise GraphCheckError("Ответ Graph API относится к другому Instagram-аккаунту.")
    return account


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить чтение Instagram-аккаунта.")
    parser.add_argument("--username", required=True, help="Ожидаемое имя Instagram-аккаунта")
    args = parser.parse_args()
    settings = get_settings()
    try:
        with httpx.Client(timeout=8, trust_env=False) as client:
            account = verify_account(client, settings, args.username.removeprefix("@"))
    except GraphCheckError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Доступ на чтение подтверждён для @{account.username} (ID {account.id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
