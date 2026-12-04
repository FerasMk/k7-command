"""K7 COMMAND desktop interface (PySide6, Arabic, right-to-left)."""
import os
import sys
import threading
import time
import webbrowser

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSpinBox, QSystemTrayIcon, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import system as k7system
from .config import APP_NAME, APP_VERSION, COMMAND_GROUPS, overlays_dir, set_start_with_windows
from .core import Core
from .listener import list_microphones
from .parser import ACTION_SPECS

ACCENT = "#9147ff"
SUPPORT_DISCORD = "vr4s"  # حساب صاحب البرنامج للدعم

STYLE = f"""
* {{ font-family: 'Segoe UI', 'Tahoma', 'Arial'; font-size: 10.5pt; }}
QMainWindow, QWidget {{ background: #0f0f14; color: #e8e8ee; }}
QToolTip {{ background: #1d1d27; color: #f2f2f7; border: 1px solid #3a3a48; border-radius: 6px; padding: 6px 9px; }}

/* ---------- التبويبات ---------- */
QTabWidget::pane {{ border: 1px solid #23232c; border-radius: 12px; top: -1px; background: #111118; }}
QTabBar::tab {{ background: transparent; color: #a3a3b4; padding: 9px 15px; margin: 3px 2px;
               border-radius: 9px; border: 1px solid transparent; }}
QTabBar::tab:hover {{ background: #1b1b25; color: #e8e8ee; border-color: #2a2a36; }}
QTabBar::tab:selected {{ background: {ACCENT}; color: white; font-weight: 600; }}

/* ---------- القوائم المنسدلة والقوائم ---------- */
QMenu {{ background: #16161e; border: 1px solid #2e2e3a; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 8px 26px 8px 18px; border-radius: 7px; margin: 1px 2px; color: #e8e8ee; }}
QMenu::item:selected {{ background: {ACCENT}; color: white; }}
QMenu::item:disabled {{ color: #6b6b7b; }}
QMenu::separator {{ height: 1px; background: #2a2a36; margin: 6px 10px; }}
QMenu::icon {{ padding-right: 8px; }}

QComboBox {{ background: #17171f; border: 1px solid #2c2c38; border-radius: 8px; padding: 6px 10px;
            color: #f2f2f7; min-height: 20px; }}
QComboBox:hover {{ border-color: #3d3d4c; }}
QComboBox:focus, QComboBox:on {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center left; width: 26px; border: none; }}
QComboBox::down-arrow {{ width: 11px; height: 11px; margin-left: 8px; }}
QComboBox QAbstractItemView {{ background: #16161e; border: 1px solid #2e2e3a; border-radius: 8px; padding: 4px;
                              outline: 0; selection-background-color: {ACCENT}; selection-color: white; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 4px 10px; border-radius: 6px; }}
QComboBox QAbstractItemView::item:hover {{ background: #24242f; }}

/* ---------- الحقول ---------- */
QLineEdit, QSpinBox, QTextBrowser, QPlainTextEdit {{ background: #17171f; border: 1px solid #2c2c38;
           border-radius: 8px; padding: 6px 9px; color: #f2f2f7; selection-background-color: {ACCENT}; }}
QLineEdit:hover, QSpinBox:hover {{ border-color: #3d3d4c; }}
QLineEdit:focus, QSpinBox:focus {{ border-color: {ACCENT}; background: #191922; }}
QSpinBox::up-button, QSpinBox::down-button {{ background: #22222c; border: none; width: 18px; border-radius: 4px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: #2e2e3a; }}

/* ---------- الأزرار ---------- */
QPushButton {{ background: #1e1e27; border: 1px solid #30303c; border-radius: 9px; padding: 7px 15px; color: #ececf2; }}
QPushButton:hover {{ background: #272732; border-color: #43435a; }}
QPushButton:pressed {{ background: #1a1a22; }}
QPushButton:disabled {{ color: #6b6b7b; background: #17171d; border-color: #24242c; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: #a26bff; }}
QPushButton#primary:pressed {{ background: #7d3ae6; }}
QPushButton#danger {{ background: #2a1419; border-color: #5a2030; color: #ffb3c0; }}
QPushButton#danger:hover {{ background: #3a1820; border-color: #7a2a3e; }}

/* ---------- المجموعات ---------- */
QGroupBox {{ border: 1px solid #24242e; border-radius: 12px; margin-top: 16px; padding: 14px 12px 12px 12px;
            background: #13131a; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top right; padding: 2px 10px;
                   color: #c9b3ff; font-weight: bold; background: #0f0f14; border-radius: 6px; }}

/* ---------- السجل والجداول ---------- */
QListWidget {{ background: #111117; border: 1px solid #23232c; border-radius: 10px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 5px 8px; border-radius: 6px; margin: 1px 0; }}
QListWidget::item:hover {{ background: #191921; }}
QListWidget::item:selected {{ background: #241d38; color: white; }}
QTableWidget {{ background: #111117; border: 1px solid #23232c; border-radius: 10px; gridline-color: #1f1f28;
               outline: 0; alternate-background-color: #14141b; selection-background-color: #2a2140; }}
QTableWidget::item {{ padding: 6px; }}
QTableWidget::item:selected {{ background: #2a2140; color: white; }}
QHeaderView::section {{ background: #17171f; color: #c9b3ff; padding: 8px 6px; border: none;
                       border-bottom: 1px solid #2a2a36; font-weight: 600; }}
QTableCornerButton::section {{ background: #17171f; border: none; }}

/* ---------- السكرول ---------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #2e2e3a; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #4a4a5c; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #2e2e3a; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- خيارات ---------- */
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid #44445a; background: #17171f; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QProgressBar {{ background: #22222c; border: none; border-radius: 4px; height: 8px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QMessageBox, QDialog {{ background: #121219; }}

QLabel#chip {{ background: #16161e; border: 1px solid #2c2c38; border-radius: 13px; padding: 5px 13px; }}
QLabel#title {{ font-size: 20pt; font-weight: 800; color: white; }}
QLabel#timer {{ font-size: 18pt; font-weight: bold; color: #c9b3ff; }}
QLabel#hint {{ color: #8c8c9c; }}
"""

def _check_mark_qss():
    """علامة ✓ بيضاء داخل مربعات الاختيار (QSS ما يرسمها لحاله)."""
    try:
        from .config import data_dir
        path = os.path.join(data_dir(), "check.png")
        if not os.path.exists(path):
            pm = QPixmap(36, 36)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            pen = QPen(QColor("white"))
            pen.setWidth(5)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPolyline([QPointF(8, 19), QPointF(15, 26), QPointF(28, 11)])
            p.end()
            pm.save(path, "PNG")
        arrow = os.path.join(data_dir(), "arrow.png")
        if not os.path.exists(arrow):
            pm = QPixmap(22, 22)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            pen = QPen(QColor("#b9a3ff"))
            pen.setWidth(3)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPolyline([QPointF(5, 8), QPointF(11, 14), QPointF(17, 8)])
            p.end()
            pm.save(arrow, "PNG")
        return ("QCheckBox::indicator:checked { image: url(%s); } QComboBox::down-arrow { image: url(%s); }"
                % (path.replace("\\", "/"), arrow.replace("\\", "/")))
    except Exception:
        return ""


LEVEL_COLORS = {"ok": "#7ee2a8", "error": "#ff8a9a", "warn": "#ffd27a", "info": "#a9c7ff",
                "heard": "#9a9aac"}


def make_icon(size=64):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(ACCENT))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0, 0, size, size, size * 0.22, size * 0.22)
    p.setPen(QColor("white"))
    f = QFont("Segoe UI", int(size * 0.36))
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "K7")
    p.end()
    return QIcon(pm)


# ====================================================================== bridge
class Bridge(QObject):
    """Thread-safe link between Core (background threads) and the UI."""
    log_sig = Signal(str, str)
    status_sig = Signal()
    pending_sig = Signal(object)
    hide_sig = Signal()
    timer_sig = Signal(str)
    counters_sig = Signal()
    call_sig = Signal(object)
    overlay_sig = Signal(str, str)
    teach_sig = Signal(str)
    marks_num_sig = Signal(list)
    marks_grid_sig = Signal(tuple)
    marks_hide_sig = Signal()

    def __init__(self):
        super().__init__()
        # bound method (not a lambda) so Qt runs it on the UI thread
        self.call_sig.connect(self._run_on_ui)

    @Slot(object)
    def _run_on_ui(self, fn):
        try:
            fn()
        except Exception as e:  # pragma: no cover
            self.log_sig.emit(f"خطأ في الواجهة: {e}", "error")

    # واجهة Core
    def log(self, text, level="info"):
        self.log_sig.emit(text, level)

    def status(self):
        self.status_sig.emit()

    def show_pending(self, p):
        self.pending_sig.emit(p)

    def hide_pending(self):
        self.hide_sig.emit()

    def timer_text(self, t):
        self.timer_sig.emit(t)

    def counters_changed(self):
        self.counters_sig.emit()

    def later(self, fn):
        self.call_sig.emit(fn)

    def overlay(self, state, text=""):
        self.overlay_sig.emit(state, text)

    def offer_teach(self, phrase):
        self.teach_sig.emit(phrase)

    def marks_numbers(self, items):
        self.marks_num_sig.emit(list(items))

    def marks_grid(self, region):
        self.marks_grid_sig.emit(tuple(region))

    def marks_hide(self):
        self.marks_hide_sig.emit()


def run_bg(bridge, fn, ok=None, err=None):
    def work():
        try:
            res = fn()
            if ok:
                bridge.later(lambda: ok(res))
        except Exception as e:
            msg = str(e)
            if err:
                bridge.later(lambda: err(msg))
    threading.Thread(target=work, daemon=True).start()


# ====================================================================== widgets
class Toast(QWidget):
    def __init__(self, core):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.core = core
        self.p = None
        self.setLayoutDirection(Qt.RightToLeft)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedWidth(380)
        self.setStyleSheet(f"QWidget {{ background: #17171f; color: white; }} "
                           f"QFrame#box {{ border: 2px solid {ACCENT}; border-radius: 12px; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("box")
        outer.addWidget(box)
        lay = QVBoxLayout(box)
        self.head = QLabel()
        self.head.setStyleSheet("font-weight: bold; font-size: 12pt; color: #c9b3ff;")
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setStyleSheet("font-size: 11.5pt;")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        row = QHBoxLayout()
        self.go = QPushButton()
        self.go.setObjectName("primary")
        self.go.setStyleSheet(f"background: {ACCENT}; color: white; border-radius: 7px; padding: 6px;")
        self.no = QPushButton("إلغاء ✋")
        self.no.setStyleSheet("background: #3a1820; color: #ffb3c0; border-radius: 7px; padding: 6px;")
        row.addWidget(self.go)
        row.addWidget(self.no)
        lay.addWidget(self.head)
        lay.addWidget(self.text)
        lay.addWidget(self.bar)
        lay.addLayout(row)
        self.go.clicked.connect(lambda: self.core.resolve_pending(True))
        self.no.clicked.connect(lambda: self.core.resolve_pending(False, "من الزر"))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def show_pending(self, p):
        self.p = p
        if p.mode == "confirm":
            self.head.setText("⚠️ متأكد؟  قل «أكيد» أو «إلغاء»")
            self.go.setText("أكيد ✔")
        else:
            self.head.setText("⏳ بنفّذ…  قل «إلغاء» لو ما تبيه")
            self.go.setText("نفّذ الآن ⚡")
        self.text.setText(p.action.label)
        self.bar.setMaximum(int(p.seconds * 1000))
        self._tick()
        self.adjustSize()
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 24, geo.top() + 24)
        self.show()
        self.timer.start(40)

    def _tick(self):
        if not self.p:
            return
        self.bar.setValue(max(0, int((self.p.deadline - time.time()) * 1000)))

    def hide_pending(self):
        self.timer.stop()
        self.p = None
        self.hide()


class AliasTable(QTableWidget):
    """Two+ column editable table: rows of strings."""

    def __init__(self, headers, readonly_first=False):
        super().__init__(0, len(headers))
        self.readonly_first = readonly_first
        self.setHorizontalHeaderLabels(headers)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)

    def set_rows(self, rows):
        self.setRowCount(0)
        for r in rows:
            self.add_row(r)

    def add_row(self, values=None):
        values = list(values or [""] * self.columnCount())
        i = self.rowCount()
        self.insertRow(i)
        for c in range(self.columnCount()):
            item = QTableWidgetItem(str(values[c]) if c < len(values) else "")
            if c == 0 and self.readonly_first:
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.setItem(i, c, item)

    def remove_selected(self):
        for r in sorted({i.row() for i in self.selectedIndexes()}, reverse=True):
            self.removeRow(r)

    def rows(self):
        out = []
        for r in range(self.rowCount()):
            out.append([(self.item(r, c).text().strip() if self.item(r, c) else "")
                        for c in range(self.columnCount())])
        return out


def split_list(s):
    return [x.strip() for x in s.replace("،", ",").split(",") if x.strip()]


def hint(text):
    lb = QLabel(text)
    lb.setObjectName("hint")
    lb.setWordWrap(True)
    return lb


class StepDialog(QDialog):
    def __init__(self, parent, step=None):
        super().__init__(parent)
        self.setWindowTitle("خطوة في الماكرو")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        self.kind = QComboBox()
        for kind, (label, _) in ACTION_SPECS.items():
            self.kind.addItem(label, kind)
        lay.addWidget(QLabel("نوع الخطوة:"))
        lay.addWidget(self.kind)
        self.form_host = QWidget()
        self.form = QFormLayout(self.form_host)
        lay.addWidget(self.form_host)
        self.fields = {}
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("حفظ")
        btns.button(QDialogButtonBox.Cancel).setText("إلغاء")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        self.kind.currentIndexChanged.connect(self._build)
        step = step or {"kind": "chat", "params": {}}
        i = self.kind.findData(step.get("kind"))
        self.kind.setCurrentIndex(max(0, i))
        self._build(values=step.get("params") or {})

    def _build(self, *_, values=None):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.fields = {}
        kind = self.kind.currentData()
        for key, label in ACTION_SPECS[kind][1]:
            ed = QLineEdit(str((values or {}).get(key, "")))
            self.form.addRow(label + ":", ed)
            self.fields[key] = ed

    def step(self):
        return {"kind": self.kind.currentData(),
                "params": {k: e.text().strip() for k, e in self.fields.items()}}


# ====================================================================== main window
class WheelGuard(QObject):
    """Mouse wheel over a closed dropdown / number box scrolls the page instead of changing the value."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel:
            from PySide6.QtWidgets import QAbstractScrollArea, QAbstractSpinBox, QSlider
            if isinstance(obj, (QComboBox, QAbstractSpinBox, QSlider)):
                w = obj.parent()
                while w is not None and not isinstance(w, QAbstractScrollArea):
                    w = w.parent()
                if w is not None:
                    QApplication.sendEvent(w.viewport(), event)
                return True
        return False


class MainWindow(QMainWindow):
    def __init__(self, cfg, start_hidden=False):
        super().__init__()
        self._wheel_guard = WheelGuard(self)
        QApplication.instance().installEventFilter(self._wheel_guard)
        self.cfg = cfg
        self.bridge = Bridge()
        self.core = Core(cfg, self.bridge)
        self.toast = Toast(self.core)
        from .overlay import StatusOverlay
        self.status_overlay = StatusOverlay(cfg)
        self.setWindowTitle(f"{APP_NAME}  v{APP_VERSION}")
        self.setWindowIcon(make_icon())
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1240, 760)
        self.quitting = False
        self._login_stop = None

        tabs = self.tabs = QTabWidget()
        self.setCentralWidget(tabs)
        tabs.addTab(self._tab_home(), "🏠 الرئيسية")
        tabs.addTab(self._tab_accounts(), "🔗 الحسابات")
        tabs.addTab(self._tab_obs(), "🎬 OBS")
        tabs.addTab(self._tab_commands(), "🧩 الأوامر")
        tabs.addTab(self._tab_macros(), "⚡ الماكرو")
        tabs.addTab(self._tab_shortcuts(), "🔤 الاختصارات")
        tabs.addTab(self._tab_counters(), "🔢 العدادات")
        tabs.addTab(self._tab_names(), "📇 الأسماء")
        tabs.addTab(self._tab_settings(), "⚙️ الإعدادات")
        self.upd_btn = QPushButton("🔄 التحديثات")
        self.upd_btn.setObjectName("primary")
        self.upd_btn.setToolTip(f"نسختك الحالية: {APP_VERSION}")
        self.upd_btn.clicked.connect(lambda: self.check_updates(silent=False))
        tabs.setCornerWidget(self.upd_btn, Qt.TopRightCorner)

        b = self.bridge
        b.log_sig.connect(self.add_log)
        b.teach_sig.connect(self.add_teach_item)
        b.marks_num_sig.connect(self._marks_numbers)
        b.marks_grid_sig.connect(self._marks_grid)
        b.marks_hide_sig.connect(self._marks_hide)
        b.status_sig.connect(self.refresh_status)
        b.pending_sig.connect(self.toast.show_pending)
        b.hide_sig.connect(self.toast.hide_pending)
        b.timer_sig.connect(self.set_timer_label)
        b.counters_sig.connect(self.load_counters)
        b.overlay_sig.connect(self.status_overlay.show_state)

        self._make_tray()
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.refresh_status)
        self.status_timer.start(2000)

        self.core.start()
        for name in (cfg.get("counters") or {}):
            try:
                self.core.render_counter(name)
            except Exception:
                pass
        self.add_log(f"أهلاً! نادِ «{self.core.assistant_name}» وبعدها قل الأمر، "
                     f"أو اضغط زر {cfg.get('ptt_key', 'F8').upper()} وتكلم.", "info")
        if not start_hidden:
            self.show()
        self._log_to_file(f"===== K7 COMMAND {APP_VERSION} started =====")
        if not cfg.get("name_set"):
            QTimer.singleShot(600, self.run_wizard)
            cfg.set("last_seen_version", APP_VERSION)
        elif cfg.get("last_seen_version") != APP_VERSION:
            QTimer.singleShot(1500, self.show_whats_new)
        if cfg.get("check_updates", True):
            QTimer.singleShot(15000, lambda: self.check_updates(silent=True))

    # ------------------------------------------------------------ setup wizard & updates
    def run_wizard(self):
        from .wizard import SetupWizard
        self.show_normal()
        SetupWizard(self).exec()
        self.cfg.set("name_set", True)

    def show_whats_new(self):
        from .changelog import changes_since
        old = self.cfg.get("last_seen_version") or "1.2.0"
        self.cfg.set("last_seen_version", APP_VERSION)
        items = changes_since(old, APP_VERSION)
        if not items:
            return
        html = "".join(f"<h3>نسخة {v}</h3><ul>" + "".join(f"<li style='margin-bottom:6px'>{x}</li>" for x in lines)
                       + "</ul>" for v, lines in items)
        dlg = QDialog(self)
        dlg.setWindowTitle("🎉 وش الجديد")
        dlg.setLayoutDirection(Qt.RightToLeft)
        dlg.resize(620, 480)
        v = QVBoxLayout(dlg)
        title = QLabel(f"<h2>تحدّث البرنامج للنسخة {APP_VERSION} 🎉</h2>")
        v.addWidget(title)
        from PySide6.QtWidgets import QTextBrowser
        tb = QTextBrowser()
        tb.setHtml(html)
        v.addWidget(tb, 1)
        ok = QPushButton("تمام")
        ok.setObjectName("primary")
        ok.clicked.connect(dlg.accept)
        v.addWidget(ok)
        self.show_normal()
        dlg.exec()

    def _problem_report(self, desc):
        """نص التقرير: وصف المستخدم + معلومات الجهاز + آخر سطور السجل (بدون كلمات سر)."""
        import platform
        from .config import data_dir
        info = [f"K7 COMMAND {APP_VERSION}", f"Windows: {platform.platform()}",
                f"Listen: {self.core.listen_state} / mode: {self.cfg.get('listen_mode')}",
                f"Twitch: {'yes' if self.core.twitch.logged_in else 'no'} / OBS: {'yes' if self.core.obs.connected else 'no'}"]
        try:
            info.append(f"Monitors: {len(k7system.list_monitors())}")
        except Exception:
            pass
        tail = []
        try:
            with open(os.path.join(data_dir(), "k7.log"), encoding="utf-8", errors="replace") as f:
                tail = f.read().splitlines()[-40:]
        except OSError:
            pass
        return ("## وش صار\n" + (desc.strip() or "(ما كتب وصف)") + "\n\n## الجهاز\n" + "\n".join(info) +
                "\n\n## آخر السجل\n```\n" + "\n".join(tail) + "\n```\n"), info

    def report_problem(self):
        from PySide6.QtWidgets import QPlainTextEdit
        dlg = QDialog(self)
        dlg.setWindowTitle("🐞 بلّغ عن مشكلة")
        dlg.setLayoutDirection(Qt.RightToLeft)
        dlg.resize(560, 420)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel("<h3>وش المشكلة اللي صارت معك؟</h3>"))
        desc = QPlainTextEdit()
        desc.setPlaceholderText("مثال: قلت «شهاب افتح ستيم» وفتح لي يوتيوب بداله…\n"
                                "اكتب وش قلت، ووش كنت تتوقع يصير، ووش صار فعلاً.")
        v.addWidget(desc, 1)
        v.addWidget(hint("مع وصفك يرفق البرنامج لحاله: آخر الأوامر اللي سمعها ونفّذها والأخطاء اللي صارت، "
                         "ونسخة ويندوز. عشان صاحب البرنامج يعرف السبب بالضبط. ما فيه أي كلمات سر."))
        row = QHBoxLayout()
        gh = QPushButton("📨 أرسلها في GitHub")
        gh.setObjectName("primary")
        cp = QPushButton(f"💬 أرسلها في ديسكورد ({SUPPORT_DISCORD})")
        sv = QPushButton("💾 احفظ ملف")
        cancel = QPushButton("إلغاء")
        for b in (gh, cp, sv):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(cancel)
        v.addLayout(row)
        v.addWidget(hint(f"💬 أسرع طريقة: ديسكورد — ينسخ البلاغ، وأنت ترسله لحساب «{SUPPORT_DISCORD}». "
                         "«أرسلها في GitHub» يفتح صفحة البلاغ جاهزة (تحتاج حساب GitHub وتضغط «Create»)."))
        cancel.clicked.connect(dlg.reject)

        def need_desc():
            if desc.toPlainText().strip():
                return True
            QMessageBox.information(dlg, "بلّغ عن مشكلة", "اكتب وش صار معك أول 🙏")
            return False

        def send_github():
            if not need_desc():
                return
            import urllib.parse
            from .config import UPDATE_REPO
            body, _ = self._problem_report(desc.toPlainText())
            title = desc.toPlainText().strip().splitlines()[0][:70]
            url = (f"https://github.com/{UPDATE_REPO}/issues/new?title=" + urllib.parse.quote(f"[{APP_VERSION}] {title}")
                   + "&body=" + urllib.parse.quote(body[:6000]))
            k7system.open_url(url)
            self.add_log("🐞 فتحت صفحة البلاغ في GitHub — اضغط «Create» هناك", "ok")
            dlg.accept()

        def copy_text():
            if not need_desc():
                return
            body, _ = self._problem_report(desc.toPlainText())
            QApplication.clipboard().setText("🐞 مشكلة في K7 COMMAND\n\n" + body)
            box = QMessageBox(dlg)
            box.setLayoutDirection(Qt.RightToLeft)
            box.setWindowTitle("💬 أرسلها في ديسكورد")
            box.setText(f"نسخت البلاغ ✅\n\n1. افتح ديسكورد\n2. أضف «{SUPPORT_DISCORD}» أو افتح رسائله\n"
                        "3. الصق البلاغ (Ctrl+V) وأرسله\n\nبيرد عليك بأسرع وقت 🙏")
            open_btn = box.addButton("افتح ديسكورد", QMessageBox.AcceptRole)
            box.addButton("تمام", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is open_btn:
                try:
                    os.startfile("discord://-/channels/@me")
                except Exception:
                    k7system.open_url("https://discord.com/channels/@me")
            dlg.accept()

        def save_zip():
            if not need_desc():
                return
            import json
            import zipfile
            from .config import data_dir
            body, info = self._problem_report(desc.toPlainText())
            name = time.strftime("K7-COMMAND-مشكلة-%Y-%m-%d-%H%M.zip")
            path = os.path.join(k7system.known_folder("Desktop"), name)
            try:
                cfg = json.loads(json.dumps(self.cfg.data, ensure_ascii=False))
                for k in ("obs_password", "ai_api_key"):
                    if cfg.get(k):
                        cfg[k] = "***"
                with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr("المشكلة.txt", body)
                    z.writestr("config.json", json.dumps(cfg, ensure_ascii=False, indent=2))
                    for f in ("k7.log", "k7.old.log", "crash.log"):
                        fp = os.path.join(data_dir(), f)
                        if os.path.exists(fp):
                            z.write(fp, f)
            except Exception as e:
                QMessageBox.warning(dlg, "بلّغ عن مشكلة", f"ما قدرت أحفظ الملف: {e}")
                return
            self.add_log(f"🐞 حفظت ملف المشكلة على سطح المكتب: {name}", "ok")
            try:
                import subprocess
                subprocess.Popen(["explorer", "/select,", path])
            except Exception:
                pass
            dlg.accept()

        gh.clicked.connect(send_github)
        cp.clicked.connect(copy_text)
        sv.clicked.connect(save_zip)
        dlg.exec()

    def show_guide(self, start="obs"):
        from .guide import GuideDialog
        GuideDialog(self, start).exec()

    def _upd_btn(self, busy):
        if hasattr(self, "upd_btn"):
            self.upd_btn.setEnabled(not busy)
            self.upd_btn.setText("⏳ أفحص…" if busy else "🔄 التحديثات")

    def check_updates(self, silent=False):
        """Same flow as K7 NOTIFIER: check GitHub → show what's new → download with progress → install."""
        from PySide6.QtWidgets import QProgressDialog
        from . import updater
        if not silent:
            self._upd_btn(True)

        def found(info):
            self._upd_btn(False)
            if not info:
                if not silent:
                    QMessageBox.information(self, "التحديثات", f"عندك آخر نسخة ✅\nنسختك: {APP_VERSION}")
                return
            dlg = QDialog(self)
            dlg.setLayoutDirection(Qt.RightToLeft)
            dlg.setWindowTitle("🎉 تحديث جديد")
            dlg.resize(480, 380)
            v = QVBoxLayout(dlg)
            head = QLabel(f"<b style='font-size:15pt;color:#c9b3ff'>K7 COMMAND {info['version']}</b>"
                          f"<br><span style='color:#9a9aac'>نسختك الحالية: {APP_VERSION}</span>")
            v.addWidget(head)
            notes = QTextBrowser()
            notes.setPlainText(info.get("notes") or "تحسينات وإصلاحات.")
            v.addWidget(notes, 1)
            row = QHBoxLayout()
            yes = QPushButton("⬇️ حدّث الحين")
            yes.setObjectName("primary")
            later = QPushButton("بعدين")
            row.addWidget(yes)
            row.addStretch()
            row.addWidget(later)
            v.addLayout(row)
            yes.clicked.connect(dlg.accept)
            later.clicked.connect(dlg.reject)
            if not dlg.exec():
                return
            if not (updater.is_installed_build() and info.get("url")):
                webbrowser.open(info.get("page") or "")
                return
            prog = QProgressDialog("⬇️ أنزّل التحديث…", "إلغاء", 0, 100, self)
            prog.setLayoutDirection(Qt.RightToLeft)
            prog.setWindowTitle("التحديث")
            prog.setMinimumDuration(0)
            prog.setAutoClose(False)
            prog.setValue(0)
            state = {"cancel": False}
            prog.canceled.connect(lambda: state.update(cancel=True))

            def on_progress(pct):
                self.bridge.later(lambda: prog.setValue(pct))

            def downloaded(path):
                prog.setValue(100)
                prog.close()
                QMessageBox.information(self, "التحديث",
                                        "نزل التحديث ✅\nبيتثبت الحين، والبرنامج بيقفل ويرجع يفتح لحاله.")
                os.startfile(path)
                QTimer.singleShot(500, self.quit_app)

            def dl_failed(msg):
                prog.close()
                if not state["cancel"]:
                    QMessageBox.warning(self, "التحديث", f"ما قدرت أنزّل التحديث:\n{msg}")

            run_bg(self.bridge, lambda: updater.download(info["url"], on_progress, lambda: state["cancel"]),
                   downloaded, dl_failed)

        def failed(msg):
            self._upd_btn(False)
            if not silent:
                if "404" in msg:
                    msg = "ما فيه إصدارات منشورة على GitHub بعد"
                QMessageBox.warning(self, "التحديثات", f"ما قدرت أتحقق من التحديثات:\n{msg}")
            elif "404" not in msg:  # المستودع ما فيه إصدارات بعد — نسكت
                self.add_log(f"التحديثات: {msg}", "warn")

        run_bg(self.bridge, updater.check_latest, found, failed)

    # ------------------------------------------------------------ assistant name
    def ask_name(self):
        self.show_normal()
        dlg = QInputDialog(self)
        dlg.setLayoutDirection(Qt.RightToLeft)
        dlg.setWindowTitle("اسم المساعد")
        dlg.setLabelText("وش تبي تسمّي المساعد؟\nهذا الاسم اللي بتناديه فيه قبل أي أمر (مثال: كي سفن، عزيز، شهاب)")
        dlg.setTextValue(self.core.assistant_name)
        dlg.setOkButtonText("حفظ")
        dlg.setCancelButtonText("بعدين")
        if dlg.exec():
            self.set_assistant_name(dlg.textValue())
        self.cfg.set("name_set", True)

    def set_assistant_name(self, name):
        name = (name or "").strip()
        if not name:
            return
        old = self.core.assistant_name
        self.cfg.data["assistant_name"] = name
        if name != old and not self.core._is_k7_name():
            self.cfg.data["wake_words"] = []  # أسماء K7 القديمة ما تشتغل مع الاسم الجديد
        self.cfg.save()
        if hasattr(self, "s_name"):
            self.s_name.setText(name)
            self.s_wake.setText(", ".join(self.cfg.get("wake_words") or []))
        self.update_name_texts()
        self.add_log(f"✅ صار اسم المساعد «{name}» — نادِه فيه قبل الأمر", "ok")

    def update_name_texts(self):
        n = self.core.assistant_name
        if hasattr(self, "examples_label"):
            self.examples_label.setText(
                f"أمثلة: «{n} افتح ديسكورد» • «{n} شغّل بندريتا سوبر ماريو» • «{n} افتح التنزيلات» • «{n} قفله» • "
                f"«{n} صلّح آخر أمر» • «{n} اكتب في الشات حياكم» • «{n} حوّل على البرب» • «{n} زد الموتات» • «{n} إلغاء»")

    # ------------------------------------------------------------ tray
    def _make_tray(self):
        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.setLayoutDirection(Qt.RightToLeft)
        menu.setStyleSheet(STYLE)
        head = QAction(f"K7 COMMAND  ·  {APP_VERSION}", self)
        head.setEnabled(False)
        menu.addAction(head)
        menu.addSeparator()
        a_show = QAction("🏠  فتح K7 COMMAND", self)
        a_show.triggered.connect(self.show_normal)
        self.a_listen = QAction("⏸️  إيقاف الاستماع", self)
        self.a_listen.triggered.connect(self.toggle_listen)
        a_upd = QAction("🔄  تحقق من التحديثات", self)
        a_upd.triggered.connect(lambda: self.check_updates(silent=False))
        a_restart = QAction("♻️  إعادة تشغيل البرنامج", self)
        a_restart.triggered.connect(self.core.restart_self)
        a_rep = QAction("🐞  بلّغ عن مشكلة", self)
        a_rep.triggered.connect(self.report_problem)
        a_quit = QAction("🚪  خروج", self)
        a_quit.triggered.connect(self.quit_app)
        menu.addAction(a_show)
        menu.addAction(self.a_listen)
        menu.addAction(a_restart)
        menu.addAction(a_upd)
        menu.addAction(a_rep)
        menu.addSeparator()
        menu.addAction(a_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_normal() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def show_normal(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if self.cfg.get("minimize_to_tray", True) and not self.quitting:
            e.ignore()
            self.hide()
            self.tray.showMessage(APP_NAME, "K7 شغال بالخلفية جنب الساعة 👂", make_icon(), 2500)
        else:
            self.quit_app()

    def quit_app(self):
        self.quitting = True
        self.core.shutdown()
        self.tray.hide()
        QApplication.quit()

    # ------------------------------------------------------------ home
    def _tab_home(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        title = QLabel("K7 COMMAND")
        title.setObjectName("title")
        top.addWidget(title)
        top.addStretch()
        self.chip_listen = QLabel()
        self.chip_twitch = QLabel()
        self.chip_chat = QLabel()
        self.chip_obs = QLabel()
        for c in (self.chip_listen, self.chip_twitch, self.chip_chat, self.chip_obs):
            c.setObjectName("chip")
            top.addWidget(c)
        lay.addLayout(top)

        row = QHBoxLayout()
        self.listen_btn = QPushButton()
        self.listen_btn.setObjectName("primary")
        self.listen_btn.setMinimumHeight(44)
        self.listen_btn.clicked.connect(self.toggle_listen)
        row.addWidget(self.listen_btn, 2)
        tbox = QVBoxLayout()
        tbox.addWidget(hint("المؤقت"))
        self.timer_label = QLabel("--:--")
        self.timer_label.setObjectName("timer")
        tbox.addWidget(self.timer_label)
        row.addLayout(tbox, 1)
        lay.addLayout(row)

        lay.addWidget(QLabel("السجل:"))
        self.log_list = QListWidget()
        self.log_list.setWordWrap(True)
        self.log_list.itemClicked.connect(self._log_clicked)
        lay.addWidget(self.log_list, 1)

        test = QHBoxLayout()
        self.test_input = QLineEdit()
        self.test_input.setPlaceholderText("جرّب أمر بالكتابة بدون صوت… مثال: حوّل على البرب")
        self.test_input.returnPressed.connect(self.run_test)
        tbtn = QPushButton("نفّذ")
        tbtn.setObjectName("primary")
        tbtn.clicked.connect(self.run_test)
        clear = QPushButton("مسح السجل")
        clear.clicked.connect(lambda: self.log_list.clear())
        test.addWidget(self.test_input, 1)
        test.addWidget(tbtn)
        test.addWidget(clear)
        lay.addLayout(test)
        self.examples_label = hint("")
        lay.addWidget(self.examples_label)
        self.update_name_texts()
        return w

    @Slot(str)
    def set_timer_label(self, t):
        self.timer_label.setText(t or "--:--")

    def run_test(self):
        text = self.test_input.text().strip()
        if not text:
            return
        self.test_input.clear()
        self.add_log(f"⌨️ {text}", "heard")
        found, after = self.core.find_wake(text)
        if self.core.pending is not None and text.strip() in ("إلغاء", "الغاء", "لا", "اكيد", "أكيد"):
            self.core.on_heard(text, True)
            return
        self.core.handle_command(after if found else text)

    def _log_to_file(self, line):
        try:
            from .config import data_dir
            path = os.path.join(data_dir(), "k7.log")
            if os.path.exists(path) and os.path.getsize(path) > 512 * 1024:
                os.replace(path, os.path.join(data_dir(), "k7.old.log"))
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    def add_log(self, text, level="info"):
        self._log_to_file(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{level}] {text}")
        item = QListWidgetItem(f"{time.strftime('%H:%M:%S')}   {text}")
        item.setForeground(QColor(LEVEL_COLORS.get(level, "#e8e8ee")))
        self.log_list.addItem(item)
        while self.log_list.count() > 500:
            self.log_list.takeItem(0)
        self.log_list.scrollToBottom()

    def _marks(self):
        if getattr(self, "_marks_obj", None) is None:
            from . import voiceaccess
            from .marks import Marks
            self._marks_obj = Marks(voiceaccess.monitors_full)
        return self._marks_obj

    @Slot(list)
    def _marks_numbers(self, items):
        try:
            self._marks().show_numbers(items)
        except Exception as e:
            self.add_log(f"❌ ما قدرت أعرض الأرقام: {e}", "error")

    @Slot(tuple)
    def _marks_grid(self, region):
        try:
            self._marks().show_grid(region)
        except Exception as e:
            self.add_log(f"❌ ما قدرت أعرض الشبكة: {e}", "error")

    @Slot()
    def _marks_hide(self):
        if getattr(self, "_marks_obj", None) is not None:
            self._marks_obj.hide()

    @Slot(str)
    def add_teach_item(self, phrase):
        item = QListWidgetItem(f"            💡 اضغط هنا وعلّمني وش تقصد بـ«{phrase}» — وبعدها أفهمها على طول")
        item.setForeground(QColor("#c4a7ff"))
        item.setData(Qt.UserRole, phrase)
        self.log_list.addItem(item)
        self.log_list.scrollToBottom()

    def _log_clicked(self, item):
        phrase = item.data(Qt.UserRole)
        if phrase:
            self.teach(phrase)

    def teach(self, phrase):
        dlg = QInputDialog(self)
        dlg.setLayoutDirection(Qt.RightToLeft)
        dlg.setWindowTitle("📚 علّمني")
        dlg.setLabelText(f"لما تقول «{phrase}» وش تقصد؟\n"
                         "اكتب الأمر بالطريقة اللي أفهمها، مثل: افتح الحاسبة  /  حوّل على البرب  /  ماكرو برب")
        dlg.setOkButtonText("احفظ")
        dlg.setCancelButtonText("إلغاء")
        dlg.resize(520, 160)
        if not dlg.exec():
            return
        target = dlg.textValue().strip()
        if not target:
            return
        found, after = self.core.find_wake(target)
        target = after if found else target
        try:
            act = self.core.parser.parse(target)
        except Exception:
            act = None
        if act is None or act.kind == "error":
            msg = act.params.get("message") if act is not None else "ما فهمته"
            QMessageBox.warning(self, "📚 علّمني", f"الأمر «{target}» بعد ما أفهمه ({msg}).\n"
                                                  "جرّب تكتبه بطريقة ثانية، مثل «افتح …» أو «شغّل …».")
            return
        learned = dict(self.cfg.get("learned") or {})
        learned[phrase] = target
        self.cfg.set("learned", learned)
        self.add_log(f"📚 تعلّمت: «{phrase}» = {act.label}", "ok")
        if hasattr(self, "t_learned"):
            self.t_learned.set_rows([[k, v] for k, v in learned.items()])

    def toggle_listen(self):
        on = not self.core.listener.active.is_set()
        self.core.set_listening(on)
        self.refresh_status()

    def refresh_status(self):
        st = self.core.listen_state
        active = self.core.listener.active.is_set()
        labels = {"listening": "🟢 يسمع", "paused": "⏸️ متوقف", "calibrating": "🟡 يضبط المايك…",
                  "ptt": "🔴 يسجّل", "mic_error": "⚠️ مشكلة بالمايك", "off": "⏸️ متوقف"}
        self.chip_listen.setText(labels.get(st, st) if active or st == "ptt" else "⏸️ متوقف")
        tw = self.core.twitch
        self.chip_twitch.setText(f"🟣 {tw.login}" if tw.logged_in else "🟣 تويتش: غير متصل")
        self.chip_chat.setText("💬 الشات متصل" if self.core.chat.connected else "💬 الشات: —")
        self.chip_obs.setText("🎬 OBS متصل" if self.core.obs.connected else "🎬 OBS: غير متصل")
        self.listen_btn.setText("⏸️  إيقاف الاستماع" if active else "▶️  تشغيل الاستماع")
        self.a_listen.setText("⏸️  إيقاف الاستماع" if active else "▶️  تشغيل الاستماع")
        if hasattr(self, "tw_status"):
            self.tw_status.setText(f"متصل كـ <b>{tw.login}</b>" if tw.logged_in else "غير متصل")
            self.obs_status.setText("متصل ✅" if self.core.obs.connected else "غير متصل")

    # ------------------------------------------------------------ accounts
    def _tab_accounts(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        g = QGroupBox("تويتش")
        f = QFormLayout(g)
        from .config import DEFAULT_CLIENT_ID
        cur = self.cfg.get("client_id", "") or ""
        self.client_id = QLineEdit("" if cur == DEFAULT_CLIENT_ID else cur)
        self.client_id.setPlaceholderText("اتركه فاضي — البرنامج يستخدم الـ Client ID المدمج")
        self.tw_adv = QCheckBox("متقدم: استخدم Client ID خاص فيني")
        self.tw_adv.setChecked(bool(self.client_id.text()))
        self.tw_status = QLabel()
        self.tw_login_btn = QPushButton("🟣 تسجيل الدخول بتويتش")
        self.tw_login_btn.setObjectName("primary")
        self.tw_login_btn.clicked.connect(self.twitch_login)
        out = QPushButton("تسجيل خروج")
        out.setObjectName("danger")
        out.clicked.connect(self.twitch_logout)
        btns = QHBoxLayout()
        btns.addWidget(self.tw_login_btn)
        btns.addWidget(out)
        f.addRow("الحالة:", self.tw_status)
        f.addRow(btns)
        f.addRow(hint("اضغط «تسجيل الدخول بتويتش»، يفتح لك موقع تويتش، توافق، وخلاص. "
                      "الدخول يصير من صفحة تويتش الرسمية، والبرنامج ما يشوف كلمة السر أبد."))
        gt = QPushButton("📖 شرح ربط تويتش")
        gt.clicked.connect(lambda: self.show_guide("twitch"))
        f.addRow(gt)
        f.addRow(self.tw_adv)
        self._cid_label = QLabel("Client ID:")
        f.addRow(self._cid_label, self.client_id)

        def _adv(on):
            self._cid_label.setVisible(on)
            self.client_id.setVisible(on)
            if not on:
                self.client_id.clear()
        self.tw_adv.toggled.connect(_adv)
        _adv(self.tw_adv.isChecked())
        lay.addWidget(g)

        g2 = QGroupBox("OBS")
        f2 = QFormLayout(g2)
        self.obs_host = QLineEdit(str(self.cfg.get("obs_host", "localhost")))
        self.obs_port = QSpinBox()
        self.obs_port.setRange(1, 65535)
        self.obs_port.setValue(int(self.cfg.get("obs_port", 4455)))
        self.obs_pass = QLineEdit(self.cfg.get("obs_password", ""))
        self.obs_pass.setEchoMode(QLineEdit.Password)
        self.obs_auto = QCheckBox("اتصل تلقائياً لما يفتح البرنامج")
        self.obs_auto.setChecked(bool(self.cfg.get("obs_auto_connect", True)))
        self.obs_status = QLabel()
        cbtn = QPushButton("🔌 اتصال")
        cbtn.setObjectName("primary")
        cbtn.clicked.connect(self.obs_connect)
        f2.addRow("العنوان:", self.obs_host)
        f2.addRow("المنفذ:", self.obs_port)
        f2.addRow("كلمة السر:", self.obs_pass)
        f2.addRow(self.obs_auto)
        f2.addRow("الحالة:", self.obs_status)
        f2.addRow(cbtn)
        go_ = QPushButton("📖 شرح ربط OBS")
        go_.clicked.connect(lambda: self.show_guide("obs"))
        f2.addRow(go_)
        f2.addRow(hint("في OBS: Tools ← WebSocket Server Settings ← فعّل Enable WebSocket server، "
                       "وانسخ المنفذ وكلمة السر من Show Connect Info."))
        lay.addWidget(g2)
        lay.addStretch()
        return w

    def twitch_login(self):
        from .config import DEFAULT_CLIENT_ID
        self.cfg.set("client_id", self.client_id.text().strip() or DEFAULT_CLIENT_ID)
        self.tw_login_btn.setEnabled(False)
        self.tw_login_btn.setText("…جاري")

        def got_code(device):
            code = device.get("user_code", "")
            uri = device.get("verification_uri", "https://www.twitch.tv/activate")
            QApplication.clipboard().setText(code)
            webbrowser.open(uri)
            self._login_box = QMessageBox(self)
            self._login_box.setLayoutDirection(Qt.RightToLeft)
            self._login_box.setWindowTitle("تسجيل الدخول بتويتش")
            self._login_box.setText(f"فتحت لك صفحة تويتش في المتصفح.\n\nلو طلب كود، الصق هذا (نسخته لك):\n\n"
                                    f"      {code}\n\nبعدها اضغط Authorize وارجع هنا.")
            self._login_box.setStandardButtons(QMessageBox.Cancel)
            self._login_box.button(QMessageBox.Cancel).setText("إلغاء")
            self._login_stop = threading.Event()
            self._login_box.rejected.connect(lambda: self._login_stop and self._login_stop.set())
            self._login_box.show()
            stop = self._login_stop
            run_bg(self.bridge, lambda: self.core.twitch.wait_device_login(device, stop), done, fail)

        def done(login):
            if getattr(self, "_login_box", None):
                self._login_box.blockSignals(True)
                self._login_box.close()
            self.tw_login_btn.setEnabled(True)
            self.tw_login_btn.setText("🟣 تسجيل الدخول بتويتش")
            self.add_log(f"✅ تم تسجيل الدخول: {login}", "ok")
            self.refresh_status()

        def fail(msg):
            if getattr(self, "_login_box", None):
                self._login_box.blockSignals(True)
                self._login_box.close()
            self.tw_login_btn.setEnabled(True)
            self.tw_login_btn.setText("🟣 تسجيل الدخول بتويتش")
            self.add_log(f"❌ تسجيل الدخول: {msg}", "error")
            QMessageBox.warning(self, "تويتش", msg)

        run_bg(self.bridge, self.core.twitch.start_device_login, got_code, fail)

    def twitch_logout(self):
        run_bg(self.bridge, self.core.twitch.logout, lambda _: (self.add_log("تم تسجيل الخروج", "info"),
                                                                 self.refresh_status()))

    def obs_connect(self):
        self.cfg.data.update({"obs_host": self.obs_host.text().strip() or "localhost",
                              "obs_port": self.obs_port.value(), "obs_password": self.obs_pass.text(),
                              "obs_auto_connect": self.obs_auto.isChecked()})
        self.cfg.save()
        self.obs_status.setText("…جاري الاتصال")

        def ok(_):
            self.add_log("✅ متصل بـ OBS", "ok")
            self.refresh_status()
            self.load_obs_tables()

        def bad(msg):
            self.refresh_status()
            self.add_log(f"❌ {msg}", "error")
            QMessageBox.warning(self, "OBS", msg)
        run_bg(self.bridge, self.core.connect_obs, ok, bad)

    # ------------------------------------------------------------ obs mapping
    def _tab_obs(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        gd = QPushButton("📖 شرح الربط (OBS وتويتش)")
        gd.clicked.connect(lambda: self.show_guide("obs"))
        rb = QPushButton("🔄 جيب المشاهد والسورسات من OBS")
        rb.setObjectName("primary")
        rb.clicked.connect(self.obs_connect)
        sv = QPushButton("💾 حفظ")
        sv.clicked.connect(self.save_obs_tables)
        top.addWidget(rb)
        top.addWidget(sv)
        top.addWidget(gd)
        top.addStretch()
        lay.addLayout(top)
        lay.addWidget(hint("اكتب الكلمات اللي بتقولها لكل واحد، وافصل بينها بفاصلة. مثال: برب, استراحة"))
        grid = QHBoxLayout()
        self.t_scenes = AliasTable(["المشهد في OBS", "الكلمات اللي تقولها"], True)
        self.t_sources = AliasTable(["السورس", "الكلمات اللي تقولها"], True)
        self.t_audio = AliasTable(["الصوت", "الكلمات اللي تقولها"], True)
        for title, t in (("المشاهد", self.t_scenes), ("السورسات", self.t_sources), ("الأصوات", self.t_audio)):
            g = QGroupBox(title)
            v = QVBoxLayout(g)
            v.addWidget(t)
            grid.addWidget(g)
        lay.addLayout(grid, 1)
        f = QFormLayout()
        self.mic_input = QComboBox()
        self.timer_src = QComboBox()
        f.addRow("سورس المايك (لأمر «اكتم المايك»):", self.mic_input)
        f.addRow("سورس نص المؤقت (Text):", self.timer_src)
        lay.addLayout(f)
        self.load_obs_tables()
        return w

    def load_obs_tables(self):
        cache = self.core.obs.cache
        for table, key, cfg_key in ((self.t_scenes, "scenes", "scene_aliases"),
                                    (self.t_sources, "sources", "source_aliases"),
                                    (self.t_audio, "audio", "audio_aliases")):
            aliases = self.cfg.get(cfg_key) or {}
            names = list(cache.get(key, []))
            for n in aliases:
                if n not in names:
                    names.append(n)
            table.set_rows([[n, ", ".join(aliases.get(n, []))] for n in names])
        for combo, items, cur in ((self.mic_input, cache.get("audio", []), self.cfg.get("mic_input", "")),
                                  (self.timer_src, cache.get("text", []), self.cfg.get("timer_obs_source", ""))):
            combo.clear()
            combo.addItem("— تلقائي / بدون —", "")
            for it in items:
                combo.addItem(it, it)
            if cur and combo.findData(cur) < 0:
                combo.addItem(cur, cur)
            combo.setCurrentIndex(max(0, combo.findData(cur)))

    def save_obs_tables(self):
        for table, cfg_key in ((self.t_scenes, "scene_aliases"), (self.t_sources, "source_aliases"),
                               (self.t_audio, "audio_aliases")):
            self.cfg.data[cfg_key] = {r[0]: split_list(r[1]) for r in table.rows() if r[0] and split_list(r[1])}
        self.cfg.data["mic_input"] = self.mic_input.currentData() or ""
        self.cfg.data["timer_obs_source"] = self.timer_src.currentData() or ""
        self.cfg.save()
        self.add_log("💾 انحفظت إعدادات OBS", "ok")

    # ------------------------------------------------------------ commands
    def _tab_commands(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        g = QGroupBox("الأوامر المفعّلة")
        grid = QGridLayout(g)
        self.cmd_checks = {}
        for i, (key, label) in enumerate(COMMAND_GROUPS.items()):
            cb = QCheckBox(label)
            cb.setChecked(self.cfg.enabled(key))
            self.cmd_checks[key] = cb
            grid.addWidget(cb, i // 2, i % 2)
        left.addWidget(g)
        g2 = QGroupBox("الحماية والمدد")
        f = QFormLayout(g2)
        self.spins = {}
        for key, label, lo, hi in (("cancel_window_seconds", "نافذة الإلغاء (ثواني، 0 = بدون)", 0, 10),
                                   ("confirm_seconds", "مهلة التأكيد للأوامر الخطيرة", 3, 30),
                                   ("poll_seconds", "مدة التصويت (ثواني)", 15, 1800),
                                   ("prediction_seconds", "مدة التوقّع (ثواني)", 30, 1800),
                                   ("timeout_seconds", "التايم أوت الافتراضي (ثواني)", 1, 1209600),
                                   ("slow_seconds", "السلو مود الافتراضي (ثواني)", 3, 120),
                                   ("ad_seconds", "الإعلان الافتراضي (ثواني)", 30, 180),
                                   ("volume_step", "درجات صوت الجهاز", 1, 50)):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setValue(int(self.cfg.get(key, lo)))
            self.spins[key] = sp
            f.addRow(label + ":", sp)
        left.addWidget(g2)
        sv = QPushButton("💾 حفظ")
        sv.setObjectName("primary")
        sv.clicked.connect(self.save_commands)
        left.addWidget(sv)
        left.addStretch()
        lay.addLayout(left, 1)

        guide = QTextBrowser()
        guide.setOpenExternalLinks(True)
        guide.setHtml(COMMAND_GUIDE)
        lay.addWidget(guide, 1)
        return w

    def save_commands(self):
        self.cfg.data["enabled_commands"] = {k: cb.isChecked() for k, cb in self.cmd_checks.items()}
        for k, sp in self.spins.items():
            self.cfg.data[k] = sp.value()
        self.cfg.save()
        self.add_log("💾 انحفظت الأوامر", "ok")

    # ------------------------------------------------------------ macros
    def _tab_macros(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        self.macro_list = QListWidget()
        self.macro_list.currentRowChanged.connect(self.show_macro)
        left.addWidget(QLabel("الماكروهات:"))
        left.addWidget(self.macro_list, 1)
        r = QHBoxLayout()
        add = QPushButton("➕ جديد")
        add.clicked.connect(self.new_macro)
        rem = QPushButton("🗑️ حذف")
        rem.setObjectName("danger")
        rem.clicked.connect(self.delete_macro)
        r.addWidget(add)
        r.addWidget(rem)
        left.addLayout(r)
        lay.addLayout(left, 1)

        right = QVBoxLayout()
        f = QFormLayout()
        self.m_name = QLineEdit()
        self.m_triggers = QLineEdit()
        self.m_triggers.setPlaceholderText("مثال: برب, استراحة, brb")
        f.addRow("اسم الماكرو:", self.m_name)
        f.addRow("الكلمات اللي تشغله:", self.m_triggers)
        right.addLayout(f)
        right.addWidget(QLabel("الخطوات (تتنفذ بالترتيب):"))
        self.m_steps = QListWidget()
        self.m_steps.itemDoubleClicked.connect(lambda _: self.edit_step())
        right.addWidget(self.m_steps, 1)
        sr = QHBoxLayout()
        for text, fn in (("➕ خطوة", self.add_step), ("✏️ تعديل", self.edit_step), ("🗑️ حذف", self.del_step),
                         ("⬆️", lambda: self.move_step(-1)), ("⬇️", lambda: self.move_step(1))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            sr.addWidget(b)
        right.addLayout(sr)
        br = QHBoxLayout()
        sv = QPushButton("💾 حفظ الماكرو")
        sv.setObjectName("primary")
        sv.clicked.connect(self.save_macro)
        tst = QPushButton("▶️ جرّبه")
        tst.clicked.connect(self.test_macro)
        br.addWidget(sv)
        br.addWidget(tst)
        right.addLayout(br)
        right.addWidget(hint("مثال: ماكرو «برب» = حوّل على مشهد البرب ← اكتم المايك ← اكتب في الشات «راجع بعد شوي». "
                             "تقدر تضيف خطوة «انتظر» بين الخطوات."))
        lay.addLayout(right, 2)
        self._steps = []
        self.load_macros()
        return w

    def load_macros(self, select=0):
        self.macro_list.blockSignals(True)
        self.macro_list.clear()
        for m in self.cfg.get("macros") or []:
            self.macro_list.addItem(m.get("name", "بدون اسم"))
        self.macro_list.blockSignals(False)
        if self.macro_list.count():
            self.macro_list.setCurrentRow(min(select, self.macro_list.count() - 1))
            self.show_macro(self.macro_list.currentRow())
        else:
            self.show_macro(-1)

    def show_macro(self, row):
        macros = self.cfg.get("macros") or []
        m = macros[row] if 0 <= row < len(macros) else {"name": "", "triggers": [], "steps": []}
        self.m_name.setText(m.get("name", ""))
        self.m_triggers.setText(", ".join(m.get("triggers") or []))
        self._steps = [dict(s) for s in m.get("steps") or []]
        self.render_steps()

    def render_steps(self):
        from .parser import action_from_step
        self.m_steps.clear()
        for i, s in enumerate(self._steps, 1):
            try:
                label = action_from_step(s).label
            except Exception:
                label = s.get("kind")
            self.m_steps.addItem(f"{i}. {label}")

    def new_macro(self):
        macros = self.cfg.get("macros") or []
        macros.append({"name": f"ماكرو {len(macros) + 1}", "triggers": [], "steps": []})
        self.cfg.set("macros", macros)
        self.load_macros(len(macros) - 1)

    def delete_macro(self):
        row = self.macro_list.currentRow()
        macros = self.cfg.get("macros") or []
        if 0 <= row < len(macros):
            if QMessageBox.question(self, "حذف", f"تحذف ماكرو «{macros[row].get('name')}»؟") == QMessageBox.Yes:
                macros.pop(row)
                self.cfg.set("macros", macros)
                self.load_macros(max(0, row - 1))

    def add_step(self):
        d = StepDialog(self)
        if d.exec():
            self._steps.append(d.step())
            self.render_steps()

    def edit_step(self):
        i = self.m_steps.currentRow()
        if 0 <= i < len(self._steps):
            d = StepDialog(self, self._steps[i])
            if d.exec():
                self._steps[i] = d.step()
                self.render_steps()
                self.m_steps.setCurrentRow(i)

    def del_step(self):
        i = self.m_steps.currentRow()
        if 0 <= i < len(self._steps):
            self._steps.pop(i)
            self.render_steps()

    def move_step(self, d):
        i = self.m_steps.currentRow()
        j = i + d
        if 0 <= i < len(self._steps) and 0 <= j < len(self._steps):
            self._steps[i], self._steps[j] = self._steps[j], self._steps[i]
            self.render_steps()
            self.m_steps.setCurrentRow(j)

    def save_macro(self):
        row = self.macro_list.currentRow()
        macros = self.cfg.get("macros") or []
        m = {"name": self.m_name.text().strip() or "بدون اسم",
             "triggers": split_list(self.m_triggers.text()), "steps": self._steps}
        if 0 <= row < len(macros):
            macros[row] = m
        else:
            macros.append(m)
            row = len(macros) - 1
        self.cfg.set("macros", macros)
        self.load_macros(row)
        self.add_log(f"💾 انحفظ ماكرو «{m['name']}»", "ok")

    def test_macro(self):
        self.save_macro()
        from .parser import Action
        self.core.dispatch(Action("macro", {"name": self.m_name.text().strip()}))

    # ------------------------------------------------------------ counters & timer
    def _tab_counters(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        g = QGroupBox("العدادات")
        v = QVBoxLayout(g)
        self.t_counters = AliasTable(["الاسم", "كلمات ثانية له", "القيمة", "سورس نص في OBS (اختياري)",
                                      "الشكل على الشاشة"])
        v.addWidget(self.t_counters)
        r = QHBoxLayout()
        a = QPushButton("➕ عداد")
        a.clicked.connect(lambda: self.t_counters.add_row(["", "", "0", "", "{value}"]))
        d = QPushButton("🗑️ حذف")
        d.setObjectName("danger")
        d.clicked.connect(self.t_counters.remove_selected)
        s = QPushButton("💾 حفظ")
        s.setObjectName("primary")
        s.clicked.connect(self.save_counters)
        op = QPushButton("📂 مجلد ملفات النصوص")
        op.clicked.connect(lambda: self._open_folder(overlays_dir()))
        for b in (a, d, s, op):
            r.addWidget(b)
        r.addStretch()
        v.addLayout(r)
        v.addWidget(hint("«الشكل على الشاشة» فيه {value} مكان الرقم، مثال: الموتات: {value}. "
                         "تقدر تحط سورس Text في OBS وتختار «Read from file» وتختار ملف العداد من المجلد، "
                         "أو تكتب اسم سورس النص هنا ويتحدث مباشرة."))
        lay.addWidget(g, 2)

        g2 = QGroupBox("المؤقت")
        f = QFormLayout(g2)
        self.timer_msg = QLineEdit(self.cfg.get("timer_end_chat", ""))
        f.addRow("رسالة في الشات لما يخلص (فاضي = بدون):", self.timer_msg)
        r2 = QHBoxLayout()
        self.timer_test = QSpinBox()
        self.timer_test.setRange(1, 600)
        self.timer_test.setValue(5)
        self.timer_test.setSuffix(" دقيقة")
        st = QPushButton("▶️ ابدأ")
        st.clicked.connect(lambda: self.core.start_timer(self.timer_test.value() * 60))
        sp = QPushButton("⏹️ وقّف")
        sp.clicked.connect(self.core.stop_timer)
        sv = QPushButton("💾 حفظ")
        sv.setObjectName("primary")
        sv.clicked.connect(lambda: (self.cfg.set("timer_end_chat", self.timer_msg.text().strip()),
                                    self.add_log("💾 انحفظ", "ok")))
        for b in (self.timer_test, st, sp, sv):
            r2.addWidget(b)
        f.addRow(r2)
        f.addRow(hint("سورس النص حق المؤقت تختاره من صفحة OBS، أو استخدم ملف timer.txt من مجلد الملفات."))
        lay.addWidget(g2, 1)
        self.load_counters()
        return w

    def load_counters(self):
        rows = []
        for name, c in (self.cfg.get("counters") or {}).items():
            rows.append([name, ", ".join(c.get("aliases") or []), str(c.get("value", 0)),
                         c.get("obs_source", ""), c.get("format", "{value}")])
        self.t_counters.set_rows(rows)

    def save_counters(self):
        counters = {}
        for name, aliases, value, src, fmt in self.t_counters.rows():
            if not name:
                continue
            try:
                val = int(value or 0)
            except ValueError:
                val = 0
            counters[name] = {"aliases": split_list(aliases), "value": val, "obs_source": src,
                              "format": fmt or "{value}"}
        self.cfg.set("counters", counters)
        for n in counters:
            self.core.render_counter(n)
        self.add_log("💾 انحفظت العدادات", "ok")

    @staticmethod
    def _open_folder(path):
        if sys.platform == "win32":
            os.startfile(path)
        else:
            webbrowser.open("file://" + path)

    # ------------------------------------------------------------ apps & names
    def _tab_names(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        g = QGroupBox("البرامج (للأمر «افتح …»)")
        v = QVBoxLayout(g)
        self.t_apps = AliasTable(["الاسم اللي تقوله", "مسار البرنامج أو رابط"])
        self.t_apps.set_rows([[k, p] for k, p in (self.cfg.get("apps") or {}).items()])
        v.addWidget(self.t_apps)
        r = QHBoxLayout()
        a = QPushButton("➕")
        a.clicked.connect(lambda: self.t_apps.add_row())
        br = QPushButton("📁 اختر ملف للصف المحدد")
        br.clicked.connect(self.browse_app)
        d = QPushButton("🗑️")
        d.clicked.connect(self.t_apps.remove_selected)
        for b in (a, br, d):
            r.addWidget(b)
        v.addLayout(r)
        v.addWidget(hint("تقدر تحط رابط بدل الملف، مثل steam://rungameid/730 أو https://…"))
        lay.addWidget(g)

        g2 = QGroupBox("الأسماء (للبان والتايم أوت والرِيد والشاوت أوت)")
        v2 = QVBoxLayout(g2)
        self.t_nicks = AliasTable(["الاسم اللي تقوله", "اسم الحساب في تويتش"])
        self.t_nicks.set_rows([[k, p] for k, p in (self.cfg.get("nicknames") or {}).items()])
        v2.addWidget(self.t_nicks)
        r2 = QHBoxLayout()
        a2 = QPushButton("➕")
        a2.clicked.connect(lambda: self.t_nicks.add_row())
        d2 = QPushButton("🗑️")
        d2.clicked.connect(self.t_nicks.remove_selected)
        r2.addWidget(a2)
        r2.addWidget(d2)
        v2.addLayout(r2)
        v2.addWidget(hint("البرنامج يحاول يعرف الاسم من اللي كتبوا في الشات، بس الأضمن تضيف الأسماء هنا. "
                          "مثال: عبودي ← abood_tv"))
        lay.addWidget(g2)

        sv = QPushButton("💾 حفظ")
        sv.setObjectName("primary")
        sv.clicked.connect(self.save_names)
        col = QVBoxLayout()
        col.addStretch()
        col.addWidget(sv)
        lay.addLayout(col)
        return w

    def _tab_shortcuts(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(hint("اكتب كلمة قصيرة، والأمر اللي تبيه يصير لما تقولها. مثال: لو قلت «بسبس» ← «افتح ديسكورد وحوّل على البرب».\n"
                           "تقدر تحط أكثر من أمر بينها «و» أو «ثم». ولما ما أفهم أمر، اضغط «💡 علّمني» في السجل ويتحفظ هنا."))
        self.t_learned = AliasTable(["لما أقول (الاختصار)", "ينفّذ الأمر"])
        self.t_learned.set_rows([[k, v] for k, v in (self.cfg.get("learned") or {}).items()])
        lay.addWidget(self.t_learned, 1)
        r = QHBoxLayout()
        a = QPushButton("➕ اختصار جديد")
        a.clicked.connect(lambda: self.t_learned.add_row())
        t = QPushButton("▶️ جرّب المحدد")
        t.clicked.connect(self.try_shortcut)
        d = QPushButton("🗑️ احذف المحدد")
        d.clicked.connect(self.t_learned.remove_selected)
        sv = QPushButton("💾 حفظ الاختصارات")
        sv.setObjectName("primary")
        sv.clicked.connect(self.save_shortcuts)
        for b in (a, t, d):
            r.addWidget(b)
        r.addStretch()
        r.addWidget(sv)
        lay.addLayout(r)
        return w

    def _shortcut_rows(self):
        return {r[0].strip(): r[1].strip() for r in self.t_learned.rows() if r[0].strip() and r[1].strip()}

    def save_shortcuts(self):
        from .parser import split_commands
        rows = self._shortcut_rows()
        bad = []
        for word, cmd in rows.items():
            parts = split_commands(cmd)
            for part in parts:
                found, after = self.core.find_wake(part)
                a = self.core.parser.parse(after if found else part)
                if a is None or a.kind == "error":
                    bad.append(f"«{word}» ← «{part}»")
        self.cfg.set("learned", rows)
        self.add_log(f"💾 انحفظت {len(rows)} اختصار", "ok")
        if bad:
            QMessageBox.warning(self, "الاختصارات", "انحفظت، بس هذي الأوامر ما فهمتها، عدّلها:\n\n" + "\n".join(bad))

    def try_shortcut(self):
        row = self.t_learned.currentRow()
        if row < 0:
            return
        cmd = (self.t_learned.item(row, 1).text() if self.t_learned.item(row, 1) else "").strip()
        if cmd:
            self.add_log(f"▶️ أجرّب الاختصار: {cmd}", "heard")
            self.core.handle_command(cmd)

    def browse_app(self):
        row = self.t_apps.currentRow()
        if row < 0:
            self.t_apps.add_row()
            row = self.t_apps.rowCount() - 1
        path, _ = QFileDialog.getOpenFileName(self, "اختر البرنامج", "", "Programs (*.exe *.lnk *.url *.bat);;All (*)")
        if path:
            self.t_apps.setItem(row, 1, QTableWidgetItem(os.path.normpath(path)))

    def save_names(self):
        self.cfg.data["apps"] = {r[0]: r[1] for r in self.t_apps.rows() if r[0]}
        self.cfg.data["nicknames"] = {r[0]: r[1].lstrip("@").lower() for r in self.t_nicks.rows() if r[0] and r[1]}
        self.cfg.save()
        self.add_log("💾 انحفظت البرامج والأسماء", "ok")

    # ------------------------------------------------------------ settings
    def _tab_settings(self):
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        w = QWidget()
        outer.setWidget(w)
        lay = QVBoxLayout(w)

        g = QGroupBox("الاستماع")
        f = QFormLayout(g)
        self.s_mode = QComboBox()
        for key, label in (("both", "الاثنين: اسم المساعد + زر الضغط"), ("wake", "اسم المساعد بس"),
                           ("ptt", "زر الضغط للكلام بس")):
            self.s_mode.addItem(label, key)
        self.s_mode.setCurrentIndex(max(0, self.s_mode.findData(self.cfg.get("listen_mode"))))
        self.s_name = QLineEdit(self.cfg.get("assistant_name", "كي سفن"))
        self.s_name.setPlaceholderText("مثال: كي سفن، عزيز، شهاب")
        self.s_wake = QLineEdit(", ".join(self.cfg.get("wake_words") or []))
        self.s_wake.setPlaceholderText("اختياري — طرق ثانية ممكن ينكتب فيها الاسم، افصل بفاصلة")
        self.s_ptt = QLineEdit(self.cfg.get("ptt_key", "f8"))
        rec = QPushButton("🎯 سجّل زر (أو زر الماوس الجانبي)")
        rec.clicked.connect(self.capture_key)
        pr = QHBoxLayout()
        pr.addWidget(self.s_ptt, 1)
        pr.addWidget(rec)
        self.s_lang = QComboBox()
        self.s_lang.addItem("عربي (السعودية)", "ar-SA")
        self.s_lang.addItem("English (US)", "en-US")
        self.s_lang.setCurrentIndex(max(0, self.s_lang.findData(self.cfg.get("language"))))
        self.s_mic = QComboBox()
        self.s_mic.addItem("المايك الافتراضي في ويندوز", None)
        seen = set()
        for i, name in list_microphones():
            if name in seen:
                continue
            seen.add(name)
            self.s_mic.addItem(name, i)
        self.s_mic.setCurrentIndex(max(0, self.s_mic.findData(self.cfg.get("mic_index"))))
        self.s_pause = QComboBox()
        for val, label in ((0.3, "سريع جداً (لو تتكلم بدون وقفات)"), (0.45, "سريع"),
                           (0.7, "عادي (الافتراضي)"), (1.0, "بطيء (لو يقطع كلامك)")):
            self.s_pause.addItem(label, val)
        cur_p = float(self.cfg.get("pause_seconds", 0.7))
        self.s_pause.setCurrentIndex(min(range(self.s_pause.count()),
                                         key=lambda i: abs(self.s_pause.itemData(i) - cur_p)))
        self.s_await = QSpinBox()
        self.s_await.setRange(2, 20)
        self.s_await.setValue(int(self.cfg.get("await_command_seconds", 6)))
        self.s_autolisten = QCheckBox("يبدأ يسمع أول ما يفتح البرنامج")
        self.s_autolisten.setChecked(bool(self.cfg.get("start_listening_on_launch", True)))
        self.s_game = QCheckBox("🎮 وضع اللعب: لما تكون لعبة بملء الشاشة، ما ينفّذ إلا إذا بدأت كلامك باسمه")
        self.s_game.setChecked(bool(self.cfg.get("game_mode", True)))
        f.addRow("اسم المساعد (تناديه فيه):", self.s_name)
        f.addRow("أسماء ثانية له:", self.s_wake)
        f.addRow("طريقة الاستماع:", self.s_mode)
        f.addRow("زر الضغط للكلام:", pr)
        f.addRow("لغة الكلام:", self.s_lang)
        microw = QHBoxLayout()
        microw.addWidget(self.s_mic, 1)
        mt = QPushButton("🎤 اختبر المايك")
        mt.clicked.connect(self.test_mic)
        microw.addWidget(mt)
        f.addRow("المايك:", microw)
        f.addRow("سرعة الالتقاط:", self.s_pause)
        f.addRow("كم ثانية ينتظر الأمر بعد ما تناديه:", self.s_await)
        f.addRow(self.s_autolisten)
        f.addRow(self.s_game)
        f.addRow(hint("لو ناديته بالاسم لحاله يقول «أسمعك»، وبعدها عندك كم ثانية تقول الأمر. "
                      "اختر اسم ما تقوله كثير في كلامك العادي عشان ما يتحرك بالغلط."))
        lay.addWidget(g)

        gk = QGroupBox("🎮 اختصارات الديسكورد و NVIDIA")
        fk = QFormLayout(gk)
        self.s_dmute = QLineEdit(self.cfg.get("discord_mute_key", ""))
        self.s_dmute.setPlaceholderText("اختياري — مثال: ctrl+alt+m")
        self.s_ddeaf = QLineEdit(self.cfg.get("discord_deafen_key", ""))
        self.s_ddeaf.setPlaceholderText("اختياري — مثال: ctrl+alt+d")
        self.s_nv = QLineEdit(self.cfg.get("nvidia_replay_key", "alt+f10"))
        fk.addRow("كتم المايك في الديسكورد:", self.s_dmute)
        fk.addRow("الديفن في الديسكورد:", self.s_ddeaf)
        fk.addRow("حفظ اللقطة في NVIDIA:", self.s_nv)
        fk.addRow(hint("لو حطيت نفس الاختصار في الديسكورد (User Settings ← Keybinds)، الكتم يشتغل وأنت داخل "
                       "اللعبة بدون ما تطلع منها. لو تركتها فاضية، البرنامج يجيب الديسكورد قدام ثانية ويرجعك."))
        lay.addWidget(gk)

        gb = QGroupBox("🌐 المتصفح")
        fb = QFormLayout(gb)
        self.s_browser = QComboBox()
        self.s_browser.addItem("المتصفح الافتراضي في ويندوز", "")
        for bname, bpath in k7system.detect_browsers():
            self.s_browser.addItem(bname, bpath)
        cur = self.cfg.get("browser_path", "")
        if cur and self.s_browser.findData(cur) < 0:
            self.s_browser.addItem(os.path.basename(cur), cur)
        self.s_browser.setCurrentIndex(max(0, self.s_browser.findData(cur)))
        bbtn = QPushButton("📁 متصفح ثاني…")
        bbtn.clicked.connect(self.browse_browser)
        br = QHBoxLayout()
        br.addWidget(self.s_browser, 1)
        br.addWidget(bbtn)
        fb.addRow("تنفتح الروابط واليوتيوب في:", br)
        lay.addWidget(gb)

        g2 = QGroupBox("الصوت والتشغيل")
        f2 = QFormLayout(g2)
        self.s_say = QCheckBox("يقول «أسمعك» بصوت لما تناديه (ممكن يتداخل مع كلامك — الصفّارة تكفي)")
        self.s_say.setChecked(bool(self.cfg.get("say_listening", False)))
        self.s_sounds = QCheckBox("أصوات التنبيه (سمعتك / تم / خطأ)")
        self.s_sounds.setChecked(bool(self.cfg.get("sounds", True)))
        self.s_tts = QCheckBox("يرد بالصوت (قراءة الشات، العدادات، نهاية المؤقت)")
        self.s_tts.setChecked(bool(self.cfg.get("tts", True)))
        self.s_rate = QSpinBox()
        self.s_rate.setRange(80, 300)
        self.s_rate.setValue(int(self.cfg.get("tts_rate", 170)))
        self.s_startup = QCheckBox("يشتغل تلقائياً مع ويندوز")
        self.s_startup.setChecked(bool(self.cfg.get("start_with_windows", False)))
        self.s_tray = QCheckBox("زر الإغلاق يصغّره جنب الساعة بدل ما يقفله")
        self.s_tray.setChecked(bool(self.cfg.get("minimize_to_tray", True)))
        self.s_overlay = QCheckBox("مؤشر صغير فوق الشاشة يبين لك لما يسمعك وينفّذ (يبان فوق الألعاب)")
        self.s_overlay.setChecked(bool(self.cfg.get("overlay", True)))
        self.s_overlay_pos = QComboBox()
        self.s_overlay_pos.addItem("فوق في النص", "top")
        self.s_overlay_pos.addItem("تحت في النص", "bottom")
        self.s_overlay_pos.setCurrentIndex(max(0, self.s_overlay_pos.findData(self.cfg.get("overlay_pos", "top"))))
        f2.addRow(self.s_sounds)
        f2.addRow(self.s_say)
        f2.addRow(self.s_overlay)
        f2.addRow("مكان المؤشر:", self.s_overlay_pos)
        f2.addRow(self.s_tts)
        f2.addRow("سرعة الكلام:", self.s_rate)
        f2.addRow(self.s_startup)
        f2.addRow(self.s_tray)
        f2.addRow(hint("الرد بالصوت يطلع من السماعات، فلو OBS يلتقط صوت الجهاز بيسمعه المشاهدين."))
        lay.addWidget(g2)

        g3 = QGroupBox("🤖 الذكاء الاصطناعي (اختياري)")
        f3 = QFormLayout(g3)
        self.s_ai = QCheckBox("لو ما فهم الأمر، يسأل الذكاء الاصطناعي يفهمه")
        self.s_ai.setChecked(bool(self.cfg.get("ai_enabled", False)))
        self.s_key = QLineEdit(self.cfg.get("ai_api_key", ""))
        self.s_key.setEchoMode(QLineEdit.Password)
        self.s_key.setPlaceholderText("مفتاح Anthropic API من console.anthropic.com")
        self.s_model = QLineEdit(self.cfg.get("ai_model", "claude-haiku-5-5"))
        f3.addRow(self.s_ai)
        f3.addRow("مفتاح API:", self.s_key)
        f3.addRow("الموديل:", self.s_model)
        f3.addRow(hint("يخليه يفهم الكلام الحر مثل «خل الشات يهدا شوي» = سلو مود. عليه تكلفة بسيطة لكل أمر."))
        lay.addWidget(g3)

        gu = QGroupBox("🔄 التحديثات والإعداد")
        fu = QHBoxLayout(gu)
        self.s_upd = QCheckBox("يتحقق من التحديثات لما يشتغل")
        self.s_upd.setChecked(bool(self.cfg.get("check_updates", True)))
        bu = QPushButton("تحقق الحين")
        bu.clicked.connect(lambda: self.check_updates(silent=False))
        bw = QPushButton("شغّل شرح البداية")
        bw.clicked.connect(self.run_wizard)
        bn = QPushButton("🎉 وش الجديد")
        bn.clicked.connect(lambda: (self.cfg.set("last_seen_version", "1.2.0"), self.show_whats_new()))
        bp = QPushButton("🐞 بلّغ عن مشكلة")
        bp.clicked.connect(self.report_problem)
        fu.addWidget(self.s_upd, 1)
        fu.addWidget(bu)
        fu.addWidget(bw)
        fu.addWidget(bn)
        fu.addWidget(bp)
        lay.addWidget(gu)

        br = QPushButton("↩️ رجّع الإعدادات الافتراضية")
        br.setObjectName("danger")
        br.clicked.connect(self.reset_settings)
        lay.addWidget(br)

        sv = QPushButton("💾 حفظ الإعدادات")
        sv.setObjectName("primary")
        sv.clicked.connect(self.save_settings)
        lay.addWidget(sv)
        lay.addStretch()
        return outer

    # اللي يخص المستخدم نفسه ما ينمسح: الاسم، الحسابات، الماكرو، العدادات، الأسماء، التذكيرات
    KEEP_ON_RESET = {"client_id", "assistant_name", "name_set", "wake_words", "mic_index",
                     "obs_host", "obs_port", "obs_password", "scene_aliases", "source_aliases",
                     "audio_aliases", "mic_input", "nicknames", "apps", "counters", "macros",
                     "reminders", "pause_migrated_121", "learned", "last_seen_version"}

    def reset_settings(self):
        box = QMessageBox(self)
        box.setLayoutDirection(Qt.RightToLeft)
        box.setWindowTitle("رجوع للإعدادات الافتراضية")
        box.setText("أرجّع كل الإعدادات مثل أول ما ثبّت البرنامج؟\n\n"
                    "ما ينمسح: اسم المساعد، حساب تويتش، بيانات OBS، الماكرو، العدادات، الأسماء والتذكيرات.\n"
                    "البرنامج بيعيد تشغيل نفسه بعدها.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("رجّعها")
        box.button(QMessageBox.No).setText("لا")
        if box.exec() != QMessageBox.Yes:
            return
        import copy
        from .config import DEFAULTS
        if self.cfg.get("start_with_windows"):
            try:
                set_start_with_windows(False)
            except Exception:
                pass
        for k, v in DEFAULTS.items():
            if k not in self.KEEP_ON_RESET:
                self.cfg.data[k] = copy.deepcopy(v)
        self.cfg.save()
        self.add_log("↩️ رجعت الإعدادات الافتراضية — أعيد التشغيل…", "ok")
        self.core.restart_self()

    def test_mic(self):
        from .mictest import MicTestDialog
        dlg = MicTestDialog(self, self.cfg, self.s_mic.currentData(), self.core.assistant_name)
        if dlg.exec() and dlg.recommended:
            i = min(range(self.s_pause.count()), key=lambda j: abs(self.s_pause.itemData(j) - dlg.recommended))
            self.s_pause.setCurrentIndex(i)
            self.cfg.set("mic_index", self.s_mic.currentData())
            self.cfg.set("pause_seconds", self.s_pause.currentData())
            self.core.listener.restart_mic()
            self.add_log("🎤 طبّقت إعداد المايك المقترح", "ok")

    def capture_key(self):
        from . import keys
        self.s_ptt.setText("…اضغط الزر الحين (كيبورد أو زر جانبي في الماوس)")
        run_bg(self.bridge, lambda: keys.wait_for_any_key(10), lambda k: self.s_ptt.setText(k or "f8"))

    def browse_browser(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر المتصفح", "", "Programs (*.exe)")
        if path:
            path = os.path.normpath(path)
            if self.s_browser.findData(path) < 0:
                self.s_browser.addItem(os.path.basename(path), path)
            self.s_browser.setCurrentIndex(self.s_browser.findData(path))

    def save_settings(self):
        d = self.cfg.data
        d["listen_mode"] = self.s_mode.currentData()
        d["wake_words"] = split_list(self.s_wake.text())
        d["browser_path"] = self.s_browser.currentData() or ""
        d["discord_mute_key"] = self.s_dmute.text().strip().lower()
        d["discord_deafen_key"] = self.s_ddeaf.text().strip().lower()
        d["nvidia_replay_key"] = self.s_nv.text().strip().lower() or "alt+f10"
        k7system.set_browser(d["browser_path"])
        new_name = self.s_name.text().strip()
        if new_name and new_name != self.core.assistant_name:
            self.set_assistant_name(new_name)
        d["name_set"] = True
        d["ptt_key"] = self.s_ptt.text().strip().lower() or "f8"
        d["language"] = self.s_lang.currentData()
        d["mic_index"] = self.s_mic.currentData()
        d["await_command_seconds"] = self.s_await.value()
        d["pause_seconds"] = self.s_pause.currentData()
        d["game_mode"] = self.s_game.isChecked()
        d["start_listening_on_launch"] = self.s_autolisten.isChecked()
        d["sounds"] = self.s_sounds.isChecked()
        d["say_listening"] = self.s_say.isChecked()
        d["check_updates"] = self.s_upd.isChecked()
        d["overlay"] = self.s_overlay.isChecked()
        d["overlay_pos"] = self.s_overlay_pos.currentData()
        d["tts"] = self.s_tts.isChecked()
        d["tts_rate"] = self.s_rate.value()
        d["minimize_to_tray"] = self.s_tray.isChecked()
        d["ai_enabled"] = self.s_ai.isChecked()
        d["ai_api_key"] = self.s_key.text().strip()
        d["ai_model"] = self.s_model.text().strip() or "claude-haiku-5-5"
        if d.get("start_with_windows") != self.s_startup.isChecked():
            try:
                set_start_with_windows(self.s_startup.isChecked())
            except Exception as e:
                self.add_log(f"ما قدرت أعدّل التشغيل مع ويندوز: {e}", "error")
        d["start_with_windows"] = self.s_startup.isChecked()
        self.cfg.save()
        self.core.listener.restart_mic()
        self.add_log("💾 انحفظت الإعدادات", "ok")


COMMAND_GUIDE = """
<div dir="rtl" style="line-height:1.7">
<h3 style="color:#c9b3ff">كيف تقول الأوامر</h3>
<p>ابدأ بـ <b>K7</b> (أو اضغط زر الكلام) وبعدها:</p>
<b>📺 تويتش</b><ul>
<li>اكتب في الشات <i>حياكم الله</i></li>
<li>غيّر العنوان إلى <i>سوالف وفعاليات</i></li>
<li>غيّر اللعبة إلى <i>ماينكرافت</i></li>
<li>سوّ كليب • حط ماركر <i>لحظة الفوز</i></li>
<li>تصويت <i>ماريو ولا سونيك</i> • تصويت <i>مين أقوى؟ ماريو، سونيك، لينك</i></li>
<li>توقّع <i>بفوز ولا بخسر</i></li>
<li>شغّل السلو مود <i>10</i> • طفّ السلو مود</li>
<li>وضع المتابعين فقط • وضع المشتركين • إيموت فقط (وقل «طف» للإطفاء)</li>
<li>تايم أوت <i>فلان</i> <i>10 دقايق</i> ⚠️ • بان <i>فلان</i> ⚠️ • فك البان عن <i>فلان</i></li>
<li>ريد على <i>فلان</i> ⚠️ • شاوت أوت <i>فلان</i> • إعلان <i>دقيقة</i> ⚠️</li>
<li>اقرأ آخر رسالة • اقرأ آخر <i>3</i> رسائل • وش يقول الشات</li></ul>
<b>🎬 OBS</b><ul>
<li>حوّل على <i>البرب</i> • أو قل اسم المشهد بس: <i>سوالف</i></li>
<li>اخفِ <i>الكاميرا</i> • أظهر <i>الكاميرا</i></li>
<li>اكتم المايك • فك الكتم • اكتم <i>الديسكورد</i></li>
<li>ابدأ التسجيل • وقّف التسجيل • احفظ الريبلاي</li></ul>
<b>🖥️ الكمبيوتر (أي برنامج في جهازك)</b><ul>
<li>افتح <i>ديسكورد</i> • افتح <i>ستيم</i> • افتح <i>روكيت ليق</i> • افتح <i>الحاسبة</i></li>
<li>سكّر <i>ديسكورد</i> • اقفل <i>كروم</i></li>
<li>افتح <i>التنزيلات</i> • افتح <i>سطح المكتب</i> • افتح <i>الصور</i></li>
<li>افتح <i>يوتيوب</i> • افتح موقع <i>تويتش</i> • افتح <i>github.com</i></li>
<li>ابحث عن <i>طريقة عمل الكبسة</i> • دوّر في يوتيوب <i>بندريتا</i></li>
<li>اكتب <i>السلام عليكم</i> (يكتبها مكان المؤشر) • اضغط <i>انتر</i> • انسخ • الصق • تراجع</li>
<li>صغّر النافذة • كبّر النافذة • بدّل النافذة • سطح المكتب • سكّر التاب • تاب جديد • تحديث</li>
<li>قفل الجهاز • طفي الجهاز ⚠️ • ريستارت ⚠️ • الغِ الطفي</li></ul>
<b>🎵 الميديا</b><ul>
<li>شغّل يوتيوب <i>بندريتا سوبر ماريو</i></li>
<li>شغّل سبوتيفاي <i>فيروز</i> • شغّل أغنية <i>…</i></li>
<li>علّ الصوت • وطّ الصوت <i>10</i> • اكتم صوت الجهاز</li>
<li>وقّف الأغنية • الأغنية التالية • الأغنية السابقة</li>
<li>افتح <i>ديسكورد</i> • سكرين شوت</li></ul>
<b>🔢 العدادات والمؤقت</b><ul>
<li>زِد <i>الموتات</i> • زِد <i>الموتات 3</i> • نقّص <i>الموتات</i> • صفّر <i>الموتات</i> • كم <i>الموتات</i></li>
<li>مؤقت <i>10 دقايق</i> • وقّف المؤقت</li></ul>
<b>⚡ الماكرو</b><ul><li>قل اسم الماكرو: <i>برب</i> • <i>رجعت</i></li></ul>
<p>⚠️ = يطلب تأكيد: قل <b>أكيد</b> أو <b>إلغاء</b>.<br>
أي أمر ثاني يعطيك كم ثانية تقدر تقول فيها <b>إلغاء</b>.</p>
</div>
"""


def run(argv):
    from .config import Config
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyleSheet(STYLE + _check_mark_qss())
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())
    cfg = Config()
    win = MainWindow(cfg, start_hidden="--minimized" in argv)
    win.refresh_status()
    return app.exec()
