from __future__ import annotations


THEMES = {
    "light": {
        "root": "#f2ede2",
        "panel": "#fcf8f0",
        "surface": "#fffdf8",
        "surface_alt": "#f6efe2",
        "surface_hover": "#f0e6d4",
        "border": "#e4d8c1",
        "text": "#201d18",
        "muted": "#746a5c",
        "button_hover": "#e9dcc4",
        "button_active": "#d8b07e",
        "status": "#fffaf1",
        "shadow": "#d8cfbf",
    },
    "dark": {
        "root": "#0e1114",
        "panel": "#14181d",
        "surface": "#171c21",
        "surface_alt": "#1c2229",
        "surface_hover": "#232c35",
        "border": "#2c3440",
        "text": "#edf0eb",
        "muted": "#97a1ac",
        "button_hover": "#252d37",
        "button_active": "#73482f",
        "status": "#14181d",
        "shadow": "#090b0f",
    },
}


def build_stylesheet(theme_name: str) -> str:
    theme = THEMES[theme_name]
    return f"""
    QWidget#Root {{
        background: {theme["root"]};
        color: {theme["text"]};
    }}
    QFrame#ContentCard {{
        background: {theme["surface"]};
        border: 1px solid {theme["border"]};
        border-radius: 24px;
    }}
    QFrame#FooterBar {{
        background: transparent;
        border-top: 1px solid {theme["border"]};
    }}
    QPlainTextEdit#Editor {{
        background: transparent;
        border: none;
        color: {theme["text"]};
        selection-background-color: {theme["button_active"]};
        selection-color: {theme["text"]};
        padding: 28px 34px 26px 34px;
    }}
    QLabel#MutedLabel, QLabel#SidebarPath {{
        color: {theme["muted"]};
    }}
    QPushButton#FooterButton, QPushButton#PathButton, QPushButton#GhostButton, QToolButton#RowIconButton {{
        background: transparent;
        border: none;
        color: {theme["muted"]};
        padding: 6px 8px;
        border-radius: 10px;
    }}
    QPushButton#FooterButton:hover, QPushButton#PathButton:hover, QPushButton#GhostButton:hover, QToolButton#RowIconButton:hover {{
        background: {theme["button_hover"]};
        color: {theme["text"]};
    }}
    QPushButton#FooterButton:pressed, QPushButton#PathButton:pressed, QPushButton#GhostButton:pressed, QToolButton#RowIconButton:pressed {{
        background: {theme["button_active"]};
        color: {theme["text"]};
    }}
    QPushButton#FooterButton:disabled, QPushButton#GhostButton:disabled {{
        color: {theme["muted"]};
        opacity: 0.6;
    }}
    QFrame#Sidebar {{
        background: {theme["panel"]};
        border: 1px solid {theme["border"]};
        border-radius: 24px;
    }}
    QScrollArea#EntriesScroll {{
        border: none;
        background: transparent;
    }}
    QFrame#EntryRow {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 16px;
    }}
    QFrame#EntryRow[hovered="true"] {{
        background: {theme["surface_hover"]};
    }}
    QFrame#EntryRow[selected="true"] {{
        background: {theme["surface_alt"]};
        border: 1px solid {theme["border"]};
    }}
    QLabel#EntryPreview {{
        color: {theme["text"]};
        font-size: 13px;
    }}
    QLabel#EntryDate {{
        color: {theme["muted"]};
        font-size: 11px;
    }}
    QLabel#SidebarTitle {{
        color: {theme["text"]};
        font-size: 14px;
        font-weight: 600;
    }}
    QLabel#StatusBarLabel {{
        color: {theme["muted"]};
    }}
    QMenu {{
        background: {theme["panel"]};
        border: 1px solid {theme["border"]};
        color: {theme["text"]};
        padding: 6px;
    }}
    QMenu::item {{
        padding: 8px 14px;
        border-radius: 8px;
        margin: 2px 4px;
    }}
    QMenu::item:selected {{
        background: {theme["button_hover"]};
    }}
    QMenu::separator {{
        height: 1px;
        background: {theme["border"]};
        margin: 6px 8px;
    }}
    QDialog {{
        background: {theme["surface"]};
        color: {theme["text"]};
    }}
    QDialog QPushButton {{
        background: {theme["surface_alt"]};
        color: {theme["text"]};
        border: 1px solid {theme["border"]};
        padding: 8px 14px;
        border-radius: 12px;
    }}
    QDialog QPushButton:hover {{
        background: {theme["button_hover"]};
    }}
    QFrame#VideoSurface {{
        background: #000;
        border-radius: 24px;
    }}
    """
