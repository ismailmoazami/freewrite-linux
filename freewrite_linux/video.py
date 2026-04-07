from __future__ import annotations

from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

from PyQt6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import (
    QAudioOutput,
    QAudioInput,
    QCamera,
    QMediaCaptureSession,
    QMediaDevices,
    QMediaFormat,
    QMediaPlayer,
    QMediaRecorder,
    QVideoFrame,
)
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class VideoPlayerPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(1.0)
        self.player.setAudioOutput(self.audio_output)
        self.video_widget = QVideoWidget(self)
        self.player.setVideoOutput(self.video_widget)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(self.video_widget)

    def load_video(self, path: Path | None) -> None:
        if path is None:
            self.player.stop()
            self.player.setSource(QUrl())
            return
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def suspend(self, suspended: bool) -> None:
        if suspended:
            self.player.pause()
        elif self.player.source().isValid():
            self.player.play()


class NullVideoPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        message = QLabel("Video playback is disabled for this smoke test run.")
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        message.setWordWrap(True)
        layout.addWidget(message, 1)

    def load_video(self, path: Path | None) -> None:
        _ = path

    def suspend(self, suspended: bool) -> None:
        _ = suspended


class TranscriptDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add transcript")
        self.resize(640, 380)
        self.decision = "skip"

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Automatic speech transcription is not available in this environment yet. "
            "You can still save an optional transcript or quick notes with the video."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText("Optional transcript or notes")
        layout.addWidget(self.editor, 1)

        buttons = QHBoxLayout()
        discard = QPushButton("Discard Video")
        skip = QPushButton("Save Without Transcript")
        save = QPushButton("Save Video")
        discard.clicked.connect(self._discard)
        skip.clicked.connect(self._skip)
        save.clicked.connect(self._save)
        buttons.addWidget(discard)
        buttons.addStretch(1)
        buttons.addWidget(skip)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    @property
    def transcript(self) -> str:
        return self.editor.toPlainText().strip()

    def _discard(self) -> None:
        self.decision = "discard"
        self.reject()

    def _skip(self) -> None:
        self.decision = "skip"
        self.accept()

    def _save(self) -> None:
        self.decision = "save"
        self.accept()


class VideoRecorderDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Video Entry")
        self.setModal(True)
        self.resize(1100, 720)
        self.recorded_path: Path | None = None
        self.actual_location: Path | None = None
        self.last_frame_image: QImage | None = None
        self._waiting_to_finish = False
        self._discard_after_stop = False

        self.video_inputs = QMediaDevices.videoInputs()
        self.audio_inputs = QMediaDevices.audioInputs()
        self.can_record = bool(self.video_inputs) and bool(self.audio_inputs)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        self.surface = QVideoWidget(self)
        self.surface.setObjectName("VideoSurface")
        layout.addWidget(self.surface, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)

        self.state_label = QLabel("Ready")
        footer.addWidget(self.state_label)

        self.timer_label = QLabel("0:00")
        footer.addWidget(self.timer_label)
        footer.addStretch(1)

        self.record_button = QPushButton("Start Recording")
        self.record_button.clicked.connect(self.toggle_recording)
        footer.addWidget(self.record_button)

        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.close_recorder)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)

        self.capture_session = QMediaCaptureSession(self)
        self.camera = None
        self.audio_input = None
        self.recorder = QMediaRecorder(self)
        self.capture_session.setRecorder(self.recorder)
        self.capture_session.setVideoOutput(self.surface)

        self.media_format, self.output_suffix = self._choose_media_format()
        self.recorder.setMediaFormat(self.media_format)
        self.recorder.setQuality(QMediaRecorder.Quality.VeryHighQuality)

        self.recorder.durationChanged.connect(self._update_duration)
        self.recorder.recorderStateChanged.connect(self._handle_recorder_state)
        self.recorder.actualLocationChanged.connect(self._handle_actual_location)
        self.recorder.errorChanged.connect(self._handle_error)

        video_sink = self.surface.videoSink()
        if video_sink is not None:
            video_sink.videoFrameChanged.connect(self._capture_video_frame)

        self._setup_devices()

    def _setup_devices(self) -> None:
        if not self.can_record:
            self.state_label.setText("Camera or microphone unavailable")
            self.record_button.setEnabled(False)
            return

        self.camera = QCamera(QMediaDevices.defaultVideoInput(), self)
        self.audio_input = QAudioInput(QMediaDevices.defaultAudioInput(), self)
        self.capture_session.setCamera(self.camera)
        self.capture_session.setAudioInput(self.audio_input)
        self.camera.start()

    def _choose_media_format(self) -> tuple[QMediaFormat, str]:
        preferred = [
            (QMediaFormat.FileFormat.MPEG4, QMediaFormat.VideoCodec.H264, QMediaFormat.AudioCodec.AAC, ".mp4"),
            (QMediaFormat.FileFormat.QuickTime, QMediaFormat.VideoCodec.H264, QMediaFormat.AudioCodec.AAC, ".mov"),
            (QMediaFormat.FileFormat.Matroska, QMediaFormat.VideoCodec.VP9, QMediaFormat.AudioCodec.Opus, ".mkv"),
            (QMediaFormat.FileFormat.WebM, QMediaFormat.VideoCodec.VP9, QMediaFormat.AudioCodec.Opus, ".webm"),
        ]
        for file_format, video_codec, audio_codec, suffix in preferred:
            fmt = QMediaFormat()
            fmt.setFileFormat(file_format)
            fmt.setVideoCodec(video_codec)
            fmt.setAudioCodec(audio_codec)
            if fmt.isSupported(QMediaFormat.ConversionMode.Encode):
                return fmt, suffix
        return QMediaFormat(), ".mp4"

    def toggle_recording(self) -> None:
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.RecordingState:
            self._waiting_to_finish = True
            self.record_button.setEnabled(False)
            self.recorder.stop()
            return

        temp_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation) or gettempdir()
        self.recorded_path = Path(temp_dir) / f"{uuid4()}{self.output_suffix}"
        self.actual_location = None
        self._waiting_to_finish = False
        self._discard_after_stop = False
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(self.recorded_path)))
        self.recorder.record()

    def close_recorder(self) -> None:
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.RecordingState:
            self._discard_after_stop = True
            self._waiting_to_finish = True
            self.recorder.stop()
            return
        self._cleanup_partial_recording()
        self.reject()

    def _update_duration(self, duration_ms: int) -> None:
        total_seconds = duration_ms // 1000
        minutes, seconds = divmod(total_seconds, 60)
        self.timer_label.setText(f"{minutes}:{seconds:02d}")

    def _handle_actual_location(self, url: QUrl) -> None:
        local_file = url.toLocalFile()
        if local_file:
            self.actual_location = Path(local_file)

    def _handle_error(self) -> None:
        if self.recorder.error() == QMediaRecorder.Error.NoError:
            return
        self.state_label.setText(self.recorder.errorString() or "Recording error")
        self.record_button.setEnabled(True)

    def _handle_recorder_state(self, state: QMediaRecorder.RecorderState) -> None:
        if state == QMediaRecorder.RecorderState.RecordingState:
            self.state_label.setText("Recording")
            self.record_button.setEnabled(True)
            self.record_button.setText("Stop Recording")
            return

        self.record_button.setText("Start Recording")
        self.record_button.setEnabled(self.can_record)
        self.state_label.setText("Ready")

        if self._waiting_to_finish:
            self._waiting_to_finish = False
            QTimer.singleShot(200, self._finalize_stop)

    def _finalize_stop(self) -> None:
        target_path = self.actual_location or self.recorded_path
        if self._discard_after_stop:
            if target_path and target_path.exists():
                target_path.unlink(missing_ok=True)
            self.reject()
            return

        if target_path is not None and target_path.exists():
            self.recorded_path = target_path
            self.accept()
            return

        self.state_label.setText("Recording could not be saved")

    def _capture_video_frame(self, frame: QVideoFrame) -> None:
        if not frame.isValid():
            return
        image = frame.toImage()
        if not image.isNull():
            self.last_frame_image = image.copy()

    def _cleanup_partial_recording(self) -> None:
        target = self.actual_location or self.recorded_path
        if target and target.exists():
            target.unlink(missing_ok=True)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.camera is not None:
            self.camera.stop()
        super().closeEvent(event)
