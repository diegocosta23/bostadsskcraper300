"""Application-wide dark blue visual theme."""


def dark_blue_stylesheet() -> str:
    """Return a restrained dark palette with clear focus and selection states."""
    return """
    QWidget {
        background-color: #0b1220;
        color: #d7e2f1;
        font-family: "Segoe UI";
        font-size: 10pt;
    }
    QMainWindow, QStackedWidget { background-color: #0b1220; }
    QFrame#Header, QFrame#Panel {
        background-color: #111b2e;
        border: 1px solid #1e2b42;
        border-radius: 8px;
    }
    QFrame#Sidebar {
        background-color: #0e1728;
        border-right: 1px solid #1e2b42;
    }
    QLabel#Brand { color: #f3f7fc; font-size: 17pt; font-weight: 700; }
    QLabel#Eyebrow { color: #60a5fa; font-size: 9pt; font-weight: 700; }
    QLabel#PageTitle { color: #f3f7fc; font-size: 20pt; font-weight: 650; }
    QLabel#Muted { color: #91a2ba; }
    QLabel#StatusPill {
        color: #bfdbfe;
        background-color: #142a47;
        border: 1px solid #244c78;
        border-radius: 10px;
        padding: 5px 10px;
        font-weight: 600;
    }
    QListWidget#Navigation {
        background: transparent;
        border: 0;
        outline: 0;
        padding: 8px 6px;
    }
    QListWidget#Navigation::item {
        color: #aebdd1;
        border-radius: 6px;
        padding: 10px 12px;
        margin: 2px 0;
    }
    QListWidget#Navigation::item:hover { background-color: #17243a; color: #f3f7fc; }
    QListWidget#Navigation::item:selected {
        color: #eff6ff;
        background-color: #173a64;
        border-left: 3px solid #60a5fa;
        padding-left: 9px;
    }
    QLineEdit, QSpinBox, QComboBox {
        background-color: #0c1525;
        border: 1px solid #2a3952;
        border-radius: 5px;
        padding: 7px 9px;
        min-height: 20px;
        selection-background-color: #2563eb;
    }
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: #60a5fa; }
    QComboBox QAbstractItemView {
        background-color: #111b2e;
        selection-background-color: #173a64;
        border: 1px solid #2a3952;
    }
    QPushButton {
        background-color: #1d4ed8;
        color: #ffffff;
        border: 1px solid #2563eb;
        border-radius: 5px;
        padding: 8px 16px;
        font-weight: 600;
    }
    QPushButton:hover { background-color: #2563eb; }
    QPushButton:pressed { background-color: #1e40af; }
    QPushButton#SecondaryButton {
        background-color: #162238;
        border-color: #2a3952;
        color: #d7e2f1;
    }
    QPushButton#SecondaryButton:hover { background-color: #1d2c45; }
    QCheckBox { spacing: 9px; }
    QCheckBox::indicator {
        width: 17px;
        height: 17px;
        background: #0c1525;
        border: 1px solid #40516b;
        border-radius: 3px;
    }
    QCheckBox::indicator:checked { background: #2563eb; border-color: #60a5fa; }
    QScrollArea { border: 0; background: transparent; }
    QScrollBar:vertical { width: 10px; background: #0b1220; margin: 0; }
    QScrollBar::handle:vertical { background: #33445d; min-height: 24px; border-radius: 4px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    """
