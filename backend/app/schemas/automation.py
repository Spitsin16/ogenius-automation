from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator


Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
CardText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ScenarioInput(BaseModel):
    name: Keyword
    enabled: bool = True
    priority: int = Field(default=100, ge=0, le=9999)
    media_type: Literal["any", "post", "reel"] = "any"
    media_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    match_mode: Literal["word", "exact", "contains"] = "word"
    keywords: list[Keyword] = Field(min_length=1, max_length=50)
    public_reply: Message | None = None
    direct_reply: Message | None = None
    direct_url: HttpUrl | None = None
    live_enabled: bool = False
    require_follow: bool = False
    follow_prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=850)] | None = None
    follow_retry: Message | None = None
    opening_title: CardText | None = None
    opening_subtitle: CardText | None = None
    opening_image_url: HttpUrl | None = None
    direct_card_buttons: bool = False

    @model_validator(mode="after")
    def validate_actions(self):
        if not (self.public_reply or self.direct_reply):
            raise ValueError("Укажите хотя бы один ответ.")
        if self.live_enabled and not self.media_ids:
            raise ValueError("Для отправки выберите хотя бы одну публикацию.")
        if self.require_follow and not self.direct_reply:
            raise ValueError("Для проверки подписки нужен текст сообщения в Direct.")
        if self.opening_image_url and (
            self.opening_image_url.scheme != "https" or self.opening_image_url.username
            or self.opening_image_url.password
        ):
            raise ValueError("Для обложки укажите HTTPS-ссылку на изображение без логина и пароля.")
        if self.direct_card_buttons and self.require_follow:
            if not self.direct_url:
                raise ValueError("Добавьте ссылку, чтобы показать кнопку «Открыть материал».")
            if any(len(text or "") > 640 for text in (self.direct_reply, self.follow_prompt, self.follow_retry)):
                raise ValueError("В сообщении со встроенной кнопкой может быть до 640 символов.")
        if self.direct_url:
            if not self.direct_reply:
                raise ValueError("Для ссылки нужен текст сообщения в Direct.")
            if self.direct_url.scheme != "https" or self.direct_url.username or self.direct_url.password:
                raise ValueError("Укажите HTTPS-ссылку без логина и пароля.")
            if len(self.direct_reply) + 2 + len(str(self.direct_url)) > 1000:
                raise ValueError("Текст сообщения вместе со ссылкой должен быть не длиннее 1000 символов.")
        return self


class ScenarioOutput(ScenarioInput):
    model_config = ConfigDict(from_attributes=True)

    id: int


SimulationSource = Literal["instagram_mock", "instagram_webhook"]


class SimulationInput(BaseModel):
    event_key: Identifier
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2200)]
    media_type: Literal["post", "reel"]
    media_id: Identifier | None = None


class SimulatedAction(BaseModel):
    type: Literal["public_reply", "private_reply", "follow_prompt", "follow_material"]
    message: str
    status: Literal["preview", "queued", "sending", "sent", "failed", "unknown", "waiting", "skipped"] = "preview"
    error: str | None = None
    button_title: str | None = None
    subtitle: str | None = None
    image_url: str | None = None


class SimulationOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: SimulationSource
    event_key: str
    comment: str
    media_type: Literal["post", "reel"]
    media_id: str | None
    scenario_id: int | None
    scenario_name: str | None
    keyword: str | None
    actions: list[SimulatedAction]
    created_at: datetime
    duplicate: bool = False
