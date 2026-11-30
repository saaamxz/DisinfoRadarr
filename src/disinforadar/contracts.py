"""Validated identities and explicit availability for raw observations and predictions."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PostEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    post_id: str = Field(min_length=1, max_length=1000)
    account_id: str = Field(min_length=1, max_length=1000)
    source: str = Field(
        min_length=1, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$"
    )
    text: str = Field(min_length=1, max_length=20000)
    created_at: datetime
    observed_at: datetime | None = None
    language: str | None = Field(default=None, max_length=30)
    url: str | None = Field(default=None, max_length=2000)
    urls: list[str] = Field(default_factory=list, max_length=50)
    hashtags: list[str] = Field(default_factory=list, max_length=50)
    account_metadata: dict = Field(default_factory=dict)
    is_demo: bool = False

    @field_validator("created_at", "observed_at")
    @classmethod
    def timezone_required(cls, value):
        if value is not None:
            if value.tzinfo is None:
                raise ValueError(
                    "Timestamps must include a timezone; do not guess historical availability"
                )
            return value.astimezone(timezone.utc)
        return value

    @model_validator(mode="after")
    def plausible_time(self):
        if (
            self.observed_at
            and (self.created_at - self.observed_at).total_seconds() > 300
        ):
            raise ValueError(
                "Post timestamp is more than five minutes ahead of observation time"
            )
        return self

    @property
    def identity(self) -> str:
        return f"{self.source}:{self.post_id}"

    @property
    def author_identity(self) -> str:
        return f"{self.source}:{self.account_id}"


class Signal(BaseModel):
    status: Literal["available", "unavailable", "unsupported_input", "failed"]
    score: float | None = Field(default=None, ge=0, le=1)
    reason: str | None = None
    model_id: str | None = None
    revision: str | None = None
    label_mapping: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def consistent_availability(self):
        if (self.status == "available") != (self.score is not None):
            raise ValueError("Only available signals have numeric scores")
        return self


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="New investigation", min_length=1, max_length=160)
    mode: Literal["replay", "live", "demo"] = "replay"
    hashtag: str | None = Field(default=None, max_length=80)

    @field_validator("name")
    @classmethod
    def meaningful_name(cls, value):
        if not value.strip():
            raise ValueError("Enter an investigation name")
        return value.strip()


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["new", "under_review", "resolved", "dismissed"]
    note: str = Field(default="", max_length=4000)


class BriefCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cutoff: datetime

    @field_validator("cutoff")
    @classmethod
    def timezone_required(cls, value):
        return PostEvent.timezone_required(value)


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text_models_enabled: bool = False
    ai_provider: Literal["openai", "gemini"] = "openai"
    ai_model: str = Field(
        default="gpt-5-mini", pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,99}$"
    )
    ai_language: Literal["en", "ar"] = "en"
    api_key: SecretStr | None = Field(default=None, max_length=500)
    clear_api_key: bool = False


class MonitorUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    interval_seconds: int = Field(default=60, ge=30, le=3600)


class RunUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=160)
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def meaningful_name(cls, value):
        if not value.strip():
            raise ValueError("Enter an investigation name")
        return value.strip()
