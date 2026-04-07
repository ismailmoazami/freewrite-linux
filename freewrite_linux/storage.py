from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from .models import EntryType, HumanEntry, display_date

if TYPE_CHECKING:
    from PyQt6.QtGui import QImage


ENTRY_PATTERN = re.compile(
    r"^\[(?P<uuid>[0-9a-fA-F-]{36})\]-\[(?P<timestamp>\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2})\]\.md$"
)
VIDEO_EXTENSIONS = (".mov", ".mp4", ".mkv", ".webm")
WELCOME_MARKER = "Welcome to Freewrite"


@dataclass(slots=True)
class ParsedFilename:
    uuid: UUID
    timestamp: datetime


def default_data_dir() -> Path:
    configured = os.environ.get("FREEWRITE_DATA_DIR")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / "Documents" / "Freewrite"


class EntryStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or default_data_dir()).expanduser()
        self.videos_dir = self.base_dir / "Videos"
        self.ensure_directories()

    def ensure_directories(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.videos_dir.mkdir(parents=True, exist_ok=True)

    def load_default_message(self) -> str:
        asset_path = Path(__file__).resolve().parent / "assets" / "default.md"
        if asset_path.exists():
            return asset_path.read_text(encoding="utf-8")
        return "Hi. Welcome to Freewrite."

    def parse_canonical_entry_filename(self, filename: str) -> ParsedFilename | None:
        match = ENTRY_PATTERN.match(filename)
        if not match:
            return None
        try:
            identifier = UUID(match.group("uuid"))
            timestamp = datetime.strptime(match.group("timestamp"), "%Y-%m-%d-%H-%M-%S")
        except ValueError:
            return None
        return ParsedFilename(uuid=identifier, timestamp=timestamp)

    def is_entry_newer(self, lhs: HumanEntry, rhs: HumanEntry) -> bool:
        left = self.parse_canonical_entry_filename(lhs.filename)
        right = self.parse_canonical_entry_filename(rhs.filename)
        left_stamp = left.timestamp if left else datetime.min
        right_stamp = right.timestamp if right else datetime.min
        if left_stamp == right_stamp:
            return lhs.filename > rhs.filename
        return left_stamp > right_stamp

    def is_entry_from_today(self, entry: HumanEntry, today: date | None = None) -> bool:
        parsed = self.parse_canonical_entry_filename(entry.filename)
        if not parsed:
            return False
        return parsed.timestamp.date() == (today or date.today())

    def metadata_path(self, entry: HumanEntry | str) -> Path:
        filename = entry if isinstance(entry, str) else entry.filename
        return self.base_dir / filename

    def video_entry_directory(self, video_filename: str) -> Path:
        return self.videos_dir / Path(video_filename).stem

    def managed_video_path(self, video_filename: str) -> Path:
        return self.video_entry_directory(video_filename) / video_filename

    def transcript_path(self, video_filename: str) -> Path:
        return self.video_entry_directory(video_filename) / "transcript.md"

    def thumbnail_path(self, video_filename: str) -> Path:
        return self.video_entry_directory(video_filename) / "thumbnail.jpg"

    def ensure_video_entry_directory(self, video_filename: str) -> Path:
        directory = self.video_entry_directory(video_filename)
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def resolved_video_path(self, video_filename: str) -> Path:
        candidates = [
            self.managed_video_path(video_filename),
            self.videos_dir / video_filename,
            self.base_dir / video_filename,
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return candidates[0]

    def _video_candidates_for_base(self, base_name: str) -> list[str]:
        return [f"{base_name}{extension}" for extension in VIDEO_EXTENSIONS]

    def resolved_video_filename_for_metadata(self, metadata_filename: str) -> str | None:
        base_name = Path(metadata_filename).stem
        for candidate in self._video_candidates_for_base(base_name):
            if self.resolved_video_path(candidate).exists():
                return candidate
        return None

    def has_video_asset(self, video_filename: str) -> bool:
        return self.resolved_video_path(video_filename).exists()

    def load_transcript_text(self, video_filename: str) -> str | None:
        transcript_path = self.transcript_path(video_filename)
        if not transcript_path.exists():
            return None
        text = transcript_path.read_text(encoding="utf-8").strip()
        return text or None

    def preview_text_from_text(self, text: str) -> str:
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            return ""
        if len(cleaned) > 30:
            return f"{cleaned[:30]}..."
        return cleaned

    def preview_text_from_transcript(self, transcript: str | None) -> str:
        if transcript is None:
            return "Video Entry"
        cleaned = re.sub(r"\s+", " ", transcript).strip()
        if not cleaned:
            return "Video Entry"
        preview = cleaned[:10].rstrip(" ,.!?;:-")
        return f"{preview}..." if preview else "Video Entry"

    def load_entries(self) -> list[HumanEntry]:
        loaded: list[tuple[datetime, HumanEntry]] = []
        for file_path in sorted(self.base_dir.glob("*.md")):
            parsed = self.parse_canonical_entry_filename(file_path.name)
            if not parsed:
                continue

            content = file_path.read_text(encoding="utf-8")
            video_filename = self.resolved_video_filename_for_metadata(file_path.name)
            if video_filename:
                entry = HumanEntry(
                    id=parsed.uuid,
                    date=display_date(parsed.timestamp),
                    filename=file_path.name,
                    preview_text=self.preview_text_from_transcript(
                        self.load_transcript_text(video_filename)
                    ),
                    entry_type=EntryType.VIDEO,
                    video_filename=video_filename,
                )
            else:
                entry = HumanEntry(
                    id=parsed.uuid,
                    date=display_date(parsed.timestamp),
                    filename=file_path.name,
                    preview_text=self.preview_text_from_text(content),
                    entry_type=EntryType.TEXT,
                    video_filename=None,
                )
            loaded.append((parsed.timestamp, entry))

        loaded.sort(key=lambda item: (item[0], item[1].filename), reverse=True)
        return [item[1] for item in loaded]

    def load_text_entry(self, entry: HumanEntry) -> str:
        return self.metadata_path(entry).read_text(encoding="utf-8")

    def save_text_entry(self, entry: HumanEntry, text: str) -> None:
        self.metadata_path(entry).write_text(text, encoding="utf-8")

    def update_text_preview(self, entry: HumanEntry, text: str) -> HumanEntry:
        entry.preview_text = self.preview_text_from_text(text)
        return entry

    def save_video_entry(
        self,
        temp_path: Path,
        transcript: str | None,
        replacement_entry: HumanEntry | None = None,
        thumbnail_image: "QImage | None" = None,
    ) -> tuple[HumanEntry, Path]:
        suffix = temp_path.suffix if temp_path.suffix else ".mp4"
        if replacement_entry:
            base_name = Path(replacement_entry.filename).stem
            video_entry = HumanEntry(
                id=replacement_entry.id,
                date=replacement_entry.date,
                filename=replacement_entry.filename,
                preview_text=self.preview_text_from_transcript(transcript),
                entry_type=EntryType.VIDEO,
                video_filename=f"{base_name}{suffix}",
            )
        else:
            video_entry = HumanEntry.create_video(video_suffix=suffix)
            video_entry.preview_text = self.preview_text_from_transcript(transcript)

        assert video_entry.video_filename is not None

        target_dir = self.ensure_video_entry_directory(video_entry.video_filename)
        target_video = target_dir / video_entry.video_filename
        if target_video.exists():
            target_video.unlink()
        shutil.copy2(temp_path, target_video)

        metadata_content = "Video Entry"
        self.metadata_path(video_entry).write_text(metadata_content, encoding="utf-8")

        transcript_path = self.transcript_path(video_entry.video_filename)
        cleaned_transcript = (transcript or "").strip()
        if cleaned_transcript:
            transcript_path.write_text(cleaned_transcript, encoding="utf-8")
        elif transcript_path.exists():
            transcript_path.unlink()

        if thumbnail_image is not None:
            thumbnail_image.save(str(self.thumbnail_path(video_entry.video_filename)), "JPG", quality=85)

        return video_entry, target_video

    def delete_entry(self, entry: HumanEntry) -> None:
        metadata_path = self.metadata_path(entry)
        if metadata_path.exists():
            metadata_path.unlink()
        if entry.video_filename:
            self.delete_video_assets(entry.video_filename)

    def delete_video_assets(self, video_filename: str) -> None:
        candidates = [
            self.managed_video_path(video_filename),
            self.thumbnail_path(video_filename),
            self.transcript_path(video_filename),
            self.videos_dir / video_filename,
            self.base_dir / video_filename,
        ]
        for candidate in candidates:
            if candidate.exists():
                candidate.unlink()
        directory = self.video_entry_directory(video_filename)
        if directory.exists():
            shutil.rmtree(directory, ignore_errors=True)

    def extract_export_content(self, entry: HumanEntry) -> str:
        if entry.entry_type == EntryType.VIDEO and entry.video_filename:
            transcript = self.load_transcript_text(entry.video_filename)
            if transcript:
                return transcript
            return "Video Entry"
        return self.load_text_entry(entry)

    def is_welcome_entry_only(self, entries: list[HumanEntry]) -> bool:
        if len(entries) != 1:
            return False
        only_entry = entries[0]
        if only_entry.entry_type != EntryType.TEXT:
            return False
        return WELCOME_MARKER in self.load_text_entry(only_entry)
