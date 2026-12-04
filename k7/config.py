"""Settings storage for K7 COMMAND (saved as JSON in %APPDATA%/K7Command)."""
import copy
import json
import os
import sys
import threading

APP_NAME = "K7 COMMAND"
APP_VERSION = "1.2.4"

# مستودع GitHub اللي فيه الإصدارات (Releases) — البرنامج يتحقق منه للتحديثات
UPDATE_REPO = "FerasMk/k7-command"

# ضع هنا الـ Client ID حق تطبيقك في Twitch Developers قبل توزيع البرنامج،
# عشان الستريمرات ما يحتاجون يسجلون تطبيق بأنفسهم.
DEFAULT_CLIENT_ID = "mp51qvkjrcp3u8u99js8t7rofq39oc"  # تطبيق K7 COMMAND العام (Public) — مو سر


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    path = os.path.join(base, "K7Command")
    os.makedirs(path, exist_ok=True)
    return path


def overlays_dir() -> str:
    path = os.path.join(data_dir(), "overlays")
    os.makedirs(path, exist_ok=True)
    return path


CONFIG_PATH = os.path.join(data_dir(), "config.json")
TOKENS_PATH = os.path.join(data_dir(), "tokens.json")

# كل الأوامر اللي يقدر الستريمر يشغلها أو يطفيها
COMMAND_GROUPS = {
    "chat": "الكتابة في الشات",
    "title": "تغيير العنوان",
    "category": "تغيير اللعبة / التصنيف",
    "clip": "كليب",
    "marker": "ماركر (علامة)",
    "poll": "تصويت",
    "prediction": "توقّع",
    "chat_modes": "سلو مود / متابعين / مشتركين / إيموت",
    "moderation": "تايم أوت / بان",
    "raid": "رِيد",
    "ad": "إعلان",
    "shoutout": "شاوت أوت",
    "read_chat": "قراءة رسائل الشات بصوت",
    "scene": "تبديل مشاهد OBS",
    "source": "إخفاء / إظهار سورس",
    "audio": "كتم / فك كتم المايك والأصوات",
    "record": "التسجيل",
    "replay": "حفظ الريبلاي",
    "youtube": "تشغيل يوتيوب",
    "spotify": "تشغيل سبوتيفاي",
    "volume": "صوت الجهاز",
    "media": "تحكم الميديا (إيقاف / التالي)",
    "open_app": "فتح البرامج والمواقع والمجلدات",
    "pc_close": "تسكير البرامج",
    "web_search": "البحث في قوقل ويوتيوب",
    "keyboard": "الكتابة والأزرار",
    "windows": "التحكم بالنوافذ والتابات",
    "power": "قفل / طفي / ريستارت الجهاز",
    "screenshot": "سكرين شوت",
    "counter": "العدادات",
    "timer": "المؤقت",
    "macro": "الماكرو",
}

DEFAULTS = {
    "client_id": DEFAULT_CLIENT_ID,
    # الاستماع
    "assistant_name": "كي سفن",  # الاسم اللي يناديه فيه صاحب البرنامج
    "name_set": False,           # أول تشغيل يسأله عن الاسم
    "browser_path": "",          # فاضي = المتصفح الافتراضي في ويندوز
    "listen_mode": "both",  # wake | ptt | both
    "wake_words": ["كيه سفن", "كاي سفن", "كي 7", "كيه 7", "قي سفن", "كيسفن",
                    "كي سيفن", "k7", "k 7", "k seven", "kay seven", "key seven", "okay seven"],
    "ptt_key": "f8",
    "language": "ar-SA",
    "mic_index": None,
    "await_command_seconds": 8,
    "say_listening": False,
    "pause_seconds": 0.7,
    "game_mode": True,        # وقت اللعب بملء الشاشة: الاسم لازم يكون أول الكلام
    "overlay": True,          # المؤشر الصغير فوق الشاشة
    "discord_mute_key": "",   # لو حطيت اختصار عام في الديسكورد (Keybinds) اكتبه هنا، مثل ctrl+alt+m
    "discord_deafen_key": "",
    "nvidia_replay_key": "alt+f10",
    "reminders": [],
    "overlay_pos": "top",     # top | bottom   # كم ثانية سكوت يعتبرها نهاية الكلام (أقل = أسرع)  # يقول «أسمعك» بصوت لما تناديه (ممكن يتداخل مع كلامك)
    "start_listening_on_launch": True,
    # الحماية
    "cancel_window_seconds": 3,
    "confirm_seconds": 8,
    # الأصوات والنطق
    "sounds": True,
    "tts": True,
    "tts_rate": 170,
    # التشغيل
    "start_with_windows": False,
    "check_updates": True,
    "minimize_to_tray": True,
    # الذكاء الاصطناعي (اختياري)
    "ai_enabled": False,
    "ai_api_key": "",
    "ai_model": "claude-haiku-5-5",
    # OBS
    "obs_host": "localhost",
    "obs_port": 4455,
    "obs_password": "",
    "obs_auto_connect": True,
    "scene_aliases": {},   # اسم المشهد في OBS -> ["برب", "استراحة"]
    "source_aliases": {},  # اسم السورس -> ["الكاميرا", "الكام"]
    "audio_aliases": {},   # اسم الصوت -> ["المايك", "المايك حقي"]
    "mic_input": "",       # سورس المايك الافتراضي
    # الأوامر
    "enabled_commands": {k: True for k in COMMAND_GROUPS},
    "poll_seconds": 120,
    "prediction_seconds": 120,
    "timeout_seconds": 600,
    "slow_seconds": 30,
    "ad_seconds": 60,
    "volume_step": 5,
    # الأسماء
    "nicknames": {},  # "عبودي" -> "abood_tv"
    "learned": {},    # «علّمني»: الجملة اللي يقولها -> الأمر اللي يفهمه البرنامج
    "apps": {"ديسكورد": "", "ستيم": ""},  # الاسم المنطوق -> مسار البرنامج
    # العدادات
    "counters": {
        "الموتات": {"aliases": ["موتات", "الموت", "deaths"], "value": 0,
                     "obs_source": "", "format": "الموتات: {value}"},
    },
    # المؤقت
    "timer_obs_source": "",
    "timer_end_chat": "⏰ خلص الوقت!",
    # الماكرو
    "macros": [
        {
            "name": "برب",
            "triggers": ["برب", "استراحه", "brb"],
            "steps": [
                {"kind": "scene", "params": {"target": "برب"}},
                {"kind": "mute", "params": {"target": ""}},
                {"kind": "chat", "params": {"message": "راجع بعد شوي ☕"}},
            ],
        },
        {
            "name": "رجعت",
            "triggers": ["رجعت", "انا رجعت", "back"],
            "steps": [
                {"kind": "scene", "params": {"target": "اللعبه"}},
                {"kind": "unmute", "params": {"target": ""}},
                {"kind": "chat", "params": {"message": "رجعنا 🔥"}},
            ],
        },
    ],
}


class Config:
    """Thread-safe settings store."""

    def __init__(self, path: str = CONFIG_PATH):
        self.path = path
        self._lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self):
        with self._lock:
            if os.path.exists(self.path):
                try:
                    with open(self.path, "r", encoding="utf-8") as f:
                        saved = json.load(f)
                    for k, v in saved.items():
                        self.data[k] = v
                    # أوامر جديدة تنضاف شغالة
                    for k in COMMAND_GROUPS:
                        self.data["enabled_commands"].setdefault(k, True)
                    # 1.2.1: الافتراضي القديم 0.45 كان يقطع آخر الكلام
                    if not self.data.get("pause_migrated_121"):
                        if float(self.data.get("pause_seconds", 0.7) or 0.7) < 0.6:
                            self.data["pause_seconds"] = 0.7
                        self.data["pause_migrated_121"] = True
                except Exception:
                    pass
            if not self.data.get("client_id"):
                self.data["client_id"] = DEFAULT_CLIENT_ID

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    def get(self, key, default=None):
        with self._lock:
            return self.data.get(key, default)

    def set(self, key, value, save=True):
        with self._lock:
            self.data[key] = value
            if save:
                self.save()

    def enabled(self, group: str) -> bool:
        return bool(self.get("enabled_commands", {}).get(group, True))


def load_tokens() -> dict:
    try:
        with open(TOKENS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_tokens(tokens: dict):
    with open(TOKENS_PATH, "w", encoding="utf-8") as f:
        json.dump(tokens, f)


def clear_tokens():
    try:
        os.remove(TOKENS_PATH)
    except OSError:
        pass


def set_start_with_windows(enabled: bool):
    if sys.platform != "win32":
        return
    import winreg
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --minimized'
            else:
                pyw = sys.executable.replace("python.exe", "pythonw.exe")
                main = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))
                cmd = f'"{pyw}" "{main}" --minimized'
            winreg.SetValueEx(key, "K7Command", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, "K7Command")
            except FileNotFoundError:
                pass
