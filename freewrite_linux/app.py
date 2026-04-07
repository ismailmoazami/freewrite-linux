from __future__ import annotations

import html
import random
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

from PyQt6.QtCore import QSettings, Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices, QFont, QFontDatabase, QPageSize, QPdfWriter, QTextDocument
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .models import EntryType, HumanEntry
from .prompts import AI_CHAT_PROMPT, CLAUDE_PROMPT
from .storage import EntryStore
from .styles import build_stylesheet
from .video import NullVideoPanel, TranscriptDialog, VideoPlayerPanel, VideoRecorderDialog
from .widgets import (
    EntryRowWidget,
    FreewriteTextEdit,
    TimerButton,
    apply_editor_font,
    build_footer_button,
    build_separator,
)


class FreewriteLinuxWindow(QMainWindow):
    placeholder_options = [
        "Begin writing",
        "Pick a thought and go",
        "Start typing",
        "What's on your mind",
        "Just start",
        "Type your first thought",
        "Start with one sentence",
        "Keep moving forward",
    ]
    font_sizes = [16, 18, 20, 22, 24, 26]

    def __init__(self, data_dir: Path | None = None, enable_multimedia: bool = True) -> None:
        super().__init__()
        self.store = EntryStore(data_dir)
        self.settings = QSettings("freewrite", "linux")
        self.enable_multimedia = enable_multimedia

        self.entries: list[HumanEntry] = []
        self.row_widgets: dict[UUID, EntryRowWidget] = {}
        self.selected_entry_id: UUID | None = None
        self.current_video_path: Path | None = None
        self.selected_video_has_transcript = False
        self.current_random_font = ""
        self.loading_entry = False
        self.sidebar_visible = False

        self.theme_name = str(self.settings.value("colorScheme", "light"))
        self.font_size = int(self.settings.value("fontSize", 18))
        self.time_remaining = int(self.settings.value("timerSeconds", 900))
        self.timer_running = False
        self.backspace_disabled = False

        self.available_families = list(QFontDatabase.families())
        self.font_presets = {
            "Lato": self.pick_font(["Lato", "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans"]),
            "Arial": self.pick_font(["Arial", "Liberation Sans", "Ubuntu", "DejaVu Sans"]),
            "System": self.font().family(),
            "Serif": self.pick_font(["Times New Roman", "Noto Serif", "Liberation Serif", "DejaVu Serif"]),
        }
        self.selected_font_family = str(
            self.settings.value("fontFamily", self.font_presets["Lato"])
        )

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.timeout.connect(self.flush_autosave)

        self.session_timer = QTimer(self)
        self.session_timer.setInterval(1000)
        self.session_timer.timeout.connect(self._tick_session_timer)

        self.setWindowTitle("Freewrite Linux")
        self.resize(1320, 820)
        self.setMinimumSize(1100, 640)

        self._build_ui()
        self._apply_theme()
        self._load_existing_entries()

    def pick_font(self, candidates: list[str]) -> str:
        families = set(self.available_families)
        for candidate in candidates:
            if candidate in families:
                return candidate
        return self.font().family()

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("Root")
        self.setCentralWidget(root)

        layout = QHBoxLayout(root)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(18)

        self.content_card = QFrame()
        self.content_card.setObjectName("ContentCard")
        content_layout = QVBoxLayout(self.content_card)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        self.content_stack = QStackedWidget()

        text_page = QWidget()
        text_layout = QVBoxLayout(text_page)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(0)
        self.text_editor = FreewriteTextEdit()
        self.text_editor.textChanged.connect(self._schedule_autosave)
        self.text_editor.setPlaceholderText(self.placeholder_options[0])
        apply_editor_font(self.text_editor, self.selected_font_family, self.font_size)
        text_layout.addWidget(self.text_editor)
        self.content_stack.addWidget(text_page)

        video_page = QWidget()
        video_layout = QVBoxLayout(video_page)
        video_layout.setContentsMargins(0, 0, 0, 0)
        self.video_panel = VideoPlayerPanel() if self.enable_multimedia else NullVideoPanel()
        video_layout.addWidget(self.video_panel)
        self.content_stack.addWidget(video_page)

        content_layout.addWidget(self.content_stack, 1)
        content_layout.addWidget(self._build_footer())
        layout.addWidget(self.content_card, 1)

        self.sidebar = self._build_sidebar()
        self.sidebar.hide()
        layout.addWidget(self.sidebar)

        self.statusBar().showMessage(f"Data folder: {self.store.base_dir}", 4000)

    def _build_footer(self) -> QWidget:
        footer = QFrame()
        footer.setObjectName("FooterBar")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(24, 14, 24, 14)
        layout.setSpacing(12)

        self.footer_left_stack = QStackedWidget()
        self.footer_left_stack.addWidget(self._build_font_controls())
        self.footer_left_stack.addWidget(self._build_transcript_controls())
        layout.addWidget(self.footer_left_stack, 1)

        right_controls = QWidget()
        right_layout = QHBoxLayout(right_controls)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(6)

        self.timer_button = TimerButton("15:00")
        self.timer_button.singleClicked.connect(self._toggle_timer)
        self.timer_button.doubleClicked.connect(self._reset_timer)
        self.timer_button.wheelAdjusted.connect(self._adjust_timer_minutes)
        right_layout.addWidget(self.timer_button)
        right_layout.addWidget(build_separator())

        self.video_button = build_footer_button("Video")
        self.video_button.clicked.connect(self._start_video_entry)
        self.video_button.setEnabled(self.enable_multimedia)
        right_layout.addWidget(self.video_button)
        right_layout.addWidget(build_separator())

        self.chat_button = build_footer_button("Chat")
        self.chat_button.clicked.connect(self._show_chat_menu)
        right_layout.addWidget(self.chat_button)
        right_layout.addWidget(build_separator())

        self.backspace_button = build_footer_button("Backspace On")
        self.backspace_button.clicked.connect(self._toggle_backspace)
        right_layout.addWidget(self.backspace_button)
        right_layout.addWidget(build_separator())

        self.fullscreen_button = build_footer_button("Fullscreen")
        self.fullscreen_button.clicked.connect(self._toggle_fullscreen)
        right_layout.addWidget(self.fullscreen_button)
        right_layout.addWidget(build_separator())

        self.new_entry_button = build_footer_button("New Entry")
        self.new_entry_button.clicked.connect(self.create_new_entry)
        right_layout.addWidget(self.new_entry_button)
        right_layout.addWidget(build_separator())

        self.theme_button = build_footer_button("Dark")
        self.theme_button.clicked.connect(self._toggle_theme)
        right_layout.addWidget(self.theme_button)
        right_layout.addWidget(build_separator())

        self.history_button = build_footer_button("History")
        self.history_button.clicked.connect(self._toggle_sidebar)
        right_layout.addWidget(self.history_button)

        layout.addWidget(right_controls, 0)
        return footer

    def _build_font_controls(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.font_size_button = build_footer_button(f"{self.font_size}px")
        self.font_size_button.clicked.connect(self._cycle_font_size)
        layout.addWidget(self.font_size_button)

        for label in ("Lato", "Arial", "System", "Serif"):
            layout.addWidget(build_separator())
            button = build_footer_button(label)
            button.clicked.connect(lambda _checked=False, key=label: self._set_font_preset(key))
            layout.addWidget(button)

        layout.addWidget(build_separator())
        self.random_font_button = build_footer_button("Random")
        self.random_font_button.clicked.connect(self._set_random_font)
        layout.addWidget(self.random_font_button)
        layout.addStretch(1)
        return widget

    def _build_transcript_controls(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.copy_transcript_button = build_footer_button("Copy Transcript")
        self.copy_transcript_button.clicked.connect(self._copy_transcript)
        layout.addWidget(self.copy_transcript_button)
        layout.addStretch(1)
        return widget

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(300)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(4)
        title = QLabel("History")
        title.setObjectName("SidebarTitle")
        header_layout.addWidget(title)

        path_row = QHBoxLayout()
        self.path_button = build_footer_button("Open Folder")
        self.path_button.setObjectName("PathButton")
        self.path_button.clicked.connect(self._open_documents_folder)
        path_row.addWidget(self.path_button)
        path_row.addStretch(1)
        header_layout.addLayout(path_row)

        path_label = QLabel(str(self.store.base_dir))
        path_label.setObjectName("SidebarPath")
        path_label.setWordWrap(True)
        header_layout.addWidget(path_label)
        layout.addWidget(header)

        self.entries_scroll = QScrollArea()
        self.entries_scroll.setObjectName("EntriesScroll")
        self.entries_scroll.setWidgetResizable(True)
        self.entries_container = QWidget()
        self.entries_layout = QVBoxLayout(self.entries_container)
        self.entries_layout.setContentsMargins(0, 0, 0, 0)
        self.entries_layout.setSpacing(8)
        self.entries_layout.addStretch(1)
        self.entries_scroll.setWidget(self.entries_container)
        layout.addWidget(self.entries_scroll, 1)
        return sidebar

    def _apply_theme(self) -> None:
        self.setStyleSheet(build_stylesheet(self.theme_name))
        self._refresh_entry_rows()
        self._refresh_footer_state()

    def _load_existing_entries(self) -> None:
        self.entries = self.store.load_entries()
        self._refresh_entry_rows()

        if self.entries and self.entries[0].entry_type == EntryType.VIDEO:
            self.create_new_entry()
            return

        if not self.entries:
            self.create_new_entry()
            return

        has_entry_today = any(self.store.is_entry_from_today(entry) for entry in self.entries)
        has_empty_text_today = any(
            self.store.is_entry_from_today(entry)
            and entry.entry_type == EntryType.TEXT
            and entry.preview_text == ""
            for entry in self.entries
        )
        has_only_welcome_entry = self.store.is_welcome_entry_only(self.entries)

        if not has_entry_today and not has_only_welcome_entry:
            self.create_new_entry()
            return

        if has_empty_text_today:
            today_entry = next(
                entry
                for entry in self.entries
                if self.store.is_entry_from_today(entry)
                and entry.entry_type == EntryType.TEXT
                and entry.preview_text == ""
            )
            self.select_entry(today_entry.id)
            return

        self.select_entry(self.entries[0].id)

    def create_new_entry(self) -> None:
        self.flush_autosave()
        entry = HumanEntry.create_new()
        self.entries.insert(0, entry)
        initial_text = self.store.load_default_message() if len(self.entries) == 1 else ""
        self.store.save_text_entry(entry, initial_text)
        self.store.update_text_preview(entry, initial_text)
        self._refresh_entry_rows()
        self.select_entry(entry.id)
        self.statusBar().showMessage("New entry created", 2000)

    def current_entry(self) -> HumanEntry | None:
        if self.selected_entry_id is None:
            return None
        return next((entry for entry in self.entries if entry.id == self.selected_entry_id), None)

    def select_entry(self, entry_id: UUID) -> None:
        self.flush_autosave()
        entry = next((item for item in self.entries if item.id == entry_id), None)
        if entry is None:
            return

        self.selected_entry_id = entry_id
        for candidate_id, row in self.row_widgets.items():
            row.set_selected(candidate_id == entry_id)

        if entry.entry_type == EntryType.VIDEO and entry.video_filename:
            self.current_video_path = self.store.resolved_video_path(entry.video_filename)
            self.selected_video_has_transcript = (
                self.store.load_transcript_text(entry.video_filename) is not None
            )
            self.content_stack.setCurrentIndex(1)
            self.video_panel.load_video(self.current_video_path)
        else:
            self.current_video_path = None
            self.selected_video_has_transcript = False
            self.video_panel.load_video(None)
            self.content_stack.setCurrentIndex(0)
            self.loading_entry = True
            self.text_editor.blockSignals(True)
            self.text_editor.setPlainText(self.store.load_text_entry(entry))
            self.text_editor.blockSignals(False)
            self.loading_entry = False
            self.text_editor.setPlaceholderText(self._next_placeholder())

        self._refresh_footer_state()

    def _next_placeholder(self) -> str:
        return random.choice(self.placeholder_options)

    def _schedule_autosave(self) -> None:
        if self.loading_entry:
            return
        entry = self.current_entry()
        if entry is None or entry.entry_type != EntryType.TEXT:
            return
        self.autosave_timer.start(180)

    def flush_autosave(self) -> None:
        if self.loading_entry:
            return
        entry = self.current_entry()
        if entry is None or entry.entry_type != EntryType.TEXT:
            return
        text = self.text_editor.toPlainText()
        self.store.save_text_entry(entry, text)
        self.store.update_text_preview(entry, text)
        self._update_row(entry)

    def _refresh_entry_rows(self) -> None:
        while self.entries_layout.count():
            item = self.entries_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.row_widgets.clear()

        for entry in self.entries:
            thumbnail_path = (
                self.store.thumbnail_path(entry.video_filename)
                if entry.video_filename and self.store.thumbnail_path(entry.video_filename).exists()
                else None
            )
            row = EntryRowWidget(entry, self.theme_name, thumbnail_path)
            row.clicked.connect(self.select_entry)
            row.exportRequested.connect(self._export_entry_by_id)
            row.deleteRequested.connect(self._delete_entry_by_id)
            row.set_selected(entry.id == self.selected_entry_id)
            self.entries_layout.addWidget(row)
            self.row_widgets[entry.id] = row

        self.entries_layout.addStretch(1)

    def _update_row(self, entry: HumanEntry) -> None:
        row = self.row_widgets.get(entry.id)
        if row is None:
            self._refresh_entry_rows()
            return
        thumbnail_path = (
            self.store.thumbnail_path(entry.video_filename)
            if entry.video_filename and self.store.thumbnail_path(entry.video_filename).exists()
            else None
        )
        row.update_entry(entry, self.theme_name, thumbnail_path)

    def _refresh_footer_state(self) -> None:
        self.font_size_button.setText(f"{self.font_size}px")
        self.random_font_button.setText(
            f"Random [{self.current_random_font}]" if self.current_random_font else "Random"
        )
        self.timer_button.setText(self._timer_text())
        self.backspace_button.setText("Backspace Off" if self.backspace_disabled else "Backspace On")
        self.fullscreen_button.setText("Minimize" if self.isFullScreen() else "Fullscreen")
        self.theme_button.setText("Light" if self.theme_name == "dark" else "Dark")
        is_video = self.current_video_path is not None
        self.footer_left_stack.setCurrentIndex(1 if is_video else 0)
        self.copy_transcript_button.setEnabled(self.selected_video_has_transcript)
        self.backspace_button.setEnabled(not is_video)
        self.text_editor.set_backspace_disabled(self.backspace_disabled and not is_video)

    def _timer_text(self) -> str:
        minutes, seconds = divmod(self.time_remaining, 60)
        return f"{minutes}:{seconds:02d}"

    def _toggle_timer(self) -> None:
        self.timer_running = not self.timer_running
        if self.timer_running:
            self.session_timer.start()
        else:
            self.session_timer.stop()
        self._refresh_footer_state()

    def _reset_timer(self) -> None:
        self.timer_running = False
        self.session_timer.stop()
        self.time_remaining = 900
        self._refresh_footer_state()

    def _adjust_timer_minutes(self, delta_minutes: int) -> None:
        current_minutes = max(0, self.time_remaining // 60)
        next_minutes = max(0, min(45, current_minutes + delta_minutes))
        self.time_remaining = next_minutes * 60
        if self.time_remaining == 0:
            self.timer_running = False
            self.session_timer.stop()
        self._refresh_footer_state()

    def _tick_session_timer(self) -> None:
        if not self.timer_running:
            return
        if self.time_remaining > 0:
            self.time_remaining -= 1
            self._refresh_footer_state()
            return
        self.timer_running = False
        self.session_timer.stop()
        self.statusBar().showMessage("Session complete", 3000)

    def _cycle_font_size(self) -> None:
        try:
            current_index = self.font_sizes.index(self.font_size)
        except ValueError:
            current_index = 0
        next_index = (current_index + 1) % len(self.font_sizes)
        self.font_size = self.font_sizes[next_index]
        apply_editor_font(self.text_editor, self.selected_font_family, self.font_size)
        self.settings.setValue("fontSize", self.font_size)
        self._refresh_footer_state()

    def _set_font_preset(self, preset_key: str) -> None:
        self.current_random_font = ""
        self.selected_font_family = self.font_presets[preset_key]
        apply_editor_font(self.text_editor, self.selected_font_family, self.font_size)
        self.settings.setValue("fontFamily", self.selected_font_family)
        self._refresh_footer_state()

    def _set_random_font(self) -> None:
        families = self.available_families
        if not families:
            return
        self.current_random_font = random.choice(families)
        self.selected_font_family = self.current_random_font
        apply_editor_font(self.text_editor, self.selected_font_family, self.font_size)
        self.settings.setValue("fontFamily", self.selected_font_family)
        self._refresh_footer_state()

    def _toggle_backspace(self) -> None:
        self.backspace_disabled = not self.backspace_disabled
        self._refresh_footer_state()

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self._refresh_footer_state()

    def _toggle_theme(self) -> None:
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.settings.setValue("colorScheme", self.theme_name)
        self._apply_theme()

    def _toggle_sidebar(self) -> None:
        self.sidebar_visible = not self.sidebar_visible
        self.sidebar.setVisible(self.sidebar_visible)

    def _open_documents_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.base_dir)))

    def _current_chat_source_text(self) -> str:
        entry = self.current_entry()
        if entry and entry.entry_type == EntryType.VIDEO and entry.video_filename:
            return (self.store.load_transcript_text(entry.video_filename) or "").strip()
        return self.text_editor.toPlainText().strip()

    def _current_prompt(self, provider: str = "gpt") -> str:
        intro = AI_CHAT_PROMPT if provider == "gpt" else CLAUDE_PROMPT
        return f"{intro}\n\n{self._current_chat_source_text()}".strip()

    def _copy_prompt_to_clipboard(self) -> None:
        QApplication.clipboard().setText(self._current_prompt("gpt"))
        self.statusBar().showMessage("Prompt copied", 2000)

    def _copy_transcript(self) -> None:
        entry = self.current_entry()
        if entry is None or not entry.video_filename:
            return
        transcript = self.store.load_transcript_text(entry.video_filename)
        if not transcript:
            return
        QApplication.clipboard().setText(transcript)
        self.statusBar().showMessage("Transcript copied", 2000)

    def _show_chat_menu(self) -> None:
        menu = QMenu(self)
        source_text = self._current_chat_source_text()
        entry = self.current_entry()
        is_video = entry is not None and entry.entry_type == EntryType.VIDEO

        if is_video and not source_text:
            action = menu.addAction("Add a transcript or notes first")
            action.setEnabled(False)
        elif not is_video and source_text.startswith("Hi. Welcome to Freewrite"):
            action = menu.addAction("Write your own entry before chatting")
            action.setEnabled(False)
        elif not is_video and len(source_text) < 350:
            action = menu.addAction("Freewrite for at least 5 minutes first")
            action.setEnabled(False)
        elif len(f"https://chat.openai.com/?prompt={quote(self._current_prompt('gpt'))}") > 6000:
            action = menu.addAction("Entry is long. Copy the full prompt instead.")
            action.setEnabled(False)
            menu.addSeparator()
            menu.addAction("Copy Prompt", self._copy_prompt_to_clipboard)
        else:
            menu.addAction("ChatGPT", lambda: self._open_chat_service("gpt"))
            menu.addAction("Claude", lambda: self._open_chat_service("claude"))
            menu.addSeparator()
            menu.addAction("Copy Prompt", self._copy_prompt_to_clipboard)

        menu.popup(self.chat_button.mapToGlobal(self.chat_button.rect().bottomLeft()))

    def _open_chat_service(self, provider: str) -> None:
        prompt = self._current_prompt(provider)
        encoded = quote(prompt)
        if provider == "gpt":
            url = QUrl(f"https://chat.openai.com/?prompt={encoded}")
        else:
            url = QUrl(f"https://claude.ai/new?q={encoded}")
        QDesktopServices.openUrl(url)

    def _start_video_entry(self) -> None:
        recorder = VideoRecorderDialog(self)
        if recorder.exec() != QDialog.DialogCode.Accepted or recorder.recorded_path is None:
            return

        transcript_dialog = TranscriptDialog(self)
        transcript = None
        if transcript_dialog.exec() == QDialog.DialogCode.Accepted:
            if transcript_dialog.decision == "save":
                transcript = transcript_dialog.transcript or None
            elif transcript_dialog.decision == "skip":
                transcript = None
        else:
            if recorder.recorded_path.exists():
                recorder.recorded_path.unlink(missing_ok=True)
            return

        replacement = self.current_entry()
        if replacement and replacement.entry_type == EntryType.TEXT:
            if self.text_editor.toPlainText().strip():
                replacement = None
        else:
            replacement = None

        saved_entry, saved_video_path = self.store.save_video_entry(
            recorder.recorded_path,
            transcript,
            replacement_entry=replacement,
            thumbnail_image=recorder.last_frame_image,
        )
        if recorder.recorded_path.exists():
            recorder.recorded_path.unlink(missing_ok=True)

        if replacement:
            index = next((i for i, item in enumerate(self.entries) if item.id == replacement.id), None)
            if index is not None:
                self.entries[index] = saved_entry
        else:
            self.entries.insert(0, saved_entry)

        self.entries.sort(
            key=self._entry_sort_key,
            reverse=True,
        )
        self._refresh_entry_rows()
        self.select_entry(saved_entry.id)
        self.statusBar().showMessage(f"Saved video to {saved_video_path}", 3000)

    def _delete_entry_by_id(self, entry_id: UUID) -> None:
        entry = next((item for item in self.entries if item.id == entry_id), None)
        if entry is None:
            return

        answer = QMessageBox.question(
            self,
            "Delete entry",
            "Delete this entry and its local files?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self.store.delete_entry(entry)
        self.entries = [item for item in self.entries if item.id != entry_id]
        self._refresh_entry_rows()

        if self.selected_entry_id == entry_id:
            if self.entries:
                self.select_entry(self.entries[0].id)
            else:
                self.create_new_entry()

    def _export_entry_by_id(self, entry_id: UUID) -> None:
        entry = next((item for item in self.entries if item.id == entry_id), None)
        if entry is None:
            return

        if self.selected_entry_id == entry_id:
            self.flush_autosave()

        export_content = self.store.extract_export_content(entry)
        suggested = f"{self._extract_title(export_content, entry.date)}.pdf"
        file_path, _ = QFileDialog.getSaveFileName(self, "Export PDF", suggested, "PDF Files (*.pdf)")
        if not file_path:
            return

        self._write_pdf(Path(file_path), export_content)
        self.statusBar().showMessage(f"Exported {Path(file_path).name}", 3000)

    def _extract_title(self, content: str, date_label: str) -> str:
        cleaned = re.sub(r"\s+", " ", content).strip()
        if not cleaned:
            return f"entry-{date_label.replace(' ', '-').lower()}"
        words = [
            re.sub(r"[^a-z0-9]+", "", word.lower())
            for word in cleaned.split(" ")
        ]
        words = [word for word in words if word]
        if not words:
            return f"entry-{date_label.replace(' ', '-').lower()}"
        return "-".join(words[:4])

    def _write_pdf(self, path: Path, content: str) -> None:
        writer = QPdfWriter(str(path))
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.Letter))
        writer.setResolution(96)

        document = QTextDocument()
        document.setDocumentMargin(42)
        document.setDefaultFont(QFont(self.selected_font_family, self.font_size))
        escaped = html.escape(content.strip()).replace("\n", "<br>")
        document.setHtml(f"<div style='line-height:1.55'>{escaped}</div>")
        document.print(writer)

    def _entry_sort_key(self, entry: HumanEntry) -> tuple[datetime, str]:
        parsed = self.store.parse_canonical_entry_filename(entry.filename)
        return (parsed.timestamp if parsed else datetime.min, entry.filename)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.flush_autosave()
        self.settings.setValue("fontFamily", self.selected_font_family)
        self.settings.setValue("fontSize", self.font_size)
        self.settings.setValue("timerSeconds", self.time_remaining)
        super().closeEvent(event)
