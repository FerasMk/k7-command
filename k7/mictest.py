"""«اختبار المايك»: يقيس الضجة وصوتك، ويقول لك وش المشكلة ويقترح سرعة الالتقاط."""
import array
import math
import threading
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

RATE = 16000
CHUNK = 512  # ~32ms
NOISE_SECS = 2.5
SPEECH_SECS = 5.0


def _rms(data):
    a = array.array("h", data)
    if not a:
        return 0.0
    return math.sqrt(sum(x * x for x in a) / len(a))


class MicTestDialog(QDialog):
    def __init__(self, parent, cfg, mic_index, name):
        super().__init__(parent)
        self.cfg = cfg
        self.mic_index = mic_index
        self.name = name
        self.recommended = None
        self.setWindowTitle("🎤 اختبار المايك")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(520, 300)
        lay = QVBoxLayout(self)
        self.step = QLabel("اضغط «ابدأ»، وبعدها سوّ اللي يقوله لك البرنامج.")
        self.step.setWordWrap(True)
        self.step.setStyleSheet("font-size:15px;font-weight:bold")
        lay.addWidget(self.step)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setMinimumHeight(22)
        lay.addWidget(self.bar)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        lay.addWidget(self.result, 1)
        row = QHBoxLayout()
        self.start_btn = QPushButton("▶️ ابدأ")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self.start)
        self.apply_btn = QPushButton("✅ طبّق الإعداد المقترح")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.accept)
        close = QPushButton("سكّر")
        close.clicked.connect(self.reject)
        row.addWidget(self.start_btn)
        row.addWidget(self.apply_btn)
        row.addStretch()
        row.addWidget(close)
        lay.addLayout(row)
        self._level = 0.0
        self._phase = ""
        self._done = None
        self._stop = threading.Event()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self.start_btn.setEnabled(False)
        self.apply_btn.setEnabled(False)
        self.result.setText("")
        self._done = None
        self._stop.clear()
        threading.Thread(target=self._run, daemon=True).start()
        self._timer.start(60)

    def _tick(self):
        # مقياس لوغاريتمي: الكلام العادي يوصل تقريباً للنص
        lvl = self._level
        pct = 0 if lvl <= 1 else min(100, int(math.log10(lvl) / math.log10(12000) * 100))
        self.bar.setValue(pct)
        if self._phase == "noise":
            self.step.setText("🤫 خلك ساكت ثانيتين… أقيس الضجة اللي حولك")
        elif self._phase == "speech":
            self.step.setText(f"🗣️ الحين قل بصوتك العادي: «{self.name}، افتح الحاسبة»")
        if self._done is not None:
            self._timer.stop()
            self._show(self._done)

    def _run(self):
        try:
            import pyaudio
        except Exception as e:
            self._done = {"error": f"مكتبة الصوت مو موجودة: {e}"}
            return
        pa = pyaudio.PyAudio()
        stream = None
        try:
            stream = pa.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True,
                             frames_per_buffer=CHUNK, input_device_index=self.mic_index)
            noise, speech = [], []
            for phase, secs, bucket in (("noise", NOISE_SECS, noise), ("speech", SPEECH_SECS, speech)):
                self._phase = phase
                end = time.time() + secs
                while time.time() < end and not self._stop.is_set():
                    r = _rms(stream.read(CHUNK, exception_on_overflow=False))
                    self._level = r
                    bucket.append(r)
            self._phase = ""
            self._done = self._analyse(noise, speech)
        except Exception as e:
            self._done = {"error": f"ما قدرت أفتح المايك: {e}"}
        finally:
            try:
                if stream is not None:
                    stream.stop_stream()
                    stream.close()
            except Exception:
                pass
            pa.terminate()

    @staticmethod
    def _analyse(noise, speech):
        noise_lvl = sorted(noise)[len(noise) // 2] if noise else 0.0  # الوسيط
        loud = sorted(speech, reverse=True)[:max(1, len(speech) // 4)]
        speech_lvl = sum(loud) / len(loud) if loud else 0.0
        snr = speech_lvl / max(noise_lvl, 1.0)
        # أطول سكتة بين أول كلمة وآخر كلمة (عشان نعرف وش سرعة الالتقاط المناسبة)
        thr = max(noise_lvl * 2.5, speech_lvl * 0.2)
        voiced = [i for i, r in enumerate(speech) if r > thr]
        longest = 0
        if len(voiced) > 1:
            run = 0
            for r in speech[voiced[0]:voiced[-1] + 1]:
                run = run + 1 if r <= thr else 0
                longest = max(longest, run)
        gap = longest * CHUNK / RATE
        return {"noise": noise_lvl, "speech": speech_lvl, "snr": snr, "gap": gap, "voiced": len(voiced)}

    def _show(self, r):
        self.start_btn.setEnabled(True)
        self.start_btn.setText("🔁 عيد الاختبار")
        self.bar.setValue(0)
        if "error" in r:
            self.step.setText("⚠️ صار خطأ")
            self.result.setText(r["error"])
            return
        lines = []
        good = True
        if r["voiced"] < 5 or r["speech"] < 150:
            good = False
            lines.append("🔇 <b>ما سمعت صوتك تقريباً.</b> تأكد إن المايك المختار هو اللي تتكلم فيه، "
                         "وإنه مو مكتوم، وارفع مستواه من إعدادات ويندوز (Sound ← Input ← Volume).")
        elif r["speech"] < 600:
            good = False
            lines.append("🔉 <b>صوت المايك واطي.</b> ارفع مستوى المايك من إعدادات ويندوز أو قرّبه من فمك.")
        if r["snr"] < 3 and r["voiced"] >= 5:
            good = False
            lines.append("📢 <b>فيه ضجة كثير حولك</b> (مروحة / مكيف / صوت لعبة). "
                         "استخدم زر الضغط والكلام (F8) أو فعّل كتم الضجة في برنامج المايك.")
        rec = 0.7
        if r["gap"] >= 0.5:
            rec = 1.0
        self.recommended = rec
        label = {0.7: "عادي", 1.0: "بطيء"}[rec]
        if good:
            lines.insert(0, "✅ <b>المايك ممتاز!</b> صوتك واضح والضجة قليلة.")
        lines.append(f"⏱️ تسكت بين كلامك تقريباً {r['gap']:.1f} ثانية، فأنصحك بسرعة الالتقاط: <b>{label}</b>.")
        lines.append(f"<span style='color:#888'>صوتك {int(r['speech'])} — الضجة {int(r['noise'])} — "
                     f"الفرق {r['snr']:.1f}×</span>")
        self.step.setText("خلص الاختبار")
        self.result.setText("<br><br>".join(lines))
        self.apply_btn.setEnabled(True)

    def reject(self):
        self._stop.set()
        super().reject()
