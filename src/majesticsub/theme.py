"""Dark desktop styling shared by the workspaces and dialogs."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    role_colors = {
        QPalette.ColorRole.Window: "#171c26",
        QPalette.ColorRole.WindowText: "#e9eef7",
        QPalette.ColorRole.Base: "#10151e",
        QPalette.ColorRole.AlternateBase: "#1e2532",
        QPalette.ColorRole.Text: "#e9eef7",
        QPalette.ColorRole.Button: "#222b3a",
        QPalette.ColorRole.ButtonText: "#e9eef7",
        QPalette.ColorRole.Highlight: "#89befb",
        QPalette.ColorRole.HighlightedText: "#10151e",
        QPalette.ColorRole.PlaceholderText: "#9caabe",
        QPalette.ColorRole.ToolTipBase: "#293446",
        QPalette.ColorRole.ToolTipText: "#e9eef7",
        QPalette.ColorRole.Link: "#89befb",
    }
    for role, color in role_colors.items():
        palette.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#8b98ae"))
    app.setPalette(palette)
    app.setStyleSheet("""
        QMainWindow, QDialog { background: #171c26; }
        QMenuBar, QStatusBar { background: #141924; }
        QMenuBar { padding: 5px; }
        QMenuBar::item { padding: 4px 9px; }
        QMenu { background: #222b3a; border: 1px solid #3a465b; }
        QMenu::item { padding: 5px 24px 5px 14px; }
        QMenu::item:selected, QMenuBar::item:selected { background: #34465e; color: #fff; }
        QMenu::item:disabled { color: #8b98ae; }
        QStatusBar { color: #b0bed1; border-top: 1px solid #293346; }
        QTabWidget::pane { border: 0; border-top: 1px solid #303b4f; }
        QTabWidget::tab-bar { left: 14px; }
        QTabBar::tab {
            color: #aebbd0; background: #171c26; padding: 11px 17px;
            border-bottom: 2px solid transparent;
        }
        QTabBar::tab:selected { background: #222c3c; color: #f4f7fb; border-color: #89befb; }
        QTabBar::tab:hover:!selected { background: #202837; }
        QGroupBox {
            font-weight: bold; border: 1px solid #303b4f; border-radius: 6px;
            margin-top: 10px; padding-top: 7px; background: #1b2230;
        }
        QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
        QLabel[muted="true"] { color: #aebbd0; font-weight: normal; }
        QLabel#screenshotPreview {
            background: #10151e; color: #bccbdf; border: 1px dashed #526481;
            border-radius: 6px; padding: 12px;
        }
        QLabel#screenshotPreview:focus { border-color: #89befb; }
        QGraphicsView, QPlainTextEdit {
            background: #10151e; border: 1px solid #303b4f; border-radius: 5px;
        }
        QPlainTextEdit { padding: 5px; font-weight: normal; }
        QPlainTextEdit:focus { border-color: #89befb; }
        QPushButton {
            background: #263246; color: #e9eef7; border: 1px solid #40516b;
            border-radius: 5px; padding: 5px 10px;
        }
        QPushButton:hover, QPushButton:focus { background: #34465e; border-color: #89befb; }
        QPushButton:pressed { background: #202c3e; }
        QPushButton:disabled { background: #1e2735; color: #8b98ae; border-color: #303b4f; }
        QPushButton#primaryAction { background: #89befb; color: #10151e; font-weight: bold; }
        QPushButton#primaryAction:hover, QPushButton#primaryAction:focus {
            background: #aed2ff; border-color: #e9eef7;
        }
        QSplitter::handle { background: #171c26; }
        QSplitter::handle:hover { background: #40516b; }
    """)
