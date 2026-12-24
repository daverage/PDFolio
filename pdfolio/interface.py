"""Shared desktop appearance and small vector toolbar glyphs."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

GLYPHS = {
    "Undo": "M9 5 3 11l6 6M3 11h10q8 0 8 8",
    "Redo": "M15 5l6 6-6 6m6-6H11q-8 0-8 8",
    "Rotate": "M21 10a9 9 0 1 0-2 8m2-14v6h-6",
    "Earlier": "M20 12H4m7-7-7 7 7 7",
    "Later": "M4 12h16m-7-7 7 7-7 7",
    "Remove": "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
    "Add files": "M12 4v16M4 12h16",
    "Assist": "M10 4q0 9 8 9-8 0-8 9 0-9-8-9 8 0 8-9M19 2v6m-3-3h6",
    "Document health": "M4 3h16v18H4ZM8 12l3 3 5-6",
    "Export PDF": "M12 15V3m-5 5 5-5 5 5M4 14v6h16v-6",
    "PDF to Word": "M5 2h10l4 4v16H5ZM14 2v5h5M8 11h8M8 15h8M8 19h5",
    "PDF to Excel": "M3 4h18v16H3ZM3 9h18M3 14h18M9 4v16M15 4v16",
    "Extract text": "M3 5h18M3 10h13M3 15h16M3 20h10",
    "Extract images": "M3 4h18v16H3ZM3 17l5-5 4 4 4-6 5 7M8 8h1",
    "Convert && extract": "M4 8h15l-4-4m5 12H5l4 4",
    "Extract pages": "M5 7v14h12V7ZM9 3h12v14",
    "Split before": "M4 4v16M20 4v16M12 2v4m0 4v4m0 4v4",
}


def glyph(label, light=False):
    color = "white" if light else "#304365"
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{GLYPHS[label]}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap(40, 40)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(pix)


def apply_style(app):
    app.setStyle("Fusion")
    palette = app.style().standardPalette()
    for role, color in [
        ("Window", "#f5f7fb"),
        ("WindowText", "#172844"),
        ("Text", "#172844"),
        ("Base", "#ffffff"),
        ("ButtonText", "#172844"),
        ("Highlight", "#0b7167"),
        ("HighlightedText", "#ffffff"),
    ]:
        palette.setColor(getattr(QPalette, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet("""
        QWidget { font-size: 13px; }
        QFrame#header { background:#142641; }
        QLabel#sectionTitle { color:#142641; font-size:21px; font-weight:700; }
        QLabel#detail { color:#144943; background:#e0f3ef; padding:12px; border-radius:8px; }
        QLineEdit#request { padding:10px; font-size:14px; }
        QLabel#brand { color:white; font-size:23px; font-weight:700; }
        QLabel#title { color:#142641; font-size:26px; font-weight:700; }
        QLabel#hint { color:#536781; }
        QMenu { background:white; padding:6px; border:1px solid #cad4e1; }
        QMenu::item { padding:7px 24px 7px 12px; border-radius:5px; }
        QMenu::item:selected { background:#def4ef; color:#10463f; }
        QMenu::separator { height:1px; background:#e4ebf4; margin:4px; }
        QPushButton { background:white; border:1px solid #cbd6e4; border-radius:7px; padding:8px 11px; color:#223858; font-weight:600; }
        QPushButton#shortcut { padding:17px 20px; font-size:14px; border-radius:10px; }
        QPushButton:checked {background:#dcf5f0;border:2px solid #0b7167;color:#10534d;}
        QPushButton:hover { background:#e2f5f2; border-color:#57ab9e; }
        QPushButton:pressed { background:#c9ece8; }
        QPushButton::menu-indicator { subcontrol-position:right center; right:6px; }
        QPushButton#primary { color:white; background:#08786e; border-color:#08786e; padding:10px 18px; }
        QPushButton#primary:hover { background:#066057; }
        QFrame#header QPushButton {color:white; background:#243a59; border-color:#425878; padding:9px 13px;}
        QFrame#header QPushButton:hover {background:#365074;}
        QFrame#header QPushButton#primary {background:#08786e; border-color:#29b5a0;}
        QFrame#header QPushButton#primary:hover {background:#096259;}
        QFrame#header QPushButton:disabled {color:#b2c0d0; background:#243651; border-color:#334967;}
        QPushButton:disabled, QPushButton#primary:disabled { color:#74839b; background:#eef2f7; border-color:#dce3ed; }
        QPushButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox#pageNumber:focus {border:2px solid #2e91df;}
        QFrame#empty { background:white; border:2px dashed #acbdcf; border-radius:16px; }
        QLineEdit,QPlainTextEdit,QSpinBox#pageNumber,QComboBox,QListWidget {background:white; border:1px solid #bdcbdc; border-radius:6px; padding:5px;}
        QSpinBox { min-height:30px; }
        QSpinBox#pageNumber { min-height:20px; }
        QSpinBox#pageNumber:read-only { color:#536781; background:transparent; border:none; padding:0; }
        QTextBrowser,QTableWidget { background:white; color:#172844; border:1px solid #c4d4df; border-radius:8px; padding:8px; }
        QTableWidget { gridline-color:#d8e3eb; alternate-background-color:#f1f7fa; }
        QHeaderView::section { background:#e0f3ef; color:#134b4a; border:none; padding:5px; }
        QTabWidget::pane {border:1px solid #d5dfe9; border-radius:6px;}
        QTabBar::tab {padding:10px 11px; color:#4b5f79;}
        QTabBar::tab:selected {color:#075f57; border-bottom:3px solid #08786e; font-weight:bold;}
        QListWidget::item {padding:4px;}
        QListWidget#pages {background:#e6ecf4; border:none; border-radius:12px; padding:10px;}
        QListWidget#pages::item {background:#f9fbff; border:2px solid #d7e0ec; border-radius:9px; color:#2d4260;}
        QListWidget#pages::item:hover {background:white; border-color:#94acbc;}
        QListWidget#pages::item:selected {border-color:#08786e; background:#d7f4ef; color:#053b36;}
        QToolTip {color:white; background:#132541; padding:6px; border:none;}
    """)
