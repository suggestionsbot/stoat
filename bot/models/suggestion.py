from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Index, Text
from sqlmodel import Field

from bot.models.timestamps import Timestamps


class SuggestionState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    DELETED = "deleted"


class Suggestion(Timestamps, table=True):
    __tablename__ = "suggestion"
    # The cooldown looks up someone's latest suggestion in a server
    __table_args__ = (Index(None, "server_id", "author_id"),)

    id: int | None = Field(default=None, primary_key=True)
    sID: str = Field(sa_type=Text, unique=True)  # noqa: N815
    server_id: str = Field(sa_type=Text)
    author_id: str = Field(sa_type=Text)
    author_name: str = Field(sa_type=Text)
    text: str = Field(sa_type=Text)
    state: str = Field(default=SuggestionState.PENDING, sa_type=Text)
    channel_id: str = Field(sa_type=Text, index=True)
    message_id: str | None = Field(default=None, sa_type=Text, unique=True)

    note: str | None = Field(default=None, sa_type=Text)
    note_by_id: str | None = Field(default=None, sa_type=Text)
    note_by_name: str | None = Field(default=None, sa_type=Text)
    note_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))

    # When staff started resolving it or changing its note. Stops two people doing so at
    # once, and runs out so a crash can't block it. Once resolved, the card shows it
    claimed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    reason: str | None = Field(default=None, sa_type=Text)
    resolved_by_id: str | None = Field(default=None, sa_type=Text)
    resolved_by_name: str | None = Field(default=None, sa_type=Text)
    up_votes: int | None = None
    down_votes: int | None = None
    result_channel_id: str | None = Field(default=None, sa_type=Text)
    result_message_id: str | None = Field(default=None, sa_type=Text, unique=True)
    # When resolving was completed, including clearing up the old card. If it's resolved
    # but this is empty, running the command again finishes the job and sends the DM
    finished_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    deleted_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
