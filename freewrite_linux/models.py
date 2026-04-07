from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4


class EntryType(str, Enum):
    TEXT = "text"
    VIDEO = "video"


def display_date(timestamp: datetime) -> str:
    return timestamp.strftime("%b %d").replace(" 0", " ")


@dataclass(slots=True)
class HumanEntry:
    id: UUID
    date: str
    filename: str
    preview_text: str
    entry_type: EntryType
    video_filename: str | None = None

    @staticmethod
    def create_new(now: datetime | None = None) -> "HumanEntry":
        timestamp = now or datetime.now()
        identifier = uuid4()
        stamp = timestamp.strftime("%Y-%m-%d-%H-%M-%S")
        return HumanEntry(
            id=identifier,
            date=display_date(timestamp),
            filename=f"[{identifier}]-[{stamp}].md",
            preview_text="",
            entry_type=EntryType.TEXT,
            video_filename=None,
        )

    @staticmethod
    def create_video(video_suffix: str = ".mp4", now: datetime | None = None) -> "HumanEntry":
        timestamp = now or datetime.now()
        identifier = uuid4()
        stamp = timestamp.strftime("%Y-%m-%d-%H-%M-%S")
        base_name = f"[{identifier}]-[{stamp}]"
        return HumanEntry(
            id=identifier,
            date=display_date(timestamp),
            filename=f"{base_name}.md",
            preview_text="Video Entry",
            entry_type=EntryType.VIDEO,
            video_filename=f"{base_name}{video_suffix}",
        )
