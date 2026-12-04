"""طبقة شفافة فوق الشاشة: «ورني الأرقام» (رقم على كل شي ينضغط) و«الشبكة» (٩ مربعات)."""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget


class _ScreenLayer(QWidget):
    def __init__(self, screen, phys_rect):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.screen_ = screen
        g = screen.geometry()
        self.setGeometry(g)
        self.phys = phys_rect  # (left, top, right, bottom) بالبكسل الحقيقي
        pw = max(1, phys_rect[2] - phys_rect[0])
        self.scale = g.width() / pw  # بكسل حقيقي -> بكسل Qt
        self.labels = []  # [(num, (x, y, w, h))] حقيقي
        self.grid = None  # (x, y, w, h) حقيقي

    def to_local(self, x, y):
        return (x - self.phys[0]) * self.scale, (y - self.phys[1]) * self.scale

    def contains(self, x, y):
        return self.phys[0] <= x < self.phys[2] and self.phys[1] <= y < self.phys[3]

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.grid:
            gx, gy, gw, gh = self.grid
            x0, y0 = self.to_local(gx, gy)
            w, h = gw * self.scale, gh * self.scale
            p.fillRect(QRect(int(x0), int(y0), int(w), int(h)), QColor(20, 10, 40, 60))
            pen = QPen(QColor("#c4a7ff"))
            pen.setWidth(2)
            p.setPen(pen)
            for i in range(4):
                p.drawLine(int(x0 + w * i / 3), int(y0), int(x0 + w * i / 3), int(y0 + h))
                p.drawLine(int(x0), int(y0 + h * i / 3), int(x0 + w), int(y0 + h * i / 3))
            f = QFont("Segoe UI", max(10, min(40, int(min(w, h) / 9))))
            f.setBold(True)
            p.setFont(f)
            for r in range(3):
                for c in range(3):
                    num = r * 3 + c + 1
                    cell = QRect(int(x0 + w * c / 3), int(y0 + h * r / 3), int(w / 3), int(h / 3))
                    p.setPen(QColor(0, 0, 0, 200))
                    p.drawText(cell.translated(2, 2), Qt.AlignCenter, str(num))
                    p.setPen(QColor("#ffffff"))
                    p.drawText(cell, Qt.AlignCenter, str(num))
            # نقطة وسط المربع = مكان الضغط
            p.setBrush(QColor("#ff2d55"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(int(x0 + w / 2) - 4, int(y0 + h / 2) - 4, 8, 8)
        if self.labels:
            f = QFont("Segoe UI", 10)
            f.setBold(True)
            p.setFont(f)
            fm = p.fontMetrics()
            for num, (x, y, w, h) in self.labels:
                lx, ly = self.to_local(x, y)
                txt = str(num)
                tw = fm.horizontalAdvance(txt) + 8
                th = fm.height() + 2
                box = QRect(int(lx), int(ly), tw, th)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 214, 10, 235))
                p.drawRoundedRect(box, 4, 4)
                p.setPen(QColor("#111111"))
                p.drawText(box, Qt.AlignCenter, txt)
        p.end()


class Marks:
    """يدير الطبقة على كل الشاشات."""

    def __init__(self, monitors_fn):
        self.monitors_fn = monitors_fn  # voiceaccess.monitors_full
        self.layers = []

    def _build(self):
        self.hide()
        mons = {m[0]: m[1] for m in self.monitors_fn()}
        for scr in QGuiApplication.screens():
            phys = mons.get(scr.name())
            if phys is None:
                g = scr.geometry()
                dpr = scr.devicePixelRatio()
                phys = (int(g.x() * dpr), int(g.y() * dpr), int((g.x() + g.width()) * dpr),
                        int((g.y() + g.height()) * dpr))
            self.layers.append(_ScreenLayer(scr, phys))

    def show_numbers(self, items):
        """items: [(num, (x, y, w, h))]"""
        self._build()
        for layer in self.layers:
            layer.labels = [(n, r) for n, r in items if layer.contains(r[0] + r[2] // 2, r[1] + r[3] // 2)]
            if layer.labels:
                layer.show()
                layer.raise_()

    def show_grid(self, region):
        if not self.layers:
            self._build()
        cx, cy = region[0] + region[2] // 2, region[1] + region[3] // 2
        for layer in self.layers:
            layer.labels = []
            if layer.contains(cx, cy):
                layer.grid = region
                layer.show()
                layer.raise_()
                layer.update()
            else:
                layer.grid = None
                layer.hide()

    def hide(self):
        for layer in self.layers:
            layer.hide()
            layer.deleteLater()
        self.layers = []
