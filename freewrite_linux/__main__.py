from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from .app import FreewriteLinuxWindow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Freewrite for Linux")
    parser.add_argument("--data-dir", type=Path, help="Override the Freewrite data directory")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Open the app offscreen and exit immediately after constructing the window",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("Freewrite")
    app.setOrganizationName("freewrite")
    app.setFont(QFont("Ubuntu", 11))

    window = FreewriteLinuxWindow(args.data_dir, enable_multimedia=not args.smoke_test)
    window.show()

    if args.smoke_test:
        QTimer.singleShot(250, app.quit)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
