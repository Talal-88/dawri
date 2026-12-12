"""Web Push subscription as the browser's PushSubscription.toJSON() returns it."""

from typing import Literal

from pydantic import BaseModel, Field


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=1, max_length=1000)
    keys: PushKeys
    lang: Literal["en", "ar"] = "en"


class PushConfig(BaseModel):
    enabled: bool
    public_key: str | None
