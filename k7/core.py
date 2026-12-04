"""The brain: wake word, confirmation/cancel, executing actions, macros, counters, timer."""
import collections
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import system
from .ai import AIIntent
from .config import overlays_dir
from .listener import Listener
from .obs import OBSController
from .parser import DANGEROUS, Action, Parser, action_from_step, describe
from .system import Sounds, Speaker
from .textnorm import best_match, norm, norm_map, username_score
from .twitch import ChatReader, TwitchClient

CANCEL_WORDS = {"الغ", "الغي", "الغاء", "كنسل", "cancel", "لا", "لاء", "لالا", "stop", "وقف", "خلاص", "بلاش", "no"}
CONFIRM_WORDS = {"اكيد", "ايه", "ايوه", "ايوا", "اي", "نعم", "yes", "yeah", "yep", "تمام", "نفذ", "اوكي", "ok",
                 "okay", "sure", "يب", "يس", "اكد", "confirm"}
CANCEL_WORDS = {norm(w) for w in CANCEL_WORDS}
CONFIRM_WORDS = {norm(w) for w in CONFIRM_WORDS}
WAKE_EXTRA = re.compile(r"(?:^|\s)(?:يا\s+)?(?:(?:k|ok|key|kay|ki|kia|كي|كيه|كيا|كاي|قي|كه|كيي)\s?(?:7|سفن|سيفن|seven)"
                        r"|كيسفن|كيسيفن|k7)(?=\s|$)")
WAKE_LEADING = re.compile(r"^(?:7|سفن|سيفن|seven)(?=\s)")


NO_HISTORY = {"va_numbers", "va_grid", "va_click", "mouse", "scroll", "sys_status", "ping", "video", "dictation",
              "cmd_mode", "monitors_off", "recycle_empty", "recycle_open", "find_file", "rename", "close_others",
              "sequence", "undo", "close_last", "error", "wait", "say", "read_chat", "counter_get", "close_folder",
              "close_procs", "close_tab_browser", "reopen_tabs"}
OPEN_KINDS = {"open_any", "open_app", "game", "website", "youtube", "spotify", "search_google", "search_youtube"}


class Pending:
    def __init__(self, action, mode, seconds):
        self.action = action
        self.mode = mode  # "countdown" | "confirm"
        self.seconds = seconds
        self.deadline = time.time() + seconds
        self.done = threading.Event()


class Core:
    def __init__(self, cfg, ui):
        """ui must provide: log(text, level), status(), show_pending(p), hide_pending(),
        timer_text(str), counters_changed()."""
        self.cfg = cfg
        self.ui = ui
        self.twitch = TwitchClient(cfg)
        self.chat = ChatReader(self.twitch)
        self.obs = OBSController(cfg)
        self.parser = Parser(cfg, self.obs.cache)
        self.ai = AIIntent(cfg, lambda: self.obs.cache)
        self.sounds = Sounds(cfg)
        self.speaker = Speaker(cfg)
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.listener = Listener(cfg, self.on_heard, self._on_listen_status, self._on_listen_error, self._on_ptt,
                                 self._on_unclear)
        self.listen_state = "off"
        self.await_until = 0.0
        # التحكم الكامل بالصوت
        self.va_mode = None        # "numbers" / "grid"
        self.va_items = {}
        self.va_stack = []         # مربعات الشبكة (عشان «ارجع»)
        self.va_until = 0.0
        self.cmd_mode_until = 0.0  # «وضع الأوامر»: بدون ما تعيد الاسم
        self.dictation = False     # «وضع الكتابة»
        self._dict_typed = []
        self.pending = None
        self._pending_lock = threading.Lock()
        self._timer_stop = threading.Event()
        self._timer_thread = None
        self.history = collections.deque(maxlen=30)  # الأوامر اللي تنفذت (للتراجع)
        self._rem_lock = threading.Lock()
        self._partial = ""

    # ================================================================ lifecycle
    def start(self):
        system.set_browser(self.cfg.get("browser_path", ""))
        threading.Thread(target=self._reminder_loop, daemon=True).start()
        self.speaker.start()
        self.chat.start()
        self.listener.start()
        self.pool.submit(self._startup)
        if self.cfg.get("start_listening_on_launch", True):
            self.set_listening(True)

    def _startup(self):
        try:
            count = system.build_app_index()
            games = system.build_games_index()
            self.ui.log(f"🖥️ لقيت {count} برنامج و{games} لعبة في جهازك تقدر تفتحها بالصوت", "info")
        except Exception as e:
            self.ui.log(f"ما قدرت أقرأ قائمة البرامج: {e}", "warn")
        login = self.twitch.check()
        if login:
            self.ui.log(f"✅ متصل بتويتش: {login}", "ok")
        self.ui.status()
        if self.cfg.get("obs_auto_connect", True):
            try:
                self.obs.connect()
                self.parser.obs_cache = self.obs.cache
                self.ui.log("✅ متصل بـ OBS", "ok")
            except Exception as e:
                self.ui.log(f"OBS: {e}", "warn")
        self.ui.status()

    def restart_self(self):
        """Start a fresh copy; the new copy closes this one (see main.py)."""
        import subprocess
        import sys
        main = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))
        exe = sys.executable
        if getattr(sys, "frozen", False):
            subprocess.Popen([exe])
        else:
            subprocess.Popen([exe, main], cwd=os.path.dirname(main))

    def shutdown(self):
        self.listener.quit()
        self.chat.stop()
        self._timer_stop.set()
        self.obs.disconnect()

    def set_listening(self, on):
        self.listener.set_active(on)

    def connect_obs(self):
        self.obs.connect()
        self.parser.obs_cache = self.obs.cache
        return self.obs.cache

    def _ov(self, state, text=""):
        fn = getattr(self.ui, "overlay", None)
        if fn:
            try:
                fn(state, text)
            except Exception:
                pass

    # ================================================================ listener callbacks
    def _on_listen_status(self, state):
        self.listen_state = state
        self.ui.status()

    def _on_listen_error(self, msg):
        self.ui.log(msg, "error")

    def _on_unclear(self):
        """Speech after the wake word that Google couldn't make out."""
        if time.time() < self.await_until:
            self.await_until = time.time() + float(self.cfg.get("await_command_seconds", 8))
            self.ui.log("🤔 ما سمعتك زين، عيد الأمر", "warn")
            self._ov("error", "ما سمعتك زين، عيد")

    def _on_ptt(self, down):
        self._ov("ptt" if down else "working", "" if down else "أفهم…")
        if down:
            self.sounds.play("wake")
        self.listen_state = "ptt" if down else ("listening" if self.listener.active.is_set() else "paused")
        self.ui.status()

    K7_NAMES = {"كي سفن", "كيه سفن", "كاي سفن", "كي 7", "كيه 7", "k7", "k 7", "كيسفن"}

    @property
    def assistant_name(self):
        return (self.cfg.get("assistant_name") or "كي سفن").strip()

    def _is_k7_name(self):
        return norm(self.assistant_name) in {norm(x) for x in self.K7_NAMES}

    def _wake_words(self):
        words = [self.assistant_name] + list(self.cfg.get("wake_words") or [])
        return [norm(w) for w in words if norm(w)]

    def find_wake(self, text):
        """Returns (found, command_text_after_wake)."""
        n, idx = norm_map(text)
        best = None
        for w in self._wake_words():
            m = re.search(r"(?:^|\s)(?:يا\s+)?" + re.escape(w) + r"(?=\s|$)", n)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), m.end())
        m = WAKE_EXTRA.search(n) if self._is_k7_name() else None
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), m.end())
        if not best and self._is_k7_name():
            m = WAKE_LEADING.match(n)  # Google أحياناً يكتب «7» بس
            if m:
                best = (m.start(), m.end())
        if not best:
            return False, ""
        if best[0] > 0 and self._game_mode_now():
            # وضع اللعب: الاسم لازم يكون أول الكلام، عشان سوالفك مع ربعك ما تتنفذ أوامر
            return False, ""
        end = best[1]
        rest = text[idx[end]:] if end < len(idx) else ""
        return True, rest.strip(" ،,.:!-")

    _fs_cache = (0.0, False)

    def _game_mode_now(self):
        if not self.cfg.get("game_mode", True):
            return False
        t, val = self._fs_cache
        if time.time() - t > 1.5:
            val = system.foreground_is_fullscreen()
            self._fs_cache = (time.time(), val)
        return val

    ECHO = {"اسمعك", "اسمعك قل الامر", "قل الامر", "اسمعك قول الامر"}

    def on_heard(self, text, ptt):
        """Only speech that follows the wake word (or push-to-talk) is logged and handled."""
        n = norm(text)
        if n in self.ECHO:  # صوت البرنامج نفسه رجع للمايك
            return
        found, after = self.find_wake(text)
        if self.pending is not None:
            words = set((norm(after) if found else n).split())
            if words & CANCEL_WORDS:
                self.ui.log(f"🎙️ {text}", "heard")
                self.resolve_pending(False, "بأمرك")
                return
            if self.pending.mode == "confirm" and (words & CONFIRM_WORDS):
                self.ui.log(f"🎙️ {text}", "heard")
                self.resolve_pending(True)
                return
        if self.dictation:
            self._dictate(after if found else text)
            return
        free = (self.va_mode and time.time() < self.va_until) or time.time() < self.cmd_mode_until
        if ptt:
            command = after if found else text
        elif free and not found:
            command = text
        elif found:
            command = after
            if not command:
                self.await_until = time.time() + float(self.cfg.get("await_command_seconds", 6))
                self.sounds.play("wake")
                self._ov("wake", f"{self.assistant_name}: أسمعك…")
                if self.cfg.get("say_listening", False):
                    self.speaker.say("أسمعك")
                self.ui.log("👂 أسمعك… قل الأمر", "info")
                return
        elif time.time() < self.await_until:
            command = text
        else:
            self._partial = ""
            return  # كلام عادي — ما نسجله ولا ننفذه
        # كمّل أمر انقطع قبل («افتح» … «الحاسبة»)
        partial = getattr(self, "_partial", "")
        self._partial = ""
        if partial and not ptt and command and not found:
            command = f"{partial} {command}"
        elif partial and found and command:
            pass
        cut = self._incomplete(command)
        if cut is not None and not ptt:
            self._partial = cut
            self.await_until = time.time() + float(self.cfg.get("await_command_seconds", 8))
            self._ov("wake", f"{cut}… كمّل")
            self.ui.log(f"👂 «{cut}»… كمّل الأمر", "info")
            return
        self.await_until = 0
        lat = getattr(self.listener, "last_latency", 0) or 0
        self.ui.log(f"🎙️ {command}" + (f"   ⏱️ {lat:.1f}ث" if lat else ""), "heard")
        self.handle_command(command)

    def _incomplete(self, command):
        """If the phrase got cut («افتح» or «افتح الح»), returns the usable start to wait on."""
        from .parser import COMMAND_VERBS
        words = norm(command).split()
        if not words:
            return None
        raw = command.split()
        last = words[-1]
        # آخر كلمة مقطوعة: «ال» + حرف أو حرفين
        if len(words) >= 2 and last.startswith("ال") and len(last) <= 4 and words[0] in COMMAND_VERBS:
            if len(words) == 2:
                return " ".join(raw[:-1]) if len(raw) == len(words) else words[0]
        # «خلي صوت المقطع …» والرقم ما وصل
        if re.fullmatch(r"(?:(?:خل|خلي|حط|حطي)\s+)?صوت\s+(?:ال)?(?:مقطع|فيديو|فديو|بث|ستريم)(?:\s+(?:علي|ع|الي))?",
                        norm(command)):
            return command.strip()
        if len(words) == 1 and words[0] in COMMAND_VERBS:
            try:
                a = self.parser.parse(command)
            except Exception:
                a = None
            if a is None or a.kind == "error":
                return command.strip()
        return None

    # ================================================================ commands
    def handle_command(self, command):
        self.pool.submit(self._handle_command, command)

    def _learned(self, command):
        """A phrase the user taught («علّمني») -> the command it stands for."""
        learned = self.cfg.get("learned") or {}
        if not learned:
            return None
        key = norm(command)
        for phrase, target in learned.items():
            if norm(phrase) == key:
                return target
        from .textnorm import similarity
        best, best_s = None, 0.0
        for phrase, target in learned.items():
            sc = similarity(key, phrase)
            if sc > best_s:
                best, best_s = target, sc
        return best if best_s >= 0.9 else None

    def _not_understood(self, command):
        from .voiceaccess import spoken_number
        offer = getattr(self.ui, "offer_teach", None)
        if spoken_number(command) is not None:
            return  # رقم لحاله (للأرقام أو الشبكة) — ما يحتاج «علّمني»
        if offer and command and len(command) <= 80:
            offer(command)

    def _exec_va(self, k, p):
        from . import voiceaccess as va
        if k == "va_numbers":
            self._va_hide()
            items = va.clickables()
            if not items:
                raise ValueError("ما لقيت أشياء تنضغط في النافذة هذي — جرّب «الشبكة»")
            items.sort(key=lambda it: (it[1] // 12, it[0]))
            self.va_items = {i + 1: it[:4] for i, it in enumerate(items)}
            self.va_mode = "numbers"
            self.va_until = time.time() + 90
            self.ui.marks_numbers([(num, r) for num, r in self.va_items.items()])
            return f"{len(items)} رقم — قل الرقم (أو «دبل كليك ٥»، «خلاص»)"
        if k == "va_grid":
            self._va_hide()
            _dev, mon, _work = va.active_monitor()
            region = (mon[0], mon[1], mon[2] - mon[0], mon[3] - mon[1])
            self.va_stack = [region]
            self.va_mode = "grid"
            self.va_until = time.time() + 90
            self.ui.marks_grid(region)
            return "قل رقم المربع، وبعدها «اضغط» أو «دبل كليك» أو «كليك يمين»"
        if k == "va_click":
            if p.get("name"):
                return "ضغطت على " + va.click_by_name(p["name"], button=p.get("button", "left"),
                                                    double=p.get("double", False))
            va.click(button=p.get("button", "left"), double=p.get("double", False))
            return None
        if k == "mouse":
            if p["op"] == "move":
                va.move_by(p.get("dx", 0), p.get("dy", 0))
            elif p["op"] == "down":
                va.mouse_down()
                return "ماسك — حرّك الماوس وقل «افلت»"
            elif p["op"] == "up":
                va.mouse_up()
            return None
        if k == "scroll":
            va.scroll(p["clicks"])
            return None
        if k == "arrange":
            win = system.find_window(p["name"])
            if not win:
                raise ValueError(f"ما لقيت نافذة مفتوحة لـ«{p['name']}»")
            va.arrange(win[0], p["where"])
            return win[1][:50]
        if k == "close_others":
            closed = va.close_all_except(p.get("keep") or [])
            return ("سكّرت: " + "، ".join(closed)) if closed else "ما فيه شي أسكّره"
        if k == "recycle_empty":
            va.empty_recycle_bin()
            return "السلة فاضية"
        if k == "recycle_open":
            va.open_recycle_bin()
            return None
        if k == "latest_download":
            return va.latest_download()
        if k == "find_file":
            found = va.find_file(p["name"])
            return found or "ما لقيته بالضبط — فتحت لك بحث ويندوز"
        if k == "rename":
            va.rename_selected(p["name"])
            return None
        if k == "monitors_off":
            threading.Thread(target=va.monitors_off, daemon=True).start()
            return "حرّك الماوس عشان ترجع"
        if k == "sys_status":
            st = va.system_status()
            msg = f"المعالج {st['cpu']}٪، والرام {st['ram_pct']}٪ ({st['ram_used']:.1f} من {st['ram_total']:.0f} جيجا)"
            if st.get("top"):
                msg += f"، وأكثر شي ياكل رام: {st['top'][0]} ({st['top'][1]:.1f} جيجا)"
            self.speaker.say(msg)
            return msg
        if k == "ping":
            ms = va.ping_ms()
            verdict = "ممتاز" if ms < 40 else "زين" if ms < 80 else "متوسط" if ms < 150 else "بطيء"
            msg = f"البنق تقريباً {ms} ملي ثانية — {verdict}"
            self.speaker.say(msg)
            return msg
        if k == "video":
            return va.video_control(p["op"], p.get("value"))
        if k == "dictation":
            self.dictation = True
            self._dict_typed = []
            self._ov("wake", "⌨️ وضع الكتابة — قل «وقّف الكتابة» لما تخلص")
            return "أي شي تقوله ينكتب. قل «نقطة»، «فاصلة»، «سطر جديد»، «امسح»، «أرسل»، و«وقّف الكتابة» لما تخلص"
        if k == "cmd_mode":
            self.cmd_mode_until = time.time() + 300
            self._ov("wake", "🎙️ وضع الأوامر — قل الأوامر بدون الاسم")
            return "قل الأوامر بدون ما تناديني، ولما تخلص قل «خلاص» (يطلع لحاله بعد ٥ دقايق سكوت)"
        return None

    # ---------------------------------------------------------------- full voice control
    def _va_hide(self):
        self.va_mode = None
        self.va_items = {}
        self.va_stack = []
        hide = getattr(self.ui, "marks_hide", None)
        if hide:
            hide()

    def _va_command(self, command):
        """أوامر الأرقام والشبكة لما تكون ظاهرة. يرجّع True لو استخدمها."""
        from . import voiceaccess as va
        n = norm(command)
        if re.fullmatch(r"(?:خلاص|الغ|الغي|سكر|سكرها|اخف|اخفي|اخفها|طلع|cancel|close)(?:\s+(?:ال)?(?:ارقام|شبكه))?|"
                        r"(?:اخف|سكر)\s+(?:ال)?(?:ارقام|شبكه)", n):
            self._va_hide()
            self.ui.log("🔢 سكّرت", "info")
            return True
        how = "left"
        double = False
        m = re.match(r"^(دبل كليك|كليك مرتين|اضغط مرتين|كليك يمين|اضغط يمين|كليك|اضغط|انقر|دوس|حرك الماوس|حط الماوس|"
                     r"ودي الماوس)(?:\s+(?:علي|ع|هنا|في))?\s*(.*)$", n)
        rest = n
        if m:
            verb = m.group(1)
            rest = m.group(2).strip()
            double = verb in ("دبل كليك", "كليك مرتين", "اضغط مرتين")
            how = "right" if verb in ("كليك يمين", "اضغط يمين") else ("move" if "ماوس" in verb else "left")
        num = va.spoken_number(rest) if rest else None
        if self.va_mode == "numbers":
            if num is None or num not in self.va_items:
                return False
            x, y, w, h = self.va_items[num]
            self._va_hide()
            if how == "move":
                va.move_to(x + w // 2, y + h // 2)
            else:
                va.click(x + w // 2, y + h // 2, button=how, double=double)
            self.ui.log(f"🔢 {'دبل كليك' if double else 'كليك يمين' if how == 'right' else 'ضغطت'} على {num}", "ok")
            self.sounds.play("ok")
            return True
        if self.va_mode == "grid":
            x, y, w, h = self.va_stack[-1]
            if rest in ("ارجع", "رجع", "ورا") or n in ("ارجع", "رجع"):
                if len(self.va_stack) > 1:
                    self.va_stack.pop()
                self.ui.marks_grid(self.va_stack[-1])
                self.va_until = time.time() + 90
                return True
            if num is not None and 1 <= num <= 9 and not (m and not rest):
                r, c = (num - 1) // 3, (num - 1) % 3
                cw, ch = w / 3, h / 3
                region = (int(x + c * cw), int(y + r * ch), max(1, int(cw)), max(1, int(ch)))
                self.va_stack.append(region)
                self.va_until = time.time() + 90
                if m and how != "move":  # «اضغط ٥» = ادخل المربع واضغط وسطه على طول
                    self._va_hide()
                    va.click(region[0] + region[2] // 2, region[1] + region[3] // 2, button=how, double=double)
                    self.ui.log(f"🎯 ضغطت في المربع {num}", "ok")
                    return True
                self.ui.marks_grid(region)
                va.move_to(region[0] + region[2] // 2, region[1] + region[3] // 2)
                return True
            if m and not rest:
                cx, cy = x + w // 2, y + h // 2
                self._va_hide()
                if how == "move":
                    va.move_to(cx, cy)
                else:
                    va.click(cx, cy, button=how, double=double)
                self.ui.log("🎯 تم", "ok")
                self.sounds.play("ok")
                return True
        return False

    _PUNCT = {"نقطه": ".", "فاصله": "،", "فاصله منقوطه": "؛", "علامه استفهام": "؟", "علامه تعجب": "!",
              "نقطتين": ":", "قوس": "(", "سكر القوس": ")", "شرطه": "-"}

    def _dictate(self, text):
        from . import voiceaccess as va
        n = norm(text)
        if re.fullmatch(r"(?:وقف|اوقف|خلاص|انهي|سكر|طلع من|اطلع من)\s*(?:وضع\s+)?(?:ال)?(?:كتابه|املاء)?|خلاص|بس", n):
            self.dictation = False
            self._dict_typed = []
            self.ui.log("⌨️ طلعت من وضع الكتابة", "ok")
            self._ov("ok", "طلعت من وضع الكتابة")
            return
        try:
            if n in ("امسح اخر كلمه", "امسح الكلمه", "احذف اخر كلمه"):
                system.press("ctrl+backspace")
            elif n in ("امسح", "امسح الجمله", "امسح اللي كتبته", "احذف الجمله", "تراجع"):
                last = self._dict_typed.pop() if self._dict_typed else ""
                for _ in range(len(last)):
                    system.press("backspace")
            elif n in ("سطر جديد", "سطر", "انزل سطر"):
                system.press("shift+enter")
            elif n in ("ارسل", "ارسلها", "انتر", "ارسل الرساله"):
                system.press("enter")
                self._dict_typed = []
            else:
                out = []
                words = text.split()
                i = 0
                while i < len(words):
                    two = norm(" ".join(words[i:i + 2])) if i + 1 < len(words) else ""
                    one = norm(words[i])
                    if two in self._PUNCT:
                        out.append(self._PUNCT[two])
                        i += 2
                        continue
                    if one in self._PUNCT:
                        out.append(self._PUNCT[one])
                    else:
                        out.append((" " if out and out[-1] not in ("\n",) else "") + words[i])
                    i += 1
                chunk = "".join(out).replace(" .", ".").replace(" ،", "،").replace(" ؟", "؟").replace(" !", "!")
                if self._dict_typed:
                    chunk = " " + chunk
                system.type_text(chunk)
                self._dict_typed.append(chunk)
            self.ui.log(f"⌨️ {text}", "heard")
        except Exception as e:
            self.ui.log(f"❌ ما قدرت أكتب: {e}", "error")

    def _handle_command(self, command):
        if self.va_mode and time.time() < self.va_until:
            try:
                if self._va_command(command):
                    return
            except Exception as e:
                self.ui.log(f"❌ {e}", "error")
                return
        elif self.va_mode:
            self._va_hide()
        if time.time() < self.cmd_mode_until:
            if re.fullmatch(r"(?:خلاص|بس|اطلع من وضع (?:ال)?اوامر|وقف وضع (?:ال)?اوامر|سكر وضع (?:ال)?اوامر)", norm(command)):
                self.cmd_mode_until = 0
                self.ui.log("🎙️ طلعت من وضع الأوامر — نادني بالاسم مثل العادة", "ok")
                self._ov("ok", "طلعت من وضع الأوامر")
                return
            self.cmd_mode_until = time.time() + 300
        taught = self._learned(command)
        if taught:
            self.ui.log(f"📚 «{command}» = «{taught}»", "info")
            command = taught
        self._ov("working", command)
        from .parser import split_commands, NO_SPLIT_KINDS
        parts = split_commands(command)
        if len(parts) > 1:
            first = self.parser.parse(parts[0])
            if first is not None and first.kind not in NO_SPLIT_KINDS:
                acts = [first] + [self.parser.parse(p) for p in parts[1:]]
                if all(a is not None and a.kind != "error" for a in acts):
                    seq = Action("sequence", {"actions": acts},
                                 label=" ← ".join(a.label for a in acts),
                                 dangerous=any(a.dangerous for a in acts))
                    self.dispatch(seq)
                    return
        try:
            action = self.parser.parse(command)
            if action is None and self.ai.enabled:
                self.ui.log("🤖 أحاول أفهم الأمر بالذكاء الاصطناعي…", "info")
                action = self.ai.parse(command)
        except Exception as e:
            self.ui.log(str(e), "error")
            action = None
        if action is None and time.time() < self.cmd_mode_until:
            self.ui.log(f"💬 «{command}» (مو أمر)", "info")
            return
        if action is None:
            self.ui.log(f"🤔 ما فهمت الأمر: «{command}»", "warn")
            self.sounds.play("error")
            self._ov("error", f"ما فهمت: {command}")
            if not taught:
                self._not_understood(command)
            return
        self.dispatch(action)
        if action.kind == "error" and not taught:
            self._not_understood(command)

    def dispatch(self, action: Action):
        if action.kind == "error":
            self.ui.log(f"⚠️ {action.params.get('message')}", "warn")
            self.sounds.play("error")
            self._ov("error", action.params.get("message", ""))
            return
        group = action.group
        if group and not self.cfg.enabled(group):
            self.ui.log(f"🚫 الأمر «{action.label}» مطفي من صفحة الأوامر", "warn")
            self.sounds.play("error")
            return
        if action.kind == "macro":
            mac = self._find_macro(action.params.get("name"))
            if not mac:
                self.ui.log(f"ما لقيت ماكرو باسم {action.params.get('name')}", "error")
                return
            action.dangerous = any(s.get("kind") in DANGEROUS for s in mac.get("steps") or [])
        try:
            self._prepare(action)
        except Exception as e:
            self.ui.log(f"❌ {e}", "error")
            self.sounds.play("error")
            return
        if action.dangerous:
            self._set_pending(Pending(action, "confirm", int(self.cfg.get("confirm_seconds", 8))))
            self.sounds.play("pending")
            self.ui.log(f"❓ متأكد؟ «{action.label}» — قل «أكيد» أو «إلغاء»", "info")
            return
        window = int(self.cfg.get("cancel_window_seconds", 3) or 0)
        if window > 0:
            self._set_pending(Pending(action, "countdown", window))
            self.sounds.play("pending")
        else:
            self.execute(action)

    def _set_pending(self, p):
        with self._pending_lock:
            if self.pending is not None:
                self.pending.done.set()
            self.pending = p
        self.ui.show_pending(p)
        self._ov("pending", ("متأكد؟ " if p.mode == "confirm" else "") + p.action.label)
        threading.Thread(target=self._pending_watch, args=(p,), daemon=True).start()

    def _pending_watch(self, p):
        while not p.done.is_set():
            if time.time() >= p.deadline:
                if p.mode == "countdown":
                    self.resolve_pending(True, pending=p)
                else:
                    self.resolve_pending(False, "انتهى الوقت وما أكدت، ما نفّذت", pending=p)
                return
            time.sleep(0.05)

    def resolve_pending(self, accept, reason="", pending=None):
        with self._pending_lock:
            p = self.pending
            if p is None or (pending is not None and p is not pending):
                return
            self.pending = None
            p.done.set()
        self.ui.hide_pending()
        if accept:
            self.pool.submit(self.execute, p.action)
        else:
            self.sounds.play("cancel")
            self._ov("error", "انلغى ✋")
            self.ui.log(f"✋ انلغى: {p.action.label}" + (f" ({reason})" if reason else ""), "warn")

    # ================================================================ resolution
    def _find_macro(self, name):
        for m in self.cfg.get("macros") or []:
            if m.get("name") == name:
                return m
        return None

    def resolve_user(self, spoken):
        spoken = (spoken or "").strip().lstrip("@")
        candidates = [spoken]
        n = norm(spoken)
        for pre in ("لل", "ل", "ع", "ب"):
            if n.startswith(pre) and len(n) > len(pre) + 2:
                candidates.append(n[len(pre):])
        nick = self.cfg.get("nicknames") or {}
        opts = {login: [alias] for alias, login in nick.items()}
        for c in candidates:
            real, _ = best_match(c, opts, 0.78)
            if real:
                return real
        compact = re.sub(r"\s+", "", spoken.lower())
        if re.fullmatch(r"[a-z0-9_]{3,25}", compact):
            if compact in self.chat.chatters:
                return compact
        best, best_s = None, 0.0
        for login, display in list(self.chat.chatters.items()):
            for c in candidates:
                s = max(username_score(c, login), username_score(c, display))
                if s > best_s:
                    best, best_s = login, s
        if best and best_s >= 0.62:
            return best
        if re.fullmatch(r"[a-z0-9_]{3,25}", compact):
            return compact
        raise ValueError(f"ما عرفت مين «{spoken}» — أضف اسمه في صفحة الأسماء (المنطوق ← اسم الحساب)")

    def _prepare(self, action):
        if action.kind in ("timeout", "ban", "unban", "raid", "shoutout"):
            login = self.resolve_user(action.params.get("user", ""))
            user = self.twitch.get_user(login)
            action.params["_user_id"] = user["id"]
            action.params["user"] = user.get("display_name") or login
            action.label = describe(action.kind, {k: v for k, v in action.params.items() if not k.startswith("_")})
            if action.kind in ("timeout",):
                secs = int(action.params.get("seconds", 600))
                action.label = f"تايم أوت لـ {action.params['user']} — {self._fmt_secs(secs)}"

    @staticmethod
    def _fmt_secs(s):
        s = int(s)
        if s % 3600 == 0 and s >= 3600:
            return f"{s // 3600} ساعة"
        if s % 60 == 0 and s >= 60:
            return f"{s // 60} دقيقة"
        return f"{s} ثانية"

    def _resolve_obs(self, target, options_fn, threshold=0.6):
        if not target:
            return target
        real, _ = self.parser.match_in(target, options_fn(), threshold)
        return real or target

    # ================================================================ execution
    def execute(self, action: Action, quiet=False):
        try:
            result = self._exec(action)
            if action.kind not in NO_HISTORY:
                self.history.append(action)
            if not quiet:
                self.sounds.play("ok")
                self._ov("ok", f"✓ {action.label}")
            self.ui.log(f"✅ {action.label}" + (f" — {result}" if result else ""), "ok")
            return True
        except Exception as e:
            if not quiet:
                self.sounds.play("error")
                self._ov("error", f"✗ {e}")
            self.ui.log(f"❌ {action.label}: {e}", "error")
            return False

    def _exec(self, a: Action):
        p, k, tw = a.params, a.kind, self.twitch
        if k == "chat":
            tw.send_chat(p["message"])
        elif k == "title":
            tw.set_title(p["title"])
        elif k == "category":
            return "صارت: " + tw.set_category(p["name"])
        elif k == "clip":
            url = tw.create_clip()
            return url
        elif k == "marker":
            tw.create_marker(p.get("description", ""))
        elif k in ("poll", "prediction"):
            choices = [c.strip() for c in re.split(r"[,،]", str(p.get("choices", ""))) if c.strip()]
            if len(choices) < 2:
                raise ValueError("يحتاج خيارين على الأقل")
            if k == "poll":
                tw.create_poll(p.get("title", "تصويت"), choices, self.cfg.get("poll_seconds", 120))
            else:
                tw.create_prediction(p.get("title", "توقّع"), choices, self.cfg.get("prediction_seconds", 120))
        elif k == "slow":
            if p.get("on", True):
                tw.chat_settings(slow_mode=True, slow_mode_wait_time=int(p.get("seconds", 30)))
            else:
                tw.chat_settings(slow_mode=False)
        elif k == "followers":
            if p.get("on", True):
                tw.chat_settings(follower_mode=True, follower_mode_duration=int(p.get("minutes", 0) or 0))
            else:
                tw.chat_settings(follower_mode=False)
        elif k == "subs":
            tw.chat_settings(subscriber_mode=bool(p.get("on", True)))
        elif k == "emotes":
            tw.chat_settings(emote_mode=bool(p.get("on", True)))
        elif k in ("timeout", "ban", "unban", "raid", "shoutout"):
            if "_user_id" not in p:
                self._prepare(a)
            uid = p["_user_id"]
            if k == "timeout":
                tw.ban(uid, int(p.get("seconds", self.cfg.get("timeout_seconds", 600))))
            elif k == "ban":
                tw.ban(uid)
            elif k == "unban":
                tw.unban(uid)
            elif k == "raid":
                tw.raid(uid)
            else:
                tw.shoutout(uid)
        elif k == "ad":
            tw.commercial(int(p.get("seconds", 60)))
        elif k == "read_chat":
            msgs = list(self.chat.messages)[-int(p.get("count", 1)):]
            if not msgs:
                self.speaker.say("ما فيه رسائل جديدة")
                return "ما فيه رسائل"
            for m in msgs:
                self.speaker.say(f"{m['name']} يقول: {m['text']}")
            return " | ".join(f"{m['name']}: {m['text']}" for m in msgs)
        elif k == "scene":
            scene = self._resolve_obs(p.get("target", ""), self.parser.scene_options)
            try:
                p["_prev"] = self.obs.current_scene()
            except Exception:
                pass
            self.obs.set_scene(scene)
            return scene
        elif k in ("hide", "show"):
            src = self._resolve_obs(p.get("target", ""), self.parser.source_options, 0.65)
            self.obs.set_source_visible(src, k == "show")
            return src
        elif k in ("mute", "unmute"):
            target = p.get("target", "")
            if target:
                target = self._resolve_obs(target, self.parser.audio_options)
            return self.obs.set_mute(target, k == "mute")
        elif k.startswith("record_"):
            self.obs.record(k.split("_", 1)[1])
        elif k == "replay":
            self.obs.save_replay()
        elif k == "youtube":
            system.play_youtube(p["query"])
        elif k == "spotify":
            system.play_spotify(p["query"])
        elif k == "volume_up":
            system.volume_up(p.get("steps", 5))
        elif k == "volume_down":
            system.volume_down(p.get("steps", 5))
        elif k == "volume_mute":
            system.volume_mute()
        elif k == "volume_set":
            from . import audio_apps
            return audio_apps.set_master(p["percent"])
        elif k.startswith("media_"):
            system.media(k.split("_", 1)[1])
        elif k == "open_app":
            self._launch_tracked(a, lambda: system.open_app((self.cfg.get("apps") or {}).get(p["name"], "")))
        elif k == "screenshot":
            return system.screenshot()
        elif k.startswith("counter_"):
            return self._counter(k, p)
        elif k == "timer_start":
            self.start_timer(int(p["seconds"]))
        elif k == "timer_stop":
            self.stop_timer()
        elif k == "open_any":
            if p.get("type") == "app":
                self._launch_tracked(a, lambda: system.launch_game(p.get("name", ""), p["target"])
                                     if system.blizzard_code(p.get("name", "")) else system.launch(p["target"]))
            else:
                system.launch(p["target"])
            return p.get("target", "")
        elif k == "undo":
            return self._undo_last(None)
        elif k == "close_last":
            return self._undo_last(OPEN_KINDS)
        elif k == "close_folder":
            system.close_folder(p["path"])
            for h in self.history:
                if h.kind == "open_any" and h.params.get("target") == p["path"]:
                    h.params["_undone"] = True
        elif k == "close_procs":
            procs = p.get("_procs") or []
            return system.kill_procs(procs) if procs else system.close_app(p.get("name", ""))
        elif k == "close_tab_browser":
            system.close_browser_tab()
        elif k == "tab_index":
            return system.tab_by_index(p["index"], p.get("mode", "close"), p.get("browser") or None)
        elif k == "close_tabs":
            p["_count"] = system.close_tabs(p["title"])
            return f"سكّرت {p['_count']} صفحة"
        elif k == "app_volume":
            from . import audio_apps
            return audio_apps.change(p["name"], delta=p.get("delta"), absolute=p.get("absolute"),
                                     mute=p.get("mute"))
        elif k == "discord":
            key = self.cfg.get("discord_mute_key" if p["kind"] == "mute" else "discord_deafen_key", "")
            return system.discord_toggle(p["kind"], key)
        elif k == "nvidia_replay":
            if self.obs.connected:
                try:
                    self.obs.save_replay()
                    return "OBS"
                except Exception:
                    pass
            system.nvidia_replay(self.cfg.get("nvidia_replay_key", "alt+f10"))
            return "NVIDIA (Alt+F10)"
        elif k == "reminder":
            return self._add_reminder(p)
        elif k == "reminders_list":
            items = self.cfg.get("reminders") or []
            if not items:
                self.speaker.say("ما عندك تذكيرات")
                return "ما فيه تذكيرات"
            txt = " | ".join(f"{time.strftime('%H:%M', time.localtime(r['due']))} {r['text']}" for r in items)
            self.speaker.say(f"عندك {len(items)} تذكير")
            return txt
        elif k == "reminders_clear":
            n = len(self.cfg.get("reminders") or [])
            self.cfg.set("reminders", [])
            return f"مسحت {n}"
        elif k == "time_now":
            t = time.localtime()
            h = t.tm_hour % 12 or 12
            part = "الصبح" if t.tm_hour < 12 else ("الظهر" if t.tm_hour < 15 else ("العصر" if t.tm_hour < 18 else "بالليل"))
            msg = f"الساعة {h}:{t.tm_min:02d} {part}"
            self.speaker.say(msg)
            return msg
        elif k == "date_now":
            days = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
            months = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر",
                      "أكتوبر", "نوفمبر", "ديسمبر"]
            t = time.localtime()
            msg = f"اليوم {days[t.tm_wday]} {t.tm_mday} {months[t.tm_mon - 1]} {t.tm_year}"
            self.speaker.say(msg)
            return msg
        elif k == "sequence":
            done = 0
            for sub in p["actions"]:
                if sub.group and not self.cfg.enabled(sub.group):
                    self.ui.log(f"   ↳ 🚫 «{sub.label}» مطفي", "warn")
                    continue
                try:
                    self._prepare(sub)
                    res = self._exec(sub)
                    if sub.kind not in NO_HISTORY:
                        self.history.append(sub)
                    done += 1
                    self.ui.log(f"   ↳ ✅ {sub.label}" + (f" — {res}" if res else ""), "ok")
                except Exception as e:
                    self.ui.log(f"   ↳ ❌ {sub.label}: {e}", "error")
                time.sleep(0.7)
            return f"{done} من {len(p['actions'])}"
        elif k == "restart_self":
            self.restart_self()
            return ""
        elif k == "game":
            system.launch_game(p.get("name", ""), p["target"])
            return p.get("platform", "")
        elif k == "window_app":
            return system.window_op(p["name"], p["op"])
        elif k in ("va_numbers", "va_grid", "va_click", "mouse", "scroll", "arrange", "close_others",
                   "recycle_empty", "recycle_open", "latest_download", "find_file", "rename", "monitors_off",
                   "sys_status", "ping", "video", "dictation", "cmd_mode"):
            return self._exec_va(k, p)
        elif k == "move_window":
            if p.get("_hwnd"):
                hwnd = p["_hwnd"]
            elif p.get("name"):
                found = system.find_window(p["name"])
                if not found:
                    raise ValueError(f"ما لقيت نافذة مفتوحة لـ«{p['name']}»")
                hwnd = found[0]
            else:
                import ctypes
                hwnd = ctypes.windll.user32.GetForegroundWindow()
            frm, to = system.move_window_to_monitor(hwnd, p["index"])
            p["_hwnd"], p["_from"] = hwnd, frm
            return f"من الشاشة {frm} إلى {to}"
        elif k == "reopen_tabs":
            count = p.get("count", 1)
            if count == "auto":
                count = next((h.params.get("_count", 1) for h in reversed(self.history)
                              if h.kind == "close_tabs" and h.params.get("_count")), 1)
            system.reopen_tabs(count)
            return f"{count} صفحة"
        elif k == "website":
            system.open_url(p["url"])
        elif k == "close_app":
            return system.close_app(p["name"])
        elif k == "search_google":
            system.google_search(p["query"])
        elif k == "search_youtube":
            system.youtube_search(p["query"])
        elif k == "type_text":
            system.type_text(p["text"])
        elif k == "press_key":
            system.press(p["keys"])
        elif k == "window":
            system.window_action(p["action"])
        elif k == "power":
            system.power(p["action"], p.get("delay"))
            if p.get("delay") and p["action"] != "abort":
                return f"بعد {self._fmt_secs(p['delay'])} — قل «{self.assistant_name} ألغ الطفي» لو غيّرت رأيك"
        elif k == "say":
            self.speaker.say(p.get("text", ""))
        elif k == "wait":
            time.sleep(max(0.0, float(p.get("seconds", 1))))
        elif k == "macro":
            return self._run_macro(p["name"])
        else:
            raise ValueError(f"أمر غير معروف: {k}")
        return ""

    # ================================================================ undo
    def _launch_tracked(self, a, launch):
        """Launch an app and remember which new processes it started (so we can close it later)."""
        try:
            before = set(system.running_processes())
        except Exception:
            before = None
        launch()

        def track():
            time.sleep(4)
            try:
                after = set(system.running_processes())
                if before is not None:
                    a.params["_procs"] = sorted(after - before)
            except Exception:
                pass
        threading.Thread(target=track, daemon=True).start()

    def _undo_for(self, a):
        k, p = a.kind, a.params
        A = Action
        if k == "open_any":
            if p.get("type") == "folder":
                return A("close_folder", {"path": p["target"], "name": p.get("name", "")})
            if p.get("type") == "app":
                return A("close_procs", {"name": p.get("name", ""), "_procs": p.get("_procs")})
            return A("close_tab_browser", {})
        if k == "open_app":
            return A("close_procs", {"name": p.get("name", ""), "_procs": p.get("_procs")})
        if k == "game":
            return A("close_procs", {"name": p.get("name", "")})  # يسكّرها بالاسم / عنوان النافذة
        if k == "window_app" and p.get("op") == "minimize":
            return A("window_app", {"name": p["name"], "op": "focus"})
        if k == "move_window" and p.get("_hwnd") and p.get("_from"):
            return A("move_window", {"name": p.get("name", ""), "index": p["_from"], "_hwnd": p["_hwnd"]})
        if k == "close_tabs" and p.get("_count"):
            return A("reopen_tabs", {"count": p["_count"]})
        if k == "tab_index" and p.get("mode") == "close":
            return A("reopen_tabs", {"count": 1})
        if k == "window" and p.get("action") == "close_tab":
            return A("reopen_tabs", {"count": 1})
        if k in ("website", "youtube", "search_google", "search_youtube"):
            return A("close_tab_browser", {})
        pairs = {"mute": "unmute", "unmute": "mute", "hide": "show", "show": "hide",
                 "record_start": "record_stop", "record_stop": "record_start", "record_toggle": "record_toggle",
                 "volume_up": "volume_down", "volume_down": "volume_up", "volume_mute": "volume_mute",
                 "media_pause": "media_pause", "media_next": "media_prev", "media_prev": "media_next",
                 "counter_inc": "counter_dec", "counter_dec": "counter_inc"}
        if k in pairs:
            return A(pairs[k], {kk: v for kk, v in p.items() if not kk.startswith("_")})
        if k == "scene" and p.get("_prev"):
            return A("scene", {"target": p["_prev"]})
        if k == "timer_start":
            return A("timer_stop", {})
        if k in ("slow", "followers", "subs", "emotes"):
            return A(k, {"on": not p.get("on", True)})
        if k in ("ban", "timeout") and p.get("_user_id"):
            return A("unban", {"user": p.get("user", ""), "_user_id": p["_user_id"]})
        if k == "type_text":
            return A("press_key", {"keys": "ctrl+z"})
        if k == "power" and p.get("action") in ("shutdown", "restart"):
            return A("power", {"action": "abort"})
        if k == "window":
            back = {"new_tab": ("window", {"action": "close_tab"}),
                    "close_tab": ("press_key", {"keys": "ctrl+shift+t"}),
                    "fullscreen": ("window", {"action": "fullscreen"}),
                    "maximize": ("press_key", {"keys": "windows+down"}),
                    "switch": ("window", {"action": "switch"})}.get(p.get("action"))
            if back:
                return A(back[0], back[1])
        return None

    def _undo_last(self, kinds):
        for a in reversed(self.history):
            if a.params.get("_undone"):
                continue
            if kinds and a.kind not in kinds:
                continue
            undo = self._undo_for(a)
            if undo is None:
                if kinds:
                    continue
                raise ValueError(f"آخر أمر («{a.label}») ما أقدر أتراجع عنه")
            self._exec(undo)
            a.params["_undone"] = True
            return f"تراجعت عن «{a.label}» ← {undo.label}"
        raise ValueError("ما لقيت شي فتحته قبل عشان أسكّره" if kinds else "ما فيه أمر أتراجع عنه")

    # ================================================================ reminders
    def _add_reminder(self, p):
        now = time.time()
        if "hour" in p:
            lt = time.localtime(now)
            h, mnt = int(p["hour"]), int(p.get("minute", 0))
            cands = []
            for hh in {h % 24, (h % 12) + 12}:  # «الساعة 5» = أقرب 5 جاية (الصبح أو المسا)
                due = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mnt, 0, 0, 0, -1))
                if due <= now:
                    due += 86400
                cands.append(due)
            due = min(cands)
        else:
            due = now + int(p["seconds"])
        with self._rem_lock:
            items = list(self.cfg.get("reminders") or [])
            items.append({"due": due, "text": p.get("text", "تذكير")})
            self.cfg.set("reminders", items)
        return "الساعة " + time.strftime("%H:%M", time.localtime(due))

    def _reminder_loop(self):
        while True:
            time.sleep(1)
            with self._rem_lock:
                items = list(self.cfg.get("reminders") or [])
                now = time.time()
                due = [r for r in items if r.get("due", 0) <= now]
                if due:
                    self.cfg.set("reminders", [r for r in items if r.get("due", 0) > now])
            if not due:
                continue
            for r in due:
                late = now - r["due"]
                self.sounds.play("timer")
                self.speaker.say(f"تذكير: {r['text']}")
                self._ov("pending", f"⏰ {r['text']}")
                self.ui.log(f"⏰ تذكير: {r['text']}" + ("  (فات وقته والبرنامج مقفل)" if late > 120 else ""), "info")

    def _run_macro(self, name):
        mac = self._find_macro(name)
        if not mac:
            raise ValueError("الماكرو مو موجود")
        ok = fail = 0
        for step in mac.get("steps") or []:
            act = action_from_step(step)
            if act.group and act.group != "macro" and not self.cfg.enabled(act.group):
                self.ui.log(f"   ↳ تخطيت «{act.label}» (الأمر مطفي)", "warn")
                continue
            try:
                self._prepare(act)
                self._exec(act)
                ok += 1
                if act.kind != "wait":
                    self.ui.log(f"   ↳ ✅ {act.label}", "ok")
            except Exception as e:
                fail += 1
                self.ui.log(f"   ↳ ❌ {act.label}: {e}", "error")
        return f"{ok} خطوة تمت" + (f"، {fail} فشلت" if fail else "")

    # ================================================================ counters
    def _counter(self, kind, p):
        counters = self.cfg.get("counters") or {}
        name = p["name"]
        if name not in counters:
            counters[name] = {"aliases": [], "value": 0, "obs_source": "", "format": name + ": {value}"}
        c = counters[name]
        if kind == "counter_inc":
            c["value"] = int(c.get("value", 0)) + int(p.get("amount", 1))
        elif kind == "counter_dec":
            c["value"] = max(0, int(c.get("value", 0)) - int(p.get("amount", 1)))
        elif kind == "counter_reset":
            c["value"] = 0
        self.cfg.set("counters", counters)
        self.render_counter(name)
        self.ui.counters_changed()
        if kind == "counter_get":
            self.speaker.say(f"{name}: {c['value']}")
        return f"{name} = {c['value']}"

    def render_counter(self, name):
        c = (self.cfg.get("counters") or {}).get(name)
        if not c:
            return
        try:
            text = (c.get("format") or (name + ": {value}")).replace("{value}", str(c.get("value", 0)))
        except Exception:
            text = f"{name}: {c.get('value', 0)}"
        safe = re.sub(r'[\\/:*?"<>|]+', "_", name)
        with open(os.path.join(overlays_dir(), f"counter_{safe}.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        if c.get("obs_source") and self.obs.connected:
            try:
                self.obs.set_text(c["obs_source"], text)
            except Exception as e:
                self.ui.log(f"ما قدرت أحدث نص العداد في OBS: {e}", "warn")

    # ================================================================ timer
    def start_timer(self, seconds):
        self.stop_timer()
        self._timer_stop = threading.Event()
        stop = self._timer_stop
        self._timer_thread = threading.Thread(target=self._timer_loop, args=(seconds, stop), daemon=True)
        self._timer_thread.start()

    def stop_timer(self):
        self._timer_stop.set()
        self._write_timer("")

    def _write_timer(self, text):
        with open(os.path.join(overlays_dir(), "timer.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        self.ui.timer_text(text)
        src = self.cfg.get("timer_obs_source")
        if src and self.obs.connected:
            try:
                self.obs.set_text(src, text)
            except Exception:
                pass

    def _timer_loop(self, seconds, stop):
        end = time.time() + seconds
        while not stop.is_set():
            left = int(round(end - time.time()))
            if left <= 0:
                break
            h, rem = divmod(left, 3600)
            m, s = divmod(rem, 60)
            self._write_timer(f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}")
            stop.wait(1.0)
        if stop.is_set():
            return
        self._write_timer("00:00")
        self.sounds.play("timer")
        self.speaker.say("خلص الوقت")
        self.ui.log("⏰ خلص المؤقت", "ok")
        msg = self.cfg.get("timer_end_chat")
        if msg and self.twitch.logged_in and self.cfg.enabled("chat"):
            try:
                self.twitch.send_chat(msg)
            except Exception as e:
                self.ui.log(f"ما قدرت أرسل رسالة نهاية المؤقت: {e}", "warn")
