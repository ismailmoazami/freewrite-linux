from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from freewrite_linux.models import EntryType, HumanEntry
from freewrite_linux.storage import EntryStore


class EntryStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = EntryStore(Path(self.tempdir.name))

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_text_entry_round_trip(self) -> None:
        entry = HumanEntry.create_new(datetime(2026, 4, 7, 9, 0, 0))
        self.store.save_text_entry(entry, "hello world from linux freewrite")

        loaded = self.store.load_entries()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].entry_type, EntryType.TEXT)
        self.assertEqual(loaded[0].preview_text, "hello world from linux freewri...")
        self.assertEqual(self.store.load_text_entry(loaded[0]), "hello world from linux freewrite")

    def test_video_entry_uses_transcript_preview(self) -> None:
        entry = HumanEntry.create_new(datetime(2026, 4, 7, 9, 30, 0))
        self.store.save_text_entry(entry, "Video Entry")
        video_filename = f"{Path(entry.filename).stem}.mp4"
        video_dir = self.store.ensure_video_entry_directory(video_filename)
        (video_dir / video_filename).write_bytes(b"video-bytes")
        self.store.transcript_path(video_filename).write_text(
            "I talked through a hard day and a new idea.", encoding="utf-8"
        )

        loaded = self.store.load_entries()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].entry_type, EntryType.VIDEO)
        self.assertEqual(loaded[0].video_filename, video_filename)
        self.assertEqual(loaded[0].preview_text, "I talked t...")

    def test_welcome_entry_detection(self) -> None:
        entry = HumanEntry.create_new(datetime(2026, 4, 7, 10, 0, 0))
        self.store.save_text_entry(entry, "Hi. Welcome to Freewrite :)\n\nRead this guide.")
        loaded = self.store.load_entries()
        self.assertTrue(self.store.is_welcome_entry_only(loaded))


if __name__ == "__main__":
    unittest.main()
