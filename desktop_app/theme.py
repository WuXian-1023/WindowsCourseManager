"""统一桌面设计令牌和 QSS。"""
LIGHT = {
    "name":"light","window":"#F3F7FA","surface":"#FFFFFF","surface_alt":"#F8FAFD",
    "text":"#172033","muted":"#64748B","line":"#D5E1EB","accent":"#15559C",
    "accent_hover":"#146DC5","accent_soft":"#EAF1FF","success":"#0F8A62",
    "danger":"#D64545","hover":"#F0F4FA","shadow":"rgba(30, 55, 90, 20)",
}
DARK = {
    "name":"dark","window":"#0F172A","surface":"#1E293B","surface_alt":"#172235",
    "text":"#E6EDF8","muted":"#A5B4CA","line":"#334155","accent":"#60A5FA",
    "accent_hover":"#93C5FD","accent_soft":"#243D5E","success":"#55D6A7",
    "danger":"#F87171","hover":"#27364B","shadow":"rgba(0, 0, 0, 42)",
}


def stylesheet(p):
    return f"""
    QWidget {{ color:{p['text']}; font-family:"Microsoft YaHei UI","Segoe UI Variable","Segoe UI","PingFang SC",sans-serif; font-size:13px; }}
    QDialog, QMainWindow, QWidget#root {{ background:{p['window']}; }}
    QFrame#sidebar {{ background:{p['surface']}; border:1px solid {p['line']}; border-radius:18px; }}
    QLabel#brand {{ font-size:17px; font-weight:700; }}
    QLabel#pageTitle {{ font-size:25px; font-weight:700; }}
    QLabel#subtitle {{ color:{p['muted']}; font-size:13px; }}
    QFrame[class="card"] {{ background:{p['surface']}; border:1px solid {p['line']}; border-radius:14px; }}
    QPushButton {{ background:{p['surface']}; border:1px solid {p['line']}; border-radius:7px; padding:8px 12px; min-height:18px; }}
    QPushButton:hover {{ background:{p['hover']}; border-color:{p['accent']}; }}
    QPushButton:pressed {{ background:{p['accent_soft']}; }}
    QPushButton#primary {{ background:{p['accent']}; border-color:{p['accent']}; color:{"#10213B" if p["name"]=="dark" else "#FFFFFF"}; font-weight:600; }}
    QPushButton#primary:hover {{ background:{p['accent_hover']}; }}
    QPushButton#quiet {{ border:0; background:transparent; }}
    QPushButton#nav {{ border:0; background:transparent; text-align:left; padding:10px 12px; border-radius:7px; min-height:22px; }}
    QPushButton#nav:hover {{ background:{p['hover']}; }}
    QPushButton#nav[active="true"] {{ background:{p['accent_soft']}; color:{p['accent']}; font-weight:700; border-left:3px solid {p['accent']}; }}
    QLineEdit,QComboBox,QDateEdit,QTimeEdit,QSpinBox,QDoubleSpinBox {{ background:{p['surface_alt']}; border:1px solid {p['line']}; border-radius:8px; padding:8px 10px; selection-background-color:{p['accent']}; }}
    QLineEdit:focus,QComboBox:focus,QDateEdit:focus,QTimeEdit:focus {{ border:1.5px solid {p['accent']}; }}
    QTableView {{ background:{p['surface']}; border:1px solid {p['line']}; border-radius:12px; gridline-color:transparent; selection-background-color:{p['accent_soft']}; selection-color:{p['text']}; alternate-background-color:{p['surface_alt']}; outline:0; }}
    QHeaderView::section {{ background:{p['surface_alt']}; color:{p['muted']}; padding:10px 8px; border:0; border-bottom:1px solid {p['line']}; font-weight:600; }}
    QTableView::item {{ padding:7px; border:0; }}
    QScrollBar:vertical {{ width:8px; background:transparent; margin:3px; }}
    QScrollBar::handle:vertical {{ background:{p['line']}; border-radius:4px; min-height:28px; }}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{ height:0; }}
    QProgressBar {{ background:{p["line"]};border:0;border-radius:4px; }}
    QProgressBar::chunk {{ background:{p["accent"]};border-radius:4px; }}
    QComboBox QAbstractItemView {{ background:{p["surface"]};selection-background-color:{p["accent_soft"]}; }}
    QTableView::item:hover {{ background:{p["hover"]}; }}
    QLabel#measure, QTableView, QDateTimeEdit, QAbstractSpinBox, QProgressBar, QLabel#subtitle {{
        font-family:"Cascadia Mono","JetBrains Mono","Consolas","DejaVu Sans Mono","Microsoft YaHei UI";
    }}
    QLabel#measure {{ font-size:18px; font-weight:700; color:{p['accent']}; }}
    QTableView::item:selected, QTableView::item:selected:hover {{ background:#145EA7; color:white; }}
    QPushButton:checked {{ color:{p['accent']}; border-color:{p['accent']}; background:{p['accent_soft']}; }}
    QPushButton#danger {{ color:{p['danger']}; border:1px solid {p['danger']}; background:{p['surface']}; }}
    QPushButton#danger:hover {{ color:white; background:#C33843; }}
    QPushButton#danger:pressed {{ background:#982132; color:white; }}
    QPushButton#primary:pressed {{ background:#103B70; color:white; border-color:#0C325C; }}
    QPushButton#nav:pressed, QPushButton#quiet:pressed, QToolButton:pressed {{ background:{p['accent_soft']}; }}
    QPushButton#quiet:hover, QToolButton:hover {{ background:{p['hover']}; }}
    QPushButton:disabled, QPushButton#danger:disabled, QPushButton#primary:disabled, QToolButton:disabled {{
        background:{p['surface_alt']}; color:{p['muted']}; border:1px solid {p['line']};
    }}
    QMenu {{ background:{p['surface']}; border:1px solid {p['line']}; border-radius:7px; padding:5px; }}
    QMenu::item {{ padding:7px 26px; border-radius:5px; }}
    QMenu::item:selected {{ background:{p['accent_soft']}; color:{p['accent']}; }}
    QToolTip {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['line']}; padding:6px; }}
    """


def card_shadow(frame):
    from PySide6.QtWidgets import QGraphicsDropShadowEffect
    from PySide6.QtGui import QColor
    shadow = QGraphicsDropShadowEffect(frame)
    shadow.setBlurRadius(22)
    shadow.setOffset(0, 5)
    shadow.setColor(QColor(30, 55, 90, 18))
    frame.setGraphicsEffect(shadow)
