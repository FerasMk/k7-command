"""First-run setup: name the assistant, pick how to talk to it, try a first command."""
from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .listener import list_microphones


class SetupWizard(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.cfg = win.cfg
        self.setWindowTitle("أهلاً في K7 COMMAND")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(560, 400)
        lay = QVBoxLayout(self)
        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)

        # 1) ترحيب
        self.pages.addWidget(self._page(
            "👋 أهلاً!",
            "K7 COMMAND يخليك تتحكم في جهازك بصوتك: تفتح البرامج والألعاب، تسكّرها، تنقلها بين الشاشات، "
            "تتحكم بالصوت والمتصفح والديسكورد، وتضبط بثك في تويتش وOBS.\n\n"
            "خلنا نجهّزه في دقيقة."))

        # 2) الاسم
        p2 = self._page("🗣️ وش تبي تسمّي المساعد؟",
                        "هذا الاسم اللي بتناديه فيه قبل أي أمر. اختر اسم ما تقوله كثير في كلامك العادي.")
        self.name = QLineEdit(self.cfg.get("assistant_name", "كي سفن"))
        self.name.setPlaceholderText("مثال: كي سفن، شهاب، جارفس")
        p2.layout().insertWidget(2, self.name)
        self.pages.addWidget(p2)

        # 3) طريقة الكلام
        p3 = self._page("🎙️ كيف تكلّمه؟", "تقدر تناديه بالاسم، أو تضغط زر وأنت تتكلم (أسرع وأدق).")
        self.mode = QComboBox()
        for key, label in (("both", "الاثنين: الاسم + زر الكلام (الأفضل)"), ("wake", "الاسم بس"),
                           ("ptt", "زر الكلام بس")):
            self.mode.addItem(label, key)
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.cfg.get("listen_mode", "both"))))
        self.key = QLineEdit(self.cfg.get("ptt_key", "f8"))
        capture = QPushButton("🎯 سجّل زر")
        capture.clicked.connect(self._capture)
        kr = QHBoxLayout()
        kr.addWidget(self.key, 1)
        kr.addWidget(capture)
        self.mic = QComboBox()
        self.mic.addItem("المايك الافتراضي في ويندوز", None)
        seen = set()
        for i, n in list_microphones():
            if n not in seen:
                seen.add(n)
                self.mic.addItem(n, i)
        self.mic.setCurrentIndex(max(0, self.mic.findData(self.cfg.get("mic_index"))))
        for w in (QLabel("طريقة الاستماع:"), self.mode, QLabel("زر الكلام (كيبورد أو زر الماوس الجانبي):"),
                  kr, QLabel("المايك:"), self.mic):
            if isinstance(w, QHBoxLayout):
                p3.layout().insertLayout(p3.layout().count() - 1, w)
            else:
                p3.layout().insertWidget(p3.layout().count() - 1, w)
        self.pages.addWidget(p3)

        # 4) جرّب
        p4 = self._page("✅ جرّب أول أمر", "")
        self.try_text = p4.findChild(QLabel, "body")
        self.heard = QLabel("…أنتظر صوتك")
        self.heard.setStyleSheet("font-size: 13pt; color: #c9b3ff; padding: 10px;")
        self.heard.setWordWrap(True)
        p4.layout().insertWidget(2, self.heard)
        self.pages.addWidget(p4)

        nav = QHBoxLayout()
        self.back = QPushButton("رجوع")
        self.next = QPushButton("التالي")
        self.next.setObjectName("primary")
        self.back.clicked.connect(lambda: self._go(-1))
        self.next.clicked.connect(lambda: self._go(1))
        nav.addWidget(self.back)
        nav.addStretch()
        nav.addWidget(self.next)
        lay.addLayout(nav)
        self._go(0)
        win.bridge.log_sig.connect(self._on_log)

    def _page(self, title, body):
        w = QWidget()
        v = QVBoxLayout(w)
        t = QLabel(title)
        t.setStyleSheet("font-size: 18pt; font-weight: 800; color: white;")
        b = QLabel(body)
        b.setObjectName("body")
        b.setWordWrap(True)
        b.setStyleSheet("font-size: 11.5pt; color: #cfcfdc;")
        v.addWidget(t)
        v.addWidget(b)
        v.addStretch()
        return w

    def _capture(self):
        from . import keys
        from .ui import run_bg
        self.key.setText("…اضغط الزر الحين")
        run_bg(self.win.bridge, lambda: keys.wait_for_any_key(10), lambda k: self.key.setText(k or "f8"))

    def _save(self):
        d = self.cfg.data
        d["listen_mode"] = self.mode.currentData()
        d["ptt_key"] = self.key.text().strip().lower() or "f8"
        d["mic_index"] = self.mic.currentData()
        self.cfg.save()
        self.win.set_assistant_name(self.name.text().strip() or "كي سفن")
        self.win.core.listener.restart_mic()

    def _go(self, step):
        i = self.pages.currentIndex() + step
        if i >= self.pages.count():
            self.cfg.set("name_set", True)
            self.accept()
            return
        if self.pages.currentIndex() == 2 and step > 0:
            self._save()
        self.pages.setCurrentIndex(max(0, i))
        i = self.pages.currentIndex()
        self.back.setEnabled(i > 0)
        self.next.setText("خلصنا 🎉" if i == self.pages.count() - 1 else "التالي")
        if i == self.pages.count() - 1:
            n = self.cfg.get("assistant_name", "كي سفن")
            key = (self.cfg.get("ptt_key") or "f8").upper()
            self.try_text.setText(f"قل: «{n}، افتح الحاسبة»\nأو اضغط {key} وأنت تقول: «افتح الحاسبة»\n\n"
                                  f"بعدها جرّب: «{n}، قفلها».")

    @Slot(str, str)
    def _on_log(self, text, level):
        if self.pages.currentIndex() == self.pages.count() - 1 and level in ("heard", "ok", "error", "warn"):
            self.heard.setText(text)
