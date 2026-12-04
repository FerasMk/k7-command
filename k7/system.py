"""Computer actions: YouTube, Spotify, volume/media keys, apps, screenshots, sounds, speech."""
import datetime
import os
import queue
import re
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

try:
    import keyboard  # مفاتيح الصوت والميديا + زر الضغط للكلام
except Exception:  # pragma: no cover
    keyboard = None


class SystemError_(Exception):
    pass


BROWSER_PATH = ""  # يحدده البرنامج من الإعدادات


def set_browser(path):
    global BROWSER_PATH
    BROWSER_PATH = path or ""


def open_url(url):
    """Opens a link in the browser the user picked (or Windows' default)."""
    if BROWSER_PATH and os.path.exists(BROWSER_PATH):
        import subprocess as _sp
        _sp.Popen([BROWSER_PATH, url])
    else:
        webbrowser.open(url)


def detect_browsers():
    la = os.environ.get("LOCALAPPDATA", "")
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    cands = {
        "Google Chrome": [rf"{pf}\Google\Chrome\Application\chrome.exe", rf"{pf86}\Google\Chrome\Application\chrome.exe",
                          rf"{la}\Google\Chrome\Application\chrome.exe"],
        "Microsoft Edge": [rf"{pf86}\Microsoft\Edge\Application\msedge.exe", rf"{pf}\Microsoft\Edge\Application\msedge.exe"],
        "Firefox": [rf"{pf}\Mozilla Firefox\firefox.exe", rf"{pf86}\Mozilla Firefox\firefox.exe"],
        "Opera GX": [rf"{la}\Programs\Opera GX\opera.exe", rf"{la}\Programs\Opera GX\launcher.exe"],
        "Opera": [rf"{la}\Programs\Opera\opera.exe", rf"{la}\Programs\Opera\launcher.exe"],
        "Brave": [rf"{pf}\BraveSoftware\Brave-Browser\Application\brave.exe",
                  rf"{la}\BraveSoftware\Brave-Browser\Application\brave.exe"],
        "Vivaldi": [rf"{la}\Vivaldi\Application\vivaldi.exe"],
    }
    found = []
    for name, paths in cands.items():
        for pth in paths:
            if os.path.exists(pth):
                found.append((name, pth))
                break
    return found


def play_youtube(query: str) -> str:
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept-Language": "ar,en;q=0.8"})
        html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="ignore")
        m = re.search(r'"videoId":"([\w-]{11})"', html)
        if m:
            watch = f"https://www.youtube.com/watch?v={m.group(1)}"
            open_url(watch)
            return watch
    except Exception:
        pass
    open_url(url)  # لو ما قدر يجيب أول مقطع يفتح صفحة البحث
    return url


def play_spotify(query: str):
    q = urllib.parse.quote(query)
    if sys.platform == "win32":
        try:
            os.startfile(f"spotify:search:{q}")
            return
        except OSError:
            pass
    open_url(f"https://open.spotify.com/search/{q}")


def _keys(name, times=1):
    if keyboard is None:
        raise SystemError_("مكتبة keyboard مو مثبتة")
    for _ in range(max(1, int(times))):
        keyboard.send(name)


def volume_up(steps=5):
    _keys("volume up", steps)


def volume_down(steps=5):
    _keys("volume down", steps)


def volume_mute():
    _keys("volume mute")


def media(cmd):
    _keys({"pause": "play/pause media", "next": "next track", "prev": "previous track"}[cmd])


def open_app(path: str):
    if not path:
        raise SystemError_("مسار البرنامج فاضي — حدده من صفحة البرامج")
    if path.startswith(("http://", "https://", "steam://", "spotify:", "discord:")):
        open_url(path)
        return
    if not os.path.exists(path):
        raise SystemError_(f"ما لقيت الملف: {path}")
    if sys.platform == "win32":
        os.startfile(path)
    else:
        import subprocess
        subprocess.Popen(["xdg-open", path])


_KNOWN = {"Desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
          "Documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}", "Pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
          "Videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}", "Music": "{4BD8D571-6D19-48D3-BE97-422220080E43}"}


def known_folder(name):
    """المسار الحقيقي لمجلد ويندوز (لو سطح المكتب داخل OneDrive مثلاً)."""
    if sys.platform == "win32" and name in _KNOWN:
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]
            u = uuid.UUID(_KNOWN[name])
            g = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            ptr = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(ptr)) == 0:
                path = ptr.value
                ctypes.windll.ole32.CoTaskMemFree(ptr)
                if path and os.path.isdir(path):
                    return path
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), name)


def screenshot() -> str:
    try:
        from PIL import ImageGrab
    except ImportError:
        raise SystemError_("مكتبة Pillow مو مثبتة")
    folder = os.path.join(known_folder("Pictures"), "K7 COMMAND")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, datetime.datetime.now().strftime("K7_%Y-%m-%d_%H-%M-%S.png"))
    ImageGrab.grab(all_screens=True).save(path)
    return path


# ---------------------------------------------------------------- sounds
def _beep_seq(seq):
    if sys.platform != "win32":
        return
    import winsound
    for freq, dur in seq:
        if freq:
            winsound.Beep(freq, dur)


SOUNDS = {
    "wake": [(880, 70)],
    "ok": [(660, 60), (990, 90)],
    "error": [(330, 160), (250, 200)],
    "pending": [(740, 50)],
    "cancel": [(500, 80), (380, 110)],
    "timer": [(988, 150), (0, 0), (988, 150), (1319, 300)],
}


class Sounds:
    def __init__(self, cfg):
        self.cfg = cfg

    def play(self, name):
        if not self.cfg.get("sounds", True):
            return
        threading.Thread(target=_beep_seq, args=(SOUNDS.get(name, []),), daemon=True).start()


# ---------------------------------------------------------------- text to speech
class Speaker(threading.Thread):
    """Speaks text on its own thread (pyttsx3 isn't thread-safe)."""

    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.q = queue.Queue()
        self.available = True

    def say(self, text):
        if self.cfg.get("tts", True) and text:
            self.q.put(text)

    def run(self):
        try:
            import pyttsx3
            engine = pyttsx3.init()
        except Exception:
            self.available = False
            return
        lang = (self.cfg.get("language") or "ar-SA").split("-")[0]
        for v in engine.getProperty("voices"):
            ident = f"{v.id} {v.name} {getattr(v, 'languages', '')}".lower()
            if (lang == "ar" and ("arab" in ident or "ar-" in ident or "ar_" in ident or "naayf" in ident
                                  or "hoda" in ident)) or (lang == "en" and ("en-" in ident or "english" in ident)):
                engine.setProperty("voice", v.id)
                break
        while True:
            text = self.q.get()
            try:
                engine.setProperty("rate", int(self.cfg.get("tts_rate", 170)))
                engine.say(text)
                engine.runAndWait()
            except Exception:
                pass


# ================================================================ PC control
import csv
import io
import subprocess
import time as _time

from .textnorm import norm, to_latin

# أسماء عربية شائعة للبرامج -> كلمة إنجليزية تنبحث في أسماء الاختصارات
AR_APPS = {
    "ديسكورد": "discord", "دسكورد": "discord", "كروم": "chrome", "قوقل كروم": "chrome", "جوجل كروم": "chrome",
    "المتصفح": "chrome", "ستيم": "steam", "سبوتيفاي": "spotify", "اوبس": "obs", "او بي اس": "obs",
    "تويتش": "twitch", "واتساب": "whatsapp", "واتس": "whatsapp", "تيليجرام": "telegram", "تلقرام": "telegram",
    "فايرفوكس": "firefox", "ايدج": "edge", "اوبرا": "opera", "الحاسبه": "calculator", "الالة الحاسبه": "calculator",
    "حاسبه": "calculator", "الاله الحاسبه": "calculator", "الاله": "calculator", "المفكره": "notepad", "نوت باد": "notepad", "الرسام": "paint",
    "مدير المهام": "task manager", "تاسك منجر": "task manager", "الاعدادات": "settings", "اعدادات الجهاز": "settings",
    "فالورانت": "valorant", "فورتنايت": "fortnite", "روبلوكس": "roblox", "ماينكرافت": "minecraft",
    "ابيكس": "apex", "ايبكس": "apex", "فيفا": "fc", "روكيت ليق": "rocket league", "روكت ليق": "rocket league",
    "قراند": "grand theft auto", "جي تي اي": "grand theft auto", "كود": "call of duty", "كول اوف ديوتي": "call of duty",
    "اوفرواتش": "overwatch", "فايف ام": "fivem", "ايبك": "epic games", "باتل نت": "battle.net",
    "انفيديا": "nvidia", "ستريم ديك": "stream deck", "فوتوشوب": "photoshop", "وورد": "word", "اكسل": "excel",
    "باوربوينت": "powerpoint", "في ال سي": "vlc", "شاترينو": "chatterino", "الدن رينق": "elden ring",
    "يوروتراك": "euro truck", "انيديسك": "anydesk", "اني ديسك": "anydesk", "كلود": "claude",
}

BUILTIN_APPS = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe",
    "task manager": "taskmgr.exe", "settings": "ms-settings:", "explorer": "explorer.exe",
}

SITES = {
    "يوتيوب": "https://www.youtube.com", "youtube": "https://www.youtube.com",
    "تويتش": "https://www.twitch.tv", "twitch": "https://www.twitch.tv",
    "تويتر": "https://x.com", "اكس": "https://x.com", "انستقرام": "https://www.instagram.com",
    "انستا": "https://www.instagram.com", "تيك توك": "https://www.tiktok.com", "تيكتوك": "https://www.tiktok.com",
    "سناب": "https://www.snapchat.com", "قوقل": "https://www.google.com", "جوجل": "https://www.google.com",
    "google": "https://www.google.com", "جيميل": "https://mail.google.com", "ريديت": "https://www.reddit.com",
    "نتفلكس": "https://www.netflix.com", "نتفليكس": "https://www.netflix.com", "شاهد": "https://shahid.mbc.net",
    "كيك": "https://kick.com", "امازون": "https://www.amazon.sa", "نون": "https://www.noon.com",
    "واتساب ويب": "https://web.whatsapp.com", "شات جي بي تي": "https://chatgpt.com", "كلود": "https://claude.ai",
    "فيسبوك": "https://www.facebook.com", "ويكيبيديا": "https://ar.wikipedia.org",
    "ديسكورد ويب": "https://discord.com/app", "سبوتيفاي ويب": "https://open.spotify.com",
}

FOLDERS = {
    "التنزيلات": "Downloads", "التحميلات": "Downloads", "الداونلود": "Downloads", "داونلود": "Downloads",
    "سطح المكتب": "Desktop", "الديسكتوب": "Desktop", "المستندات": "Documents", "الدوكيومنتس": "Documents",
    "الصور": "Pictures", "الفيديوهات": "Videos", "الفيديو": "Videos", "الموسيقي": "Music", "الاغاني": "Music",
}

PROTECTED_PROCS = {"explorer", "csrss", "winlogon", "svchost", "dwm", "lsass", "services", "smss",
                   "wininit", "system", "registry", "fontdrvhost", "python", "pythonw", "claude", "conhost"}

_app_index = []  # [(name, path)]
_index_lock = threading.Lock()


def build_app_index():
    roots = []
    for env, sub in (("PROGRAMDATA", r"Microsoft\Windows\Start Menu\Programs"),
                     ("APPDATA", r"Microsoft\Windows\Start Menu\Programs")):
        base = os.environ.get(env)
        if base:
            roots.append(os.path.join(base, sub))
    roots.append(os.path.join(os.path.expanduser("~"), "Desktop"))
    if known_folder("Desktop") not in roots:
        roots.append(known_folder("Desktop"))
    roots.append(os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop"))
    found = {}
    for root in roots:
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                stem, ext = os.path.splitext(f)
                if ext.lower() not in (".lnk", ".url", ".exe", ".appref-ms"):
                    continue
                low = stem.lower()
                if any(w in low for w in ("uninstall", "readme", "help", "website", "manual", "license")):
                    continue
                found.setdefault(low, (stem, os.path.join(dirpath, f)))
    with _index_lock:
        _app_index[:] = sorted(found.values())
    return len(_app_index)


def _compact(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _skel(s):
    s = _compact(s).replace("q", "k").replace("c", "k").replace("w", "o").replace("y", "i").replace("v", "f")
    s = s.replace("ph", "f").replace("ck", "k").replace("g", "k").replace("j", "k")  # ق/ج/ك/g نفس الصوت
    s = re.sub(r"[aeiou0-9]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)  # الحروف المكررة حرف واحد


def app_score(spoken, app_name):
    import difflib
    n = norm(spoken)
    for pre in ("لل", "ال", "ل"):
        if n not in AR_APPS and n.startswith(pre) and n[len(pre):] in AR_APPS:
            n = n[len(pre):]
            spoken = n
    known = AR_APPS.get(n) or AR_GAMES.get(n)
    target = known or (n if not re.search(r"[\u0600-\u06FF]", n) else None)
    name_c = _compact(app_name)
    if not name_c:
        return 0.0
    best = 0.0
    if target:
        t = _compact(target)
        if t and (name_c == t or name_c.startswith(t)):
            best = 1.0 if name_c == t else 0.93
        elif t and t in name_c:
            best = 0.85
        best = max(best, difflib.SequenceMatcher(None, t, name_c).ratio())
        if known:
            # اسم معروف («قراند» = grand theft auto): لا نخمّن بالحروف، عشان ما يفتح برنامج ثاني بالغلط
            return best - min(0.08, max(0, len(name_c) - len(t)) * 0.004)
    lat = _compact(to_latin(spoken)) if re.search(r"[\u0600-\u06FF]", spoken) else _compact(spoken)
    if lat:
        r = difflib.SequenceMatcher(None, lat, name_c).ratio()
        sk = difflib.SequenceMatcher(None, _skel(lat), _skel(app_name)).ratio() * 0.92
        best = max(best, r, sk)
        # كلمة كلمة: «كوماند» تطابق كلمة COMMAND في «K7 COMMAND v1.0.0»
        for word in re.split(r"[\s\-–—|:_./()\[\]]+", app_name):
            if len(_compact(word)) < 3:
                continue
            wr = difflib.SequenceMatcher(None, lat, _compact(word)).ratio()
            ws = difflib.SequenceMatcher(None, _skel(lat), _skel(word)).ratio() if len(_skel(word)) >= 2 else 0
            best = max(best, wr * 0.95, ws * 0.9)
        # اسم من أكثر من كلمة: كل كلمة منطوقة تطابق كلمة في الاسم
        sp_words = [w for w in norm(spoken).split() if len(w) >= 2]
        nm_words = [w for w in re.split(r"[\s\-–—|:_./()\[\]]+", app_name) if len(_compact(w)) >= 2]
        if len(sp_words) >= 2 and nm_words:
            per = []
            for sw in sp_words:
                sl = _compact(to_latin(sw)) if re.search(r"[\u0600-\u06FF]", sw) else _compact(sw)
                per.append(max(max(difflib.SequenceMatcher(None, sl, _compact(w)).ratio(),
                                   difflib.SequenceMatcher(None, _skel(sl), _skel(w)).ratio() * 0.95)
                               for w in nm_words))
            best = max(best, sum(per) / len(per) * 0.95)
    # الأسماء الطويلة جداً تنقص شوي عشان "Discord" يغلب "Discord Canary"
    return best - min(0.08, max(0, len(name_c) - len(lat or name_c)) * 0.004)


def find_app(spoken, extra=None, threshold=0.66):
    """Returns (display_name, path_or_command) or None."""
    n = norm(spoken)
    for name, path in (extra or {}).items():
        if path and norm(name) == n:
            return name, path
    target = AR_APPS.get(n, n)
    if target in BUILTIN_APPS:
        return target, BUILTIN_APPS[target]
    with _index_lock:
        items = list(_app_index)
    best, best_s = None, 0.0
    for name, path in items:
        s = app_score(spoken, name)
        if s > best_s:
            best, best_s = (name, path), s
    return best if best_s >= threshold else None


def find_site(spoken):
    raw = re.sub(r"^(?:موقع|صفحه|صفحة)\s+", "", spoken.strip().lower()).replace(" ", "")
    if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?", raw):
        return "https://" + raw
    n = norm(spoken)
    for pre in ("موقع ", "صفحه "):
        if n.startswith(pre):
            n = n[len(pre):]
    if n in {norm(k) for k in SITES}:
        for k, v in SITES.items():
            if norm(k) == n:
                return v
    if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?", n.replace(" ", "")):
        return "https://" + n.replace(" ", "")
    return None


def find_folder(spoken):
    n = norm(spoken)
    n = re.sub(r"^(?:مجلد|ملف|فولدر|ملفات)\s+", "", n)
    bare = n[2:] if n.startswith("ال") else n
    for k, v in FOLDERS.items():
        kn = norm(k)
        kb = kn[2:] if kn.startswith("ال") else kn
        if n == kn or bare == kb:
            return known_folder(v)
    return None


# ألعاب باتل نت: «battlenet://Pro» يفتح صفحة اللعبة بس، هذا الكود يشغّلها فعلاً
BLIZZARD_CODES = {"overwatch": "Pro", "diabloiv": "Fen", "diablo4": "Fen", "diabloiii": "D3", "diablo3": "D3",
                  "diabloiiresurrected": "OSI", "worldofwarcraft": "WoW", "hearthstone": "WTCG",
                  "heroesofthestorm": "Hero", "starcraftii": "S2", "starcraft2": "S2", "starcraft": "S1",
                  "warcraftiii": "W3"}


def _battlenet_exe():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), r"C:\Program Files (x86)"):
        if not base:
            continue
        for name in ("Battle.net.exe", "Battle.net Launcher.exe"):
            p = os.path.join(base, "Battle.net", name)
            if os.path.exists(p):
                return p
    return None


def blizzard_code(name, uri=""):
    m = re.match(r"^battlenet://(\w+)", uri or "", re.I)
    if m:
        return m.group(1)
    c = _compact(name or "")
    for key in sorted(BLIZZARD_CODES, key=len, reverse=True):
        if c.startswith(key) or key in c:
            return BLIZZARD_CODES[key]
    return None


def launch_game(name, uri):
    """يشغّل اللعبة نفسها (مو بس يفتح المنصة)."""
    other_store = re.match(r"^(?:steam|uplay|com\.epicgames|origin2?|riotclient|https?)", uri or "", re.I)
    code = blizzard_code(name, uri) if not other_store else None
    exe = _battlenet_exe() if code else None
    if code and exe:
        subprocess.Popen([exe, f"--exec=launch {code}"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return
    launch(uri)


def launch(path):
    if path.startswith(("http://", "https://")):
        open_url(path)
        return
    if re.match(r"^[a-z][a-z0-9+.-]*:(//)?", path, re.I) and not re.match(r"^[a-z]:\\", path, re.I):
        os.startfile(path)  # steam://  uplay://  com.epicgames.launcher://  ms-settings:
        return
    if sys.platform == "win32":
        if os.path.exists(path):
            os.startfile(path)
        else:
            subprocess.Popen(path, shell=True)
    else:
        subprocess.Popen(["xdg-open", path])


def google_search(q):
    open_url("https://www.google.com/search?q=" + urllib.parse.quote(q))


def youtube_search(q):
    open_url("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q))


def running_processes():
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    names = set()
    for row in csv.reader(io.StringIO(out)):
        if row:
            names.add(row[0])
    return sorted(names)


def close_app(spoken):
    procs = running_processes()
    best, best_s = None, 0.0
    for exe in procs:
        stem = os.path.splitext(exe)[0]
        if stem.lower() in PROTECTED_PROCS:
            continue
        s = app_score(spoken, stem)
        if s > best_s:
            best, best_s = exe, s
    if not best or best_s < 0.66:
        win = find_window(spoken) if sys.platform == "win32" else None
        if win and os.path.splitext(win[2])[0].lower() not in PROTECTED_PROCS:
            best = win[2]
        else:
            raise SystemError_(f"ما لقيت برنامج شغال باسم «{spoken}»")
    _close_exe(best)
    return best


# برامج تختفي جنب الساعة بدل ما تتسكّر — لها طريقة خروج خاصة
_EXIT_URIS = {"steam.exe": "steam://exit"}


def _is_running(exe):
    low = exe.lower()
    return any(p.lower() == low for p in running_processes())


def _close_exe(exe):
    """يسكّر البرنامج فعلاً: خروج نظيف، ولو ظل شغال (راح جنب الساعة) نسكّره بالقوة مع كل عملياته."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    uri = _EXIT_URIS.get(exe.lower())
    if uri:
        try:
            os.startfile(uri)
        except Exception:
            uri = None
    if not uri:
        subprocess.run(["taskkill", "/im", exe, "/t"], capture_output=True, text=True, creationflags=flags)
    for _ in range(16 if uri else 6):
        _time.sleep(0.5)
        if not _is_running(exe):
            return
    subprocess.run(["taskkill", "/im", exe, "/t", "/f"], capture_output=True, text=True, creationflags=flags)


def type_text(text):
    if keyboard is None:
        raise SystemError_("مكتبة keyboard مو مثبتة")
    _time.sleep(0.3)
    keyboard.write(text, delay=0.01)


KEY_NAMES = {
    "انتر": "enter", "انترر": "enter", "ادخال": "enter", "مسافه": "space", "سبيس": "space", "اسكيب": "esc",
    "اسكب": "esc", "اسكيپ": "esc", "تاب": "tab", "حذف": "delete", "ديليت": "delete", "باك سبيس": "backspace",
    "مسح": "backspace", "فوق": "up", "تحت": "down", "يمين": "right", "يسار": "left", "ويندوز": "windows",
    "شفت": "shift", "كنترول": "ctrl", "الت": "alt", "هوم": "home", "اند": "end", "بيج داون": "page down",
    "بيج اب": "page up", "انسخ": "ctrl+c", "الصق": "ctrl+v", "قص": "ctrl+x", "تراجع": "ctrl+z",
    "حدد الكل": "ctrl+a", "احفظ": "ctrl+s",
}


def press(keys):
    _keys(keys)


def window_action(kind):
    combos = {"minimize": "windows+down", "maximize": "windows+up", "switch": "alt+tab",
              "desktop": "windows+d", "close_window": "alt+f4", "close_tab": "ctrl+w",
              "new_tab": "ctrl+t", "next_tab": "ctrl+tab", "refresh": "f5", "fullscreen": "f11"}
    _keys(combos[kind])


_power_timer = None


def power(kind, delay=None):
    """lock / sleep / shutdown / restart / abort. delay (ثواني) = بعد كم يصير."""
    global _power_timer
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if kind == "abort":
        if _power_timer is not None:
            _power_timer.cancel()
            _power_timer = None
        subprocess.run(["shutdown", "/a"], creationflags=flags, capture_output=True)
        return
    if kind in ("shutdown", "restart"):
        secs = 60 if delay is None else max(0, int(delay))
        secs = min(secs, 315359999)
        subprocess.run(["shutdown", "/s" if kind == "shutdown" else "/r", "/t", str(secs)],
                       creationflags=flags, check=False)
        return

    def now():
        if kind == "lock":
            import ctypes
            ctypes.windll.user32.LockWorkStation()
        elif kind == "sleep":
            # SetSuspendState عن طريق rundll32 يسوي سبات (Hibernate) بدل النوم عند كثير أجهزة
            _ps("Add-Type -AssemblyName System.Windows.Forms; "
                "[System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)")
    if delay:
        if _power_timer is not None:
            _power_timer.cancel()
        _power_timer = threading.Timer(int(delay), now)
        _power_timer.daemon = True
        _power_timer.start()
    else:
        now()


def foreground_is_fullscreen():
    """True when the window in front covers its whole monitor (لعبة أو فيديو بملء الشاشة)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd in (user32.GetDesktopWindow(), user32.GetShellWindow()):
            return False
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
        m = mi.rcMonitor
        return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
    except Exception:
        return False


# ================================================================ undo helpers
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vivaldi.exe", "launcher.exe"}


def _ps(cmd):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n" + cmd  # عشان العربي يوصل صح
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=flags, timeout=30)
    return (r.stdout or "").strip()


def close_folder(path):
    """Closes File Explorer windows showing this folder."""
    p = path.replace("'", "''")
    out = _ps("$n=0; (New-Object -ComObject Shell.Application).Windows() | ForEach-Object { "
              "try { if ($_.Document.Folder.Self.Path -eq '" + p + "') { $_.Quit(); $n++ } } catch {} }; "
              "Write-Output $n")
    try:
        n = int(out.splitlines()[-1])
    except (ValueError, IndexError):
        n = 0
    if n == 0:
        raise SystemError_("ما لقيت نافذة المجلد مفتوحة")
    return n


def foreground_process():
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(h)
    return ""


def close_browser_tab():
    fg = foreground_process()
    if fg not in BROWSERS:
        raise SystemError_("المتصفح مو النافذة اللي قدامك، فما سكّرت شي عشان ما أسكّر غلط")
    _keys("ctrl+w")


def kill_procs(procs):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    procs = [p for p in procs if os.path.splitext(p)[0].lower() not in PROTECTED_PROCS]
    for p in procs:
        if p.lower() in _EXIT_URIS:
            _close_exe(p)
        else:
            subprocess.run(["taskkill", "/im", p, "/t"], capture_output=True, text=True, creationflags=flags)
    _time.sleep(1.5)
    still = {x.lower() for x in running_processes()}
    for p in procs:
        if p.lower() in still:
            subprocess.run(["taskkill", "/im", p, "/t", "/f"], capture_output=True, text=True, creationflags=flags)
    return ", ".join(procs)


# ================================================================ close browser tabs by title
# مواقع واضحة: «سكّر اليوتيوب» = سكّر صفحاته
SITE_TITLES = {
    "يوتيوب": "YouTube", "اليوتيوب": "YouTube", "يوتوب": "YouTube", "youtube": "YouTube",
    "تويتش": "Twitch", "twitch": "Twitch", "تويتر": "/ X", "اكس": "/ X",
    "انستقرام": "Instagram", "انستا": "Instagram", "تيك توك": "TikTok", "تيكتوك": "TikTok",
    "جيميل": "Gmail", "ريديت": "Reddit", "نتفلكس": "Netflix", "نتفليكس": "Netflix", "كيك": "Kick",
    "امازون": "Amazon", "نون": "noon", "شات جي بي تي": "ChatGPT", "فيسبوك": "Facebook",
    "جيت هب": "GitHub", "github": "GitHub", "قوقل": "Google", "جوجل": "Google", "شاهد": "شاهد",
}
# أسماء ممكن تكون برنامج أو موقع: تعتبر صفحة بس لو قال «صفحة/تاب/موقع»
SITE_TITLES_AMBIGUOUS = {"ديسكورد": "Discord", "سبوتيفاي": "Spotify", "واتساب": "WhatsApp", "كلود": "Claude",
                         "ستيم": "Steam"}

_CLOSE_TABS_PS = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
$pat = '__PAT__'
$browsers = @('chrome','msedge','opera','brave','vivaldi','firefox','launcher')
$A = [System.Windows.Automation.AutomationElement]
$C = [System.Windows.Automation.ControlType]
$S = [System.Windows.Automation.TreeScope]
$tabCond = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $C::TabItem)
$btnCond = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $C::Button)
$n = 0
foreach ($w in $A::RootElement.FindAll($S::Children, [System.Windows.Automation.Condition]::TrueCondition)) {
  try { $pn = (Get-Process -Id $w.Current.ProcessId -ErrorAction Stop).ProcessName.ToLower() } catch { continue }
  if ($browsers -notcontains $pn) { continue }
  $tabs = @($w.FindAll($S::Descendants, $tabCond))
  [array]::Reverse($tabs)
  foreach ($t in $tabs) {
    if ($t.Current.Name -notlike "*$pat*") { continue }
    $btns = @($t.FindAll($S::Descendants, $btnCond))
    $b = $btns | Where-Object { $_.Current.Name -match 'close|إغلاق|اغلاق|fermer|schlie' } | Select-Object -First 1
    $done = $false
    if ($b) { try { $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); $done = $true } catch {} }
    if (-not $done) {
      try {
        $t.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
        $w.SetFocus(); Start-Sleep -Milliseconds 150
        [System.Windows.Forms.SendKeys]::SendWait('^w'); $done = $true
      } catch {}
    }
    if ($done) { $n++; Start-Sleep -Milliseconds 200 }
  }
}
Write-Output $n
"""


def close_tabs(title_part):
    """Closes every browser tab whose title contains title_part. Returns how many."""
    pat = title_part.replace("'", "''").replace("*", "").replace("[", "").replace("]", "")
    out = _ps(_CLOSE_TABS_PS.replace("__PAT__", pat))
    try:
        n = int(out.splitlines()[-1])
    except (ValueError, IndexError):
        n = 0
    if n == 0:
        raise SystemError_(f"ما لقيت صفحة مفتوحة فيها «{title_part}»")
    return n


_TAB_INDEX_PS = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
$idx = __IDX__
$mode = '__MODE__'
$prefer = '__PREFER__'
$browsers = @('chrome','msedge','opera','brave','vivaldi','firefox','launcher')
if ($prefer -ne '') { $browsers = @($prefer); if ($prefer -eq 'opera') { $browsers += 'launcher' } }
$A = [System.Windows.Automation.AutomationElement]
$C = [System.Windows.Automation.ControlType]
$S = [System.Windows.Automation.TreeScope]
$tabCond = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $C::TabItem)
$btnCond = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $C::Button)
foreach ($w in $A::RootElement.FindAll($S::Children, [System.Windows.Automation.Condition]::TrueCondition)) {
  try { $pn = (Get-Process -Id $w.Current.ProcessId -ErrorAction Stop).ProcessName.ToLower() } catch { continue }
  if ($browsers -notcontains $pn) { continue }
  $tabs = @($w.FindAll($S::Descendants, $tabCond))
  if ($tabs.Count -eq 0) { continue }
  if ($idx -lt 0) { $i = $tabs.Count - 1 } else { $i = $idx - 1 }
  if ($i -ge $tabs.Count) { Write-Output "COUNT:$($tabs.Count)"; exit }
  $t = $tabs[$i]
  $name = $t.Current.Name
  if ($mode -eq 'close') {
    $btns = @($t.FindAll($S::Descendants, $btnCond))
    $b = $btns | Where-Object { $_.Current.Name -match 'close|إغلاق|اغلاق|إغلاق علامة التبويب|fermer|schlie' } | Select-Object -First 1
    if ($b) {
      try { $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); Write-Output "OK:$name"; exit } catch {}
    }
    try { $t.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select() } catch {}
    Write-Output "SEL:$name"
    exit
  } else {
    $t.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
    Write-Output "OK:$name"
  }
  exit
}
Write-Output "NONE"
"""


def select_tab(index, prefer=None):
    """Go to tab N in the front browser — Ctrl+1..8, Ctrl+9 = last. Works in every browser."""
    import ctypes
    hwnd = find_browser_window(prefer)
    if not hwnd:
        raise SystemError_("ما لقيت المتصفح مفتوح")
    if not focus_window(hwnd):
        raise SystemError_("ما قدرت أجيب المتصفح قدام — اضغط عليه مرة وعيد الأمر")
    _time.sleep(0.15)
    if ctypes.windll.user32.GetForegroundWindow() != hwnd:
        raise SystemError_("المتصفح ما عاد قدام، وقفت")
    index = int(index)
    if index == -1:
        _keys("ctrl+9")
    elif 1 <= index <= 8:
        _keys(f"ctrl+{index}")
    else:
        _keys("ctrl+1")
        for _ in range(index - 1):
            _time.sleep(0.05)
            _keys("ctrl+tab")
    return "الأخيرة" if index == -1 else str(index)


def tab_by_index(index, mode="close", prefer=None):
    """index: 1-based position of the tab in the front browser window (-1 = last)."""
    if mode != "close":
        return select_tab(index, prefer)
    out = _ps(_TAB_INDEX_PS.replace("__IDX__", str(int(index))).replace("__MODE__", mode)
              .replace("__PREFER__", prefer or ""))
    last = out.splitlines()[-1] if out else "NONE"
    if last.startswith("OK:"):
        if mode != "close":
            hwnd = find_browser_window()
            if hwnd:
                focus_window(hwnd)
        return last[3:]
    if last.startswith("SEL:"):
        # ما لقينا زر الإغلاق: الصفحة صارت مفتوحة، نجيب المتصفح قدام ونضغط Ctrl+W بعد ما نتأكد
        import ctypes
        hwnd = find_browser_window(prefer)
        if not hwnd or not focus_window(hwnd):
            raise SystemError_("فتحت الصفحة بس ما قدرت أسكّرها — المتصفح ما جا قدام")
        _time.sleep(0.2)
        if ctypes.windll.user32.GetForegroundWindow() != hwnd:
            raise SystemError_("المتصفح ما عاد قدام، ما سكّرت")
        _keys("ctrl+w")
        return last[4:]
    if last.startswith("COUNT:"):
        raise SystemError_(f"المتصفح فيه {last[6:]} صفحات بس")
    raise SystemError_("ما لقيت متصفح مفتوح")


def _proc_name(pid):
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.windll.kernel32
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(h)
    return ""


BROWSER_WORDS = {"كروم": "chrome", "قوقل": "chrome", "جوجل": "chrome", "قوقل كروم": "chrome", "chrome": "chrome",
                 "ايدج": "msedge", "edge": "msedge", "مايكروسوفت ايدج": "msedge", "اوبرا": "opera",
                 "اوبرا جي اكس": "opera", "opera": "opera", "فايرفوكس": "firefox", "firefox": "firefox",
                 "بريف": "brave", "brave": "brave", "فيفالدي": "vivaldi"}


def browser_in_text(n):
    """Which browser the sentence names, e.g. «في اوبرا» -> 'opera'."""
    for word in sorted(BROWSER_WORDS, key=len, reverse=True):
        if re.search(r"(?:^|\s)(?:ال)?" + re.escape(norm(word)) + r"(?:\s|$)", n):
            return BROWSER_WORDS[word]
    return None


def find_browser_window(prefer=None):
    """Top-most visible browser window (EnumWindows goes front-to-back). prefer: 'chrome', 'opera'…"""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        if user32.GetWindow(hwnd, 4):  # له مالك = نافذة فرعية/قائمة
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = _proc_name(pid.value)
        if name in BROWSERS:
            stem = os.path.splitext(name)[0]
            if prefer and not (stem == prefer or (prefer == "opera" and stem == "launcher")):
                return True
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def focus_window(hwnd):
    """Bring a window to the front for real (Windows blocks plain SetForegroundWindow)."""
    import ctypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    for attempt in range(3):
        fg = user32.GetForegroundWindow()
        if fg == hwnd:
            return True
        fg_tid = user32.GetWindowThreadProcessId(fg, None)
        me = kernel32.GetCurrentThreadId()
        user32.AttachThreadInput(me, fg_tid, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(me, fg_tid, False)
        _time.sleep(0.25)
        if user32.GetForegroundWindow() == hwnd:
            return True
        if attempt == 1:
            user32.SwitchToThisWindow(hwnd, True)
            _time.sleep(0.3)
    return user32.GetForegroundWindow() == hwnd


def reopen_tabs(count=1):
    """Reopens the last closed browser tab(s): brings the browser forward, then Ctrl+Shift+T."""
    if sys.platform != "win32":
        raise SystemError_("هذا الأمر لويندوز بس")
    import ctypes
    hwnd = find_browser_window()
    if not hwnd:
        raise SystemError_("ما لقيت متصفح مفتوح")
    if not focus_window(hwnd):
        raise SystemError_("ما قدرت أجيب المتصفح قدام — اضغط على المتصفح مرة وعيد الأمر")
    _time.sleep(0.2)
    count = max(1, min(20, int(count)))
    for _ in range(count):
        if ctypes.windll.user32.GetForegroundWindow() != hwnd:
            raise SystemError_("المتصفح ما عاد قدام، وقفت")
        _keys("ctrl+shift+t")
        _time.sleep(0.4)
    return count


# ================================================================ move windows between monitors
def list_monitors():
    """Work areas of all monitors: primary first (= الشاشة الأولى), then left to right."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    mons = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, _hdc, _rect, _lp):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcWork
        mons.append({"handle": hmon, "primary": bool(mi.dwFlags & 1),
                     "work": (r.left, r.top, r.right, r.bottom)})
        return True
    user32.EnumDisplayMonitors(0, 0, PROC(cb), 0)
    mons.sort(key=lambda m: (not m["primary"], m["work"][0]))
    return mons


def _top_windows():
    import ctypes
    from ctypes import wintypes
    user32, dwmapi = ctypes.windll.user32, ctypes.windll.dwmapi
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append((hwnd, buf.value, _proc_name(pid.value)))
        return True
    user32.EnumWindows(cb, 0)
    return out


WINDOW_ALIASES = {"جوجل": "chrome", "قوقل": "chrome", "جوجل كروم": "chrome", "قوقل كروم": "chrome",
                  "المتصفح": "chrome", "متصفح": "chrome", "كوماند": "command", "كي سفن كوماند": "k7 command",
                  "نوتيفاير": "notifier", "نوتيفاي": "notifier", "المستكشف": "explorer", "الملفات": "explorer",
                  "مستكشف الملفات": "explorer", "او بي اس": "obs", "اوبس": "obs"}


def find_window(spoken):
    """Best visible window for any app — matched by program name or window title, no setup needed."""
    n = norm(spoken)
    for pre in ("", "ال", "لل", "ل"):
        key = n[len(pre):] if pre and n.startswith(pre) else n
        if key in WINDOW_ALIASES:
            spoken = WINDOW_ALIASES[key]
            break
    wants_folder = spoken == "explorer" or re.search(r"(?:مجلد|ملف|فولدر|folder)", norm(spoken)) is not None
    scored = []
    for hwnd, title, exe in _top_windows():
        stem = os.path.splitext(exe)[0]
        s = max(app_score(spoken, stem), app_score(spoken, title) - 0.03)
        if stem.lower() == "explorer" and not wants_folder:
            s -= 0.2  # نافذة مجلد اسمها يشبه البرنامج — البرنامج أولى
        scored.append((s, (hwnd, title, exe)))
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    best_s, best = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0
    # واثق، أو أقل ثقة بس واضح إنه الأقرب بفرق كبير
    return best if best_s >= 0.66 or (best_s >= 0.5 and best_s - second >= 0.15) else None


def monitor_index_of(hwnd):
    import ctypes
    hmon = ctypes.windll.user32.MonitorFromWindow(hwnd, 2)
    for i, m in enumerate(list_monitors(), 1):
        if m["handle"] == hmon:
            return i
    return 1


def move_window_to_monitor(hwnd, index):
    """index: 1-based (1 = primary), or 'right'/'left'. Returns (from_index, to_index)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    mons = list_monitors()
    if len(mons) < 2:
        raise SystemError_("عندك شاشة وحدة بس")
    if index == "right":
        target = max(mons, key=lambda m: m["work"][0])
    elif index == "left":
        target = min(mons, key=lambda m: m["work"][0])
    else:
        i = len(mons) if index == -1 else int(index)
        if i < 1 or i > len(mons):
            raise SystemError_(f"عندك {len(mons)} شاشات بس")
        target = mons[i - 1]
    to_index = mons.index(target) + 1
    from_index = monitor_index_of(hwnd)

    class WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                    ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                    ("rcNormalPosition", wintypes.RECT)]
    wp = WINDOWPLACEMENT()
    wp.length = ctypes.sizeof(WINDOWPLACEMENT)
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    was_max = wp.showCmd == 3
    if was_max or user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        _time.sleep(0.15)
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    src = next((m for m in mons if m["handle"] == user32.MonitorFromWindow(hwnd, 2)), mons[0])
    tl, tt, tr, tb = target["work"]
    w, h = min(w, tr - tl), min(h, tb - tt)
    x = tl + max(0, r.left - src["work"][0])
    y = tt + max(0, r.top - src["work"][1])
    x, y = min(x, tr - w), min(y, tb - h)
    user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0004 | 0x0010)  # NOZORDER | NOACTIVATE
    if was_max:
        user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
    return from_index, to_index


# ================================================================ games (Steam / Epic / Ubisoft / shortcuts)
AR_GAMES = {
    "رينبو سكس": "rainbow six", "رينبو": "rainbow six", "رينبوسكس": "rainbow six", "سيج": "siege",
    "ار سكس": "rainbow six", "فورتنايت": "fortnite", "فالورانت": "valorant", "كود": "call of duty",
    "كول اوف ديوتي": "call of duty", "وار زون": "warzone", "وارزون": "warzone", "اوفرواتش": "overwatch",
    "ديابلو فور": "diablo iv", "ديابلو 4": "diablo iv", "هيرثستون": "hearthstone", "واركرافت": "world of warcraft",
    "ابيكس": "apex legends", "ايبكس": "apex legends", "روكيت ليق": "rocket league", "روكت ليق": "rocket league",
    "روكيت ليج": "rocket league", "روكت ليج": "rocket league", "روكيت": "rocket league", "ليق اوف": "league of legends",
    "جي تي اي": "grand theft auto", "قراند": "grand theft auto", "ريد ديد": "red dead", "ماينكرافت": "minecraft",
    "فيفا": "fc", "اف سي": "fc", "الدن رينق": "elden ring", "ايلدن رينق": "elden ring", "فايف ام": "fivem",
    "ليق اوف ليجندز": "league of legends", "لول": "league of legends", "كاونتر سترايك": "counter-strike",
    "كاونتر": "counter-strike", "سي اس": "counter-strike", "دوتا": "dota", "بابجي": "pubg",
    "ديد باي دايلايت": "dead by daylight", "روبلوكس": "roblox", "فول قايز": "fall guys", "يوروتراك": "euro truck",
    "اساسنز كريد": "assassin's creed", "ذا كرو": "the crew", "فار كراي": "far cry", "ديابلو": "diablo",
}
PLATFORM_WORDS = {
    "ستيم": "steam", "steam": "steam", "يوبي سوفت": "ubisoft", "يوبيسوفت": "ubisoft", "يوبي": "ubisoft",
    "ubisoft": "ubisoft", "uplay": "ubisoft", "يوبلاي": "ubisoft", "ابيك": "epic", "ايبك": "epic", "ابك": "epic",
    "ابيك قيمز": "epic", "epic": "epic", "باتل نت": "battlenet", "بليزارد": "battlenet", "battle net": "battlenet",
    "اي اي": "ea", "ea": "ea", "اوريجن": "ea", "روكستار": "rockstar", "rockstar": "rockstar", "ريوت": "riot",
    "riot": "riot", "اكس بوكس": "xbox", "xbox": "xbox",
}
_games = []


def _steam_games():
    out = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = winreg.QueryValueEx(k, "SteamPath")[0]
    except Exception:
        return out
    libs = {os.path.normpath(steam)}
    try:
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="ignore") as f:
            for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                libs.add(os.path.normpath(m.group(1).replace("\\\\", "\\")))
    except OSError:
        pass
    for lib in libs:
        apps = os.path.join(lib, "steamapps")
        try:
            files = os.listdir(apps)
        except OSError:
            continue
        for fn in files:
            if fn.startswith("appmanifest_") and fn.endswith(".acf"):
                try:
                    txt = open(os.path.join(apps, fn), encoding="utf-8", errors="ignore").read()
                    appid = re.search(r'"appid"\s+"(\d+)"', txt).group(1)
                    name = re.search(r'"name"\s+"([^"]+)"', txt).group(1)
                except Exception:
                    continue
                if "steamworks" in name.lower() or "redistributable" in name.lower():
                    continue
                out.append({"name": name, "uri": f"steam://rungameid/{appid}", "platform": "steam"})
    return out


def _epic_games():
    out = []
    d = os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Epic", "EpicGamesLauncher", "Data", "Manifests")
    try:
        files = os.listdir(d)
    except OSError:
        return out
    import json as _json
    for fn in files:
        if not fn.endswith(".item"):
            continue
        try:
            j = _json.load(open(os.path.join(d, fn), encoding="utf-8", errors="ignore"))
            uri = ("com.epicgames.launcher://apps/" + urllib.parse.quote(
                f"{j['CatalogNamespace']}:{j['CatalogItemId']}:{j['AppName']}", safe="")
                + "?action=launch&silent=true")
            out.append({"name": j.get("DisplayName") or j["AppName"], "uri": uri, "platform": "epic"})
        except Exception:
            continue
    return out


def _ubisoft_games():
    out = []
    try:
        import winreg
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs")
    except Exception:
        return out
    i = 0
    while True:
        try:
            gid = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        try:
            with winreg.OpenKey(root, gid) as k:
                inst = winreg.QueryValueEx(k, "InstallDir")[0]
            name = os.path.basename(os.path.normpath(inst))
            out.append({"name": name, "uri": f"uplay://launch/{gid}/0", "platform": "ubisoft"})
        except Exception:
            continue
    return out


def _shortcut_platform(path):
    if path.lower().endswith(".url"):
        try:
            txt = open(path, encoding="utf-8", errors="ignore").read().lower()
        except OSError:
            return None
        for key, plat in (("steam://", "steam"), ("uplay://", "ubisoft"), ("com.epicgames", "epic"),
                          ("battlenet://", "battlenet"), ("origin2://", "ea"), ("riotclient", "riot")):
            if key in txt:
                return plat
    return None


def build_games_index():
    games = []
    for fn in (_steam_games, _epic_games, _ubisoft_games):
        try:
            games += fn()
        except Exception:
            pass
    with _index_lock:
        shortcuts = list(_app_index)
    for name, path in shortcuts:
        plat = _shortcut_platform(path)
        if plat:
            games.append({"name": name, "uri": path, "platform": plat})
    _games[:] = games
    return len(games)


def platform_in_text(n):
    for word in sorted(PLATFORM_WORDS, key=len, reverse=True):
        if re.search(r"(?:^|\s)(?:ال)?" + re.escape(norm(word)) + r"(?:\s|$)", n):
            return PLATFORM_WORDS[word]
    return None


def find_game(spoken, platform=None, threshold=0.66, allow_apps=True):
    """Returns {'name','uri','platform'} or None. Uses Arabic game nicknames + fuzzy matching."""
    n = norm(spoken)
    target = AR_GAMES.get(n)
    if target is None:
        for k, v in AR_GAMES.items():  # «رينبو سكس سيج» يحتوي «رينبو سكس»
            if norm(k) in n:
                target = v
                break
    query = target or spoken
    pools = [g for g in _games if platform and g["platform"] == platform] or list(_games)
    best, best_s = None, 0.0
    import difflib
    for g in pools:
        if target:
            # اسم معروف: نقارن بالاسم الإنجليزي بس (بدون تخمين حروف)، عشان «فالورانت» ما تفتح Fortnite
            tc, gc = _compact(target), _compact(g["name"])
            s = 0.95 if tc and tc in gc else difflib.SequenceMatcher(None, tc, gc).ratio()
        else:
            s = app_score(query, g["name"])
        if s > best_s:
            best, best_s = g, s
    if best and best_s >= threshold:
        return best
    # آخر محاولة: اختصارات البرامج العادية (لعبة بدون منصة معروفة)
    found = find_app(spoken) if allow_apps else None
    if found:
        return {"name": found[0], "uri": found[1], "platform": "app"}
    return None


def window_op(spoken, op):
    """minimize / maximize / restore / focus a specific app's window."""
    import ctypes
    user32 = ctypes.windll.user32
    if norm(spoken) in ("لعبه", "اللعبه", "البرنامج", "برنامج", "هذا", "هذي", "اللي قدامي", "النافذه"):
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            raise SystemError_("ما فيه نافذة قدامك")
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        win = (hwnd, buf.value or "النافذة")
    else:
        win = find_window(spoken)
    if not win:
        raise SystemError_(f"ما لقيت نافذة مفتوحة لـ«{spoken}»")
    hwnd = win[0]
    # برامج مثل ستيم: النافذة الظاهرة تتبع عملية ثانية (steamwebhelper) — نجمع كل نوافذ نفس البرنامج
    group = [hwnd]
    if len(win) > 2 and win[2]:
        stem = os.path.splitext(win[2])[0].lower()
        for h, title, exe in _top_windows():
            es = os.path.splitext(exe)[0].lower()
            if h != hwnd and stem not in PROTECTED_PROCS and (es == stem or es.startswith(stem) or
                                                             (title and title == win[1] and es != "explorer")):
                group.append(h)
    if op != "minimize" and len(group) > 1:
        from ctypes import wintypes

        def area(h):
            r = wintypes.RECT()
            user32.GetWindowRect(h, ctypes.byref(r))
            return (r.right - r.left) * (r.bottom - r.top)
        hwnd = max(group, key=area)
    if op == "minimize":
        for h in group:
            user32.PostMessageW(h, 0x0112, 0xF020, 0)  # WM_SYSCOMMAND / SC_MINIMIZE (النوافذ المرسومة بنفسها)
            user32.ShowWindow(h, 6)
    elif op == "maximize":
        user32.ShowWindow(hwnd, 3)
        focus_window(hwnd)
    else:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)
        focus_window(hwnd)
    return win[1]


# ================================================================ Discord / NVIDIA
def discord_toggle(kind, global_key=""):
    """kind: 'mute' | 'deafen'. Uses your own Discord global keybind if set (best inside games);
    otherwise briefly focuses Discord, presses its built-in shortcut, and returns focus."""
    if global_key:
        _keys(global_key)
        return "بالاختصار العام"
    import ctypes
    win = find_window("discord")
    if not win:
        raise SystemError_("الديسكورد مو مفتوح")
    user32 = ctypes.windll.user32
    prev = user32.GetForegroundWindow()
    hwnd = win[0]
    if not focus_window(hwnd):
        raise SystemError_("ما قدرت أجيب الديسكورد قدام")
    _time.sleep(0.15)
    _keys("ctrl+shift+m" if kind == "mute" else "ctrl+shift+d")
    _time.sleep(0.12)
    if prev and prev != hwnd:
        focus_window(prev)
    return "رجعتك للنافذة اللي كنت فيها"


def nvidia_replay(key="alt+f10"):
    _keys(key or "alt+f10")
