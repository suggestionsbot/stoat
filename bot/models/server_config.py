from datetime import datetime

from sqlalchemy import DateTime, Text
from sqlmodel import Field

from bot.models.timestamps import Timestamps


class ServerConfig(Timestamps, table=True):
    __tablename__ = "server_config"

    id: int | None = Field(default=None, primary_key=True)
    server_id: str = Field(sa_type=Text, unique=True)
    prefix: str | None = Field(default=None, sa_type=Text)
    suggestions_channel_id: str | None = Field(default=None, sa_type=Text)
    approved_channel_id: str | None = Field(default=None, sa_type=Text)
    rejected_channel_id: str | None = Field(default=None, sa_type=Text)
    removed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
