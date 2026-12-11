import logging
from typing import Protocol

from app.core.settings import get_settings


logger = logging.getLogger(__name__)


class InstagramClient(Protocol):
    async def reply_to_comment(self, comment_id: str, message: str) -> None: ...

    async def send_private_reply(self, comment_id: str, message: str) -> None: ...


class MockInstagramClient:
    async def reply_to_comment(self, comment_id: str, message: str) -> None:
        logger.info("Instagram mock action=public_reply")

    async def send_private_reply(self, comment_id: str, message: str) -> None:
        logger.info("Instagram mock action=private_reply")


def get_instagram_client() -> InstagramClient:
    get_settings()  # Validate the configured mode before returning the client.
    return MockInstagramClient()
