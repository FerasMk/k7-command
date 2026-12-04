"""Small always-on-top, click-through status pill (visible over games in borderless/windowed mode)."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

STATES = {
    # state: (color, default text, seconds to stay; 0 = until changed)
    "wake": ("#f5c542", "أسمعك…", 8),
    "ptt": ("#ff4d5e", "أسجّل…", 0),
    "working": ("#9147ff", "أنفّذ…", 6),
    "ok": ("#2ecc71", "تم ✓", 1.8),
    "error": ("#ff4d5e", "ما فهمت", 2.5),
    "pending": ("#4aa3ff", "قل «إلغاء» لو ما تبيه", 0),
}


class StatusOverlay(QWidget):
    def __init__(self, cfg):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput
                 | Qt.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.cfg = cfg
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.color = QColor("#9147ff")
        self.text = ""
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self.hide)
        self.font_ = QFont("Segoe UI", 11)
        self.font_.setBold(True)

    def show_state(self, state, text=""):
        if not self.cfg.get("overlay", True):
            self.hide()
            return
        if state == "idle":
            self.hide()
            return
        color, default, secs = STATES.get(state, STATES["working"])
        self.color = QColor(color)
        self.text = (text or default)[:60]
        width = max(150, min(520, 46 + 9 * len(self.text)))
        self.resize(width, 38)
        geo = QApplication.primaryScreen().geometry()
        pos = self.cfg.get("overlay_pos", "top")
        x = geo.x() + (geo.width() - width) // 2
        y = geo.y() + 14 if pos == "top" else geo.y() + geo.height() - 38 - 60
        self.move(x, y)
        self.show()
        self.raise_()
        self.update()
        self._hide.stop()
        if secs:
            self._hide.start(int(secs * 1000))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 15, 20, 225))
        p.drawRoundedRect(r, 18, 18)
        p.setBrush(self.color)
        p.drawEllipse(QRectF(r.right() - 28, r.center().y() - 7, 14, 14))
        p.setPen(QColor("white"))
        p.setFont(self.font_)
        p.drawText(r.adjusted(14, 0, -36, 0), Qt.AlignVCenter | Qt.AlignRight, self.text)
        p.end()
