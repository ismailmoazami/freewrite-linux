from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QEvent, QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .models import EntryType, HumanEntry
from .styles import THEMES


class FreewriteTextEdit(QPlainTextEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backspace_disabled = False
        self.setObjectName("Editor")
        self.setFrameStyle(0)
        self.setTabChangesFocus(False)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(self.wordWrapMode())

    def set_backspace_disabled(self, disabled: bool) -> None:
        self._backspace_disabled = disabled

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if self._backspace_disabled and event.key() in (
            Qt.Key.Key_Backspace,
            Qt.Key.Key_Delete,
        ):
            event.accept()
            return
        super().keyPressEvent(event)


class TimerButton(QPushButton):
    singleClicked = pyqtSignal()
    doubleClicked = pyqtSignal()
    wheelAdjusted = pyqtSignal(int)

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self.singleClicked.emit)
        self.setObjectName("FooterButton")

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            if self._click_timer.isActive():
                self._click_timer.stop()
                self.doubleClicked.emit()
            else:
                self._click_timer.start(220)
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # type: ignore[override]
        angle = event.angleDelta().y()
        if angle == 0:
            event.ignore()
            return
        self.wheelAdjusted.emit(5 if angle > 0 else -5)
        event.accept()


class EntryRowWidget(QFrame):
    clicked = pyqtSignal(object)
    exportRequested = pyqtSignal(object)
    deleteRequested = pyqtSignal(object)

    def __init__(self, entry: HumanEntry, theme_name: str, thumbnail_path: Path | None) -> None:
        super().__init__()
        self.entry = entry
        self.theme_name = theme_name
        self.hovered = False
        self.selected = False
        self.thumbnail_path = thumbnail_path
        self.setObjectName("EntryRow")
        self.setProperty("hovered", False)
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        self.thumbnail_label = QLabel()
        self.thumbnail_label.setFixedSize(46, 46)
        self.thumbnail_label.setScaledContents(True)
        layout.addWidget(self.thumbnail_label)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        self.preview_label = QLabel()
        self.preview_label.setObjectName("EntryPreview")
        self.preview_label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.preview_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.date_label = QLabel()
        self.date_label.setObjectName("EntryDate")
        text_layout.addWidget(self.preview_label)
        text_layout.addWidget(self.date_label)
        layout.addLayout(text_layout, 1)

        self.actions = QWidget()
        actions_layout = QHBoxLayout(self.actions)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(2)

        self.export_button = QToolButton()
        self.export_button.setObjectName("RowIconButton")
        self.export_button.setAutoRaise(True)
        self.export_button.setToolTip("Export PDF")
        export_icon = QIcon.fromTheme("document-save")
        if export_icon.isNull():
            export_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton)
        self.export_button.setIcon(export_icon)
        self.export_button.clicked.connect(lambda: self.exportRequested.emit(self.entry.id))
        actions_layout.addWidget(self.export_button)

        self.delete_button = QToolButton()
        self.delete_button.setObjectName("RowIconButton")
        self.delete_button.setAutoRaise(True)
        self.delete_button.setToolTip("Delete entry")
        delete_icon = QIcon.fromTheme("user-trash")
        if delete_icon.isNull():
            delete_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        self.delete_button.setIcon(delete_icon)
        self.delete_button.clicked.connect(lambda: self.deleteRequested.emit(self.entry.id))
        actions_layout.addWidget(self.delete_button)

        layout.addWidget(self.actions, 0, Qt.AlignmentFlag.AlignTop)
        self.actions.hide()
        self.refresh()

    def refresh(self) -> None:
        self.preview_label.setText(self.entry.preview_text or "Untitled")
        self.date_label.setText(self.entry.date)
        self._update_thumbnail()
        self._apply_state()

    def update_entry(self, entry: HumanEntry, theme_name: str, thumbnail_path: Path | None) -> None:
        self.entry = entry
        self.theme_name = theme_name
        self.thumbnail_path = thumbnail_path
        self.refresh()

    def set_selected(self, selected: bool) -> None:
        self.selected = selected
        self._apply_state()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self.hovered = True
        self._apply_state()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self.hovered = False
        self._apply_state()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.entry.id)
        super().mouseReleaseEvent(event)

    def _apply_state(self) -> None:
        self.setProperty("hovered", self.hovered)
        self.setProperty("selected", self.selected)
        self.actions.setVisible(self.hovered or self.selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def _update_thumbnail(self) -> None:
        if self.entry.entry_type == EntryType.VIDEO and self.thumbnail_path and self.thumbnail_path.exists():
            pixmap = QPixmap(str(self.thumbnail_path)).scaled(
                46,
                46,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.thumbnail_label.setPixmap(pixmap)
            return

        theme = THEMES[self.theme_name]
        if self.entry.entry_type == EntryType.VIDEO:
            self.thumbnail_label.setText("Video")
            self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.thumbnail_label.setStyleSheet(
                f"background:{theme['surface_alt']}; color:{theme['muted']}; border-radius:12px; font-size:11px;"
            )
        else:
            self.thumbnail_label.setPixmap(QPixmap())
            self.thumbnail_label.setText("")
            self.thumbnail_label.setStyleSheet("background: transparent;")


def build_footer_button(text: str, tooltip: str | None = None) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("FooterButton")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def build_separator() -> QLabel:
    label = QLabel("•")
    label.setObjectName("MutedLabel")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


def apply_editor_font(editor: FreewriteTextEdit, family: str, size: int) -> None:
    font = QFont(family, size)
    editor.setFont(font)
