"""Microphone listener: wake word mode + push-to-talk, using Google speech recognition."""
import http.client
import json
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

try:
    import speech_recognition as sr
except ImportError:  # pragma: no cover
    sr = None

from . import keys


def list_microphones():
    if sr is None:
        return []
    try:
        return list(enumerate(sr.Microphone.list_microphone_names()))
    except Exception:
        return []


class Listener(threading.Thread):
    def __init__(self, cfg, on_text, on_status, on_error, on_ptt=None, on_unclear=None):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.on_text = on_text
        self.on_status = on_status
        self.on_error = on_error
        self.on_ptt = on_ptt or (lambda down: None)
        self.on_unclear = on_unclear or (lambda: None)
        self.active = threading.Event()
        self._quit = threading.Event()
        self._restart = threading.Event()
        # عامل واحد: النتائج ترجع بنفس ترتيب الكلام (الاسم قبل الأمر)، والاتصال واحد أصلاً
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._ptt_down = False
        self._ptt_touched = False
        self._hooks = []
        self._last_net_error = 0.0
        self._conn = None
        self._conn_lock = threading.Lock()
        self.last_latency = 0.0
        self._raw_mode = None  # None = ما ندري بعد، True = الصوت الخام شغال، False = نستخدم FLAC
        self._raw_fail = 0

    # ---------------------------------------------------------------- control
    def set_active(self, on: bool):
        if on:
            self.active.set()
        else:
            self.active.clear()
        self.on_status("listening" if on else "paused")

    def restart_mic(self):
        self._restart.set()
        self.install_ptt_hook()

    def quit(self):
        self._quit.set()
        self.active.set()

    def install_ptt_hook(self):
        """Push-to-talk without a keyboard hook: a small thread polls the key state (game/anti-cheat safe)."""
        if getattr(self, "_ptt_thread", None) is None:
            self._ptt_thread = threading.Thread(target=self._ptt_poll, daemon=True)
            self._ptt_thread.start()

    def _ptt_poll(self):
        while not self._quit.is_set():
            vk = keys.vk_of(self.cfg.get("ptt_key") or "")
            enabled = vk and self.cfg.get("listen_mode") != "wake"
            down = bool(enabled and keys.is_down(vk))
            if down and not self._ptt_down:
                self._down(None)
            elif not down and self._ptt_down:
                self._up(None)
            time.sleep(0.02)

    def _down(self, _e):
        if not self._ptt_down:
            self._ptt_down = True
            self._ptt_touched = True
            self.on_ptt(True)

    def _up(self, _e):
        if self._ptt_down:
            self._ptt_down = False
            self.on_ptt(False)

    # ---------------------------------------------------------------- main loop
    def run(self):
        if sr is None:
            self.on_error("مكتبة SpeechRecognition مو مثبتة — شغّل البرنامج من ملف START.bat")
            return
        self.install_ptt_hook()
        while not self._quit.is_set():
            self.active.wait()
            if self._quit.is_set():
                break
            try:
                self._session()
            except Exception as e:
                self.on_error(f"مشكلة في المايك: {e}")
                self.on_status("mic_error")
                time.sleep(3)

    def _session(self):
        rec = sr.Recognizer()
        rec.dynamic_energy_threshold = True
        pause = float(self.cfg.get("pause_seconds", 0.7) or 0.7)
        rec.pause_threshold = max(0.25, min(1.2, pause))
        rec.non_speaking_duration = min(0.4, rec.pause_threshold)
        mic = sr.Microphone(device_index=self.cfg.get("mic_index"))
        self._restart.clear()
        with mic as source:
            self.on_status("calibrating")
            rec.adjust_for_ambient_noise(source, duration=0.8)
            # حد الصوت يتكيّف مع الضجة، بس ما نخليه يرتفع لدرجة إن آخر الكلمة الهادية تنحسب سكوت
            base = max(rec.energy_threshold, 60)
            self.on_status("listening")
            while self.active.is_set() and not self._quit.is_set() and not self._restart.is_set():
                mode = self.cfg.get("listen_mode", "both")
                if mode in ("ptt", "both") and self._ptt_down:
                    self._ptt_touched = False
                    audio = self._record_ptt(source, b"")
                    self._submit(rec, audio, True)
                    continue
                if mode == "ptt":
                    # نقرأ ونرمي الصوت عشان البفر ما يمتلي
                    source.stream.read(source.CHUNK)
                    continue
                self._ptt_touched = False
                rec.energy_threshold = min(max(rec.energy_threshold, base * 0.8), base * 2.5)
                try:
                    audio = rec.listen(source, timeout=1, phrase_time_limit=10)
                except sr.WaitTimeoutError:
                    continue
                if self._ptt_touched and mode == "both":
                    # ضغط الزر وهو يتكلم: نكمل التسجيل لين يفك الزر
                    audio = self._record_ptt(source, audio.frame_data) if self._ptt_down else audio
                    self._ptt_touched = False
                    self._submit(rec, audio, True)
                    continue
                secs = len(audio.frame_data) / float(audio.sample_rate * audio.sample_width)
                if secs < 0.35:
                    continue
                self._submit(rec, audio, False)
        self.on_status("paused" if not self.active.is_set() else "listening")

    def _record_ptt(self, source, prefix: bytes):
        frames = [prefix] if prefix else []
        start = time.time()
        while self._ptt_down and time.time() - start < 30:
            frames.append(source.stream.read(source.CHUNK))
        # ذيل صغير بعد فك الزر عشان آخر كلمة ما تنقص
        for _ in range(int(source.SAMPLE_RATE / source.CHUNK * 0.15)):
            frames.append(source.stream.read(source.CHUNK))
        return sr.AudioData(b"".join(frames), source.SAMPLE_RATE, source.SAMPLE_WIDTH)

    def _submit(self, rec, audio, ptt):
        self._pool.submit(self._recognize, rec, audio, ptt)

    _GOOGLE_KEY = "AIzaSyBOti4mM-6x9WDnZIjIeyEU21OpBXqWBgw"  # المفتاح العام اللي تستخدمه مكتبة SpeechRecognition

    def _post_google(self, path, data, ctype):
        """POST over one kept-alive HTTPS connection (saves the handshake on every phrase)."""
        with self._conn_lock:
            for attempt in range(2):
                try:
                    if self._conn is None:
                        self._conn = http.client.HTTPSConnection("www.google.com", timeout=8)
                    self._conn.request("POST", path, body=data, headers={"Content-Type": ctype,
                                                                         "Connection": "keep-alive"})
                    resp = self._conn.getresponse()
                    body = resp.read().decode("utf-8", errors="ignore")
                    return resp.status, body
                except Exception:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                    if attempt == 1:
                        raise

    def _google_https(self, audio, lang):
        """Same free Google service the library uses, over HTTPS, sending raw audio (no FLAC step)."""
        path = ("/speech-api/v2/recognize?client=chromium&lang=" + urllib.parse.quote(lang)
                + "&key=" + self._GOOGLE_KEY + "&pFilter=0")
        if self._raw_mode is not False:
            raw = audio.get_raw_data(convert_rate=16000, convert_width=2)
            status, body = self._post_google(path, raw, "audio/l16; rate=16000")
            text = self._parse_google(body) if status < 400 else None
            if text:
                self._raw_mode = True  # الطريقة السريعة شغالة
                return text
            if self._raw_mode is True:
                return None  # شغالة من قبل — هذا بس صوت ما فيه كلام
        # الطريقة القديمة (FLAC) — ولو نجحت والسريعة ما نجحت، نثبت عليها
        flac = audio.get_flac_data(convert_rate=16000, convert_width=2)
        status, body = self._post_google(path, flac, "audio/x-flac; rate=16000")
        text = self._parse_google(body)
        if text and self._raw_mode is None:
            self._raw_fail += 1
            if self._raw_fail >= 2:
                self._raw_mode = False
        return text

    @staticmethod
    def _parse_google(body):
        best = None
        for line in body.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            for result in data.get("result", []):
                alts = result.get("alternative") or []
                if alts and alts[0].get("transcript"):
                    best = alts[0]["transcript"]
                    break
            if best:
                break
        return best

    def _net_error(self, msg):
        now = time.time()
        if now - self._last_net_error > 30:  # لا نغرق السجل بنفس الخطأ
            self._last_net_error = now
            self.on_error(msg)

    def _recognize(self, rec, audio, ptt):
        lang = self.cfg.get("language") or "ar-SA"
        text = None
        t0 = time.time()
        try:
            text = self._google_https(audio, lang)
        except Exception as e_https:
            try:
                text = rec.recognize_google(audio, language=lang)
            except sr.UnknownValueError:
                text = None
            except Exception:
                self._net_error(f"خدمة التعرف على الصوت ما ردّت — تأكد من النت ({e_https})")
                return
        if not text:
            if ptt:
                self.on_error("ما سمعتك زين، عيد الأمر")
            else:
                self.on_unclear()
            return
        self.last_latency = time.time() - t0
        self.on_text(text, ptt)
