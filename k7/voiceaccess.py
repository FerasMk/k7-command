"""التحكم الكامل بالصوت: الضغط على الأشياء بالاسم أو بالرقم، الشبكة، الماوس، السكرول،
ترتيب النوافذ، الملفات، حالة الجهاز، والتحكم بالفيديو اللي قدامك."""
import ctypes
import os
import re
import socket
import subprocess
import sys
import time

from .textnorm import norm, similarity

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class VAError(Exception):
    pass


# ================================================================ numbers by voice
_ONES = {"صفر": 0, "واحد": 1, "واحده": 1, "وحده": 1, "اثنين": 2, "ثنين": 2, "اثنان": 2, "اثنتين": 2,
         "ثلاث": 3, "ثلاثه": 3, "تلات": 3, "تلاته": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
         "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثمانيه": 8, "ثماني": 8, "ثمنيه": 8,
         "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10}
_TEENS = {"احدعش": 11, "احدعشر": 11, "حدعش": 11, "اطنعش": 12, "اثنعش": 12, "اثنعشر": 12, "ثنعش": 12,
          "ثلطعش": 13, "تلطعش": 13, "ربعطعش": 14, "اربعطعش": 14, "خمسطعش": 15, "ستعش": 16, "سطعش": 16,
          "سبعطعش": 17, "ثمنطعش": 18, "تمنطعش": 18, "تسعطعش": 19}
_TENS = {"عشرين": 20, "ثلاثين": 30, "تلاتين": 30, "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70,
         "ثمانين": 80, "تمانين": 80, "تسعين": 90}
_HUND = {"ميه": 100, "مايه": 100, "مئه": 100, "ميتين": 200, "مئتين": 200}
_EN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
       "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
       "ninety": 90, "hundred": 100,
       # قوقل أحياناً يكتب الأرقام الإنجليزية بحروف عربية («وان هاندرد»)
       "وان": 1, "تو": 2, "ثري": 3, "فور": 4, "فايف": 5, "سكس": 6, "سفن": 7, "ايت": 8, "ناين": 9, "تن": 10,
       "تونتي": 20, "ثيرتي": 30, "فورتي": 40, "فيفتي": 50, "سكستي": 60, "سفنتي": 70, "ايتي": 80, "ناينتي": 90,
       "هاندرد": 100, "هندرد": 100, "هاندريد": 100, "بير": 0, "بيرسنت": 0, "برسنت": 0, "بالميه": 0, "%": 0}


def spoken_number(text):
    """«١٢» / «12» / «اثنعش» / «ثلاثه عشر» / «خمسه وعشرين» / «ميه وعشرين» -> رقم، وإلا None."""
    n = norm(text)
    m = re.fullmatch(r"(?:رقم\s+)?(\d{1,4})", n)
    if m:
        return int(m.group(1))
    n = re.sub(r"^رقم\s+", "", n)
    words = [w[1:] if w.startswith("و") and len(w) > 2 and w[1:] in {**_ONES, **_TENS, **_HUND} else w
             for w in n.split()]
    # «وانا هاندرد» = قوقل سمع «وان هاندرد»
    words = ["وان" if w in ("انا", "وانا", "ون", "وون") and i + 1 < len(words) and
             words[i + 1] in ("هاندرد", "هندرد", "هاندريد", "hundred") else w for i, w in enumerate(words)]
    if not words:
        return None
    total, i, used = 0, 0, False
    while i < len(words):
        w = words[i]
        if w in _HUND:
            total += _HUND[w]
        elif w in _TEENS:
            total += _TEENS[w]
        elif w in _TENS:
            total += _TENS[w]
        elif w in _ONES:
            val = _ONES[w]
            if i + 1 < len(words) and words[i + 1] in ("عشر", "عشره") and val < 10:
                val += 10
                i += 1
            total += val
        elif w in _EN:
            v = _EN[w]
            if v == 100 and total and total < 10:
                total = total * 100  # «وان هاندرد» = 100
            else:
                total += v
        else:
            return None
        used = True
        i += 1
    return total if used else None


# ================================================================ mouse
class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def cursor_pos():
    p = _POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def move_to(x, y):
    ctypes.windll.user32.SetCursorPos(int(x), int(y))


_BTN = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}


def click(x=None, y=None, button="left", double=False):
    if x is not None:
        move_to(x, y)
        time.sleep(0.05)
    down, up = _BTN[button]
    for _ in range(2 if double else 1):
        ctypes.windll.user32.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.03)
        ctypes.windll.user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.06)


def vk_tap(vk):
    """يضغط زر بالكود حقه، بغض النظر عن لغة الكيبورد (عربي/إنجليزي)."""
    user32 = ctypes.windll.user32
    sc = user32.MapVirtualKeyW(vk, 0)
    user32.keybd_event(vk, sc, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk, sc, 0x0002, 0)


def mouse_down():
    ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)


def mouse_up():
    ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)


def move_by(dx, dy):
    x, y = cursor_pos()
    move_to(x + dx, y + dy)


def scroll(clicks, horizontal=False):
    """clicks > 0 = فوق (أو يمين)."""
    x, y = cursor_pos()
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    # نحط الماوس وسط النافذة اللي قدامك عشان السكرول يروح لها
    r = _rect(hwnd)
    if r and not (r[0] <= x <= r[2] and r[1] <= y <= r[3]):
        move_to((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
    flag = 0x01000 if horizontal else 0x0800
    step = 1 if clicks > 0 else -1
    for _ in range(abs(int(clicks))):
        ctypes.windll.user32.mouse_event(flag, 0, 0, 120 * step, 0)
        time.sleep(0.015)


def _rect(hwnd):
    from ctypes import wintypes
    r = wintypes.RECT()
    if not hwnd or not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.left, r.top, r.right, r.bottom


# ================================================================ monitors (physical pixels)
def monitors_full():
    """[(device_name, (left, top, right, bottom), (work rect))] بالبكسل الحقيقي."""
    from ctypes import wintypes
    user32 = ctypes.windll.user32

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]
    out = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, _hdc, _r, _lp):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            m, w = mi.rcMonitor, mi.rcWork
            out.append((mi.szDevice, (m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom)))
        return True
    user32.EnumDisplayMonitors(None, None, PROC(cb), 0)
    return out


def monitor_of_point(x, y):
    mons = monitors_full()
    for dev, r, w in mons:
        if r[0] <= x < r[2] and r[1] <= y < r[3]:
            return dev, r, w
    return mons[0] if mons else ("", (0, 0, 1920, 1080), (0, 0, 1920, 1040))


def active_monitor():
    """الشاشة اللي فيها النافذة اللي قدامك (أو الماوس)."""
    r = _rect(ctypes.windll.user32.GetForegroundWindow())
    if r:
        return monitor_of_point((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
    return monitor_of_point(*cursor_pos())


# ================================================================ clickable things (UI Automation)
_UIA_PS = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$ae = [System.Windows.Automation.AutomationElement]
$ct = [System.Windows.Automation.ControlType]
$root = $ae::FromHandle([IntPtr]::new(__HWND__))
$types = @($ct::Button, $ct::Hyperlink, $ct::MenuItem, $ct::TabItem, $ct::ListItem, $ct::CheckBox,
           $ct::RadioButton, $ct::ComboBox, $ct::TreeItem, $ct::Edit, $ct::SplitButton, $ct::DataItem)
$conds = @()
foreach ($t in $types) { $conds += New-Object System.Windows.Automation.PropertyCondition($ae::ControlTypeProperty, $t) }
$or = New-Object System.Windows.Automation.OrCondition($conds)
$vis = New-Object System.Windows.Automation.PropertyCondition($ae::IsOffscreenProperty, $false)
$cond = New-Object System.Windows.Automation.AndCondition($or, $vis)
$els = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
$n = 0
foreach ($e in $els) {
  try {
    $c = $e.Current
    $r = $c.BoundingRectangle
    if ($r.Width -lt 4 -or $r.Height -lt 4 -or [double]::IsInfinity($r.X)) { continue }
    $name = ($c.Name -replace "[\t\r\n]+", " ").Trim()
    if ($name.Length -gt 80) { $name = $name.Substring(0, 80) }
    "{0}`t{1}`t{2}`t{3}`t{4}`t{5}" -f [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height, $c.ControlType.ProgrammaticName.Replace('ControlType.', ''), $name
    $n++
    if ($n -ge 350) { break }
  } catch {}
}
"""


def _ps(script, timeout=20):
    script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n" + script
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=CREATE_NO_WINDOW, timeout=timeout)
    return r.stdout or ""


def clickables(hwnd=None):
    """الأشياء اللي تنضغط في النافذة اللي قدامك: [(x, y, w, h, type, name)] بالبكسل الحقيقي."""
    if sys.platform != "win32":
        return []
    hwnd = hwnd or ctypes.windll.user32.GetForegroundWindow()
    if not hwnd:
        return []
    try:
        out = _ps(_UIA_PS.replace("__HWND__", str(int(hwnd))), timeout=25)
    except subprocess.TimeoutExpired:
        raise VAError("النافذة هذي كبيرة وأخذت وقت طويل — جرّب «الشبكة» بدالها")
    items, seen = [], set()
    win = _rect(hwnd)
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        try:
            x, y, w, h = (int(v) for v in parts[:4])
        except ValueError:
            continue
        if win and (x + w < win[0] or y + h < win[1] or x > win[2] or y > win[3]):
            continue
        key = (x // 4, y // 4, w // 4, h // 4)
        if key in seen:
            continue
        seen.add(key)
        items.append((x, y, w, h, parts[4], parts[5]))
    return items


_TYPE_WORDS = r"(?:ال)?(?:زر|زرار|بوتون|رابط|لينك|خيار|تاب|قائمه|القائمه|ايقونه|اسم)"


def click_by_name(spoken, button="left", double=False):
    """«اضغط على Play» — يدوّر على اسم الزر في النافذة اللي قدامك ويضغطه."""
    from .textnorm import to_latin
    target = re.sub(r"^" + _TYPE_WORDS + r"\s+", "", norm(spoken)).strip()
    if not target:
        raise VAError("وش أضغط؟ قل مثلاً «اضغط على Play»")
    items = [i for i in clickables() if i[5]]
    if not items:
        raise VAError("ما لقيت أزرار أقدر أقراها في النافذة هذي — قل «ورني الأرقام» أو «الشبكة»")
    alts = {target}
    lat = to_latin(target) if re.search(r"[\u0600-\u06FF]", target) else ""
    if lat:
        alts.add(lat)
    best, best_s = None, 0.0
    for it in items:
        name = norm(it[5])
        for t in alts:
            if not t:
                continue
            s = similarity(t, name)
            if name == t:
                s = 1.0
            elif name.startswith(t) or t in name.split():
                s = max(s, 0.9)
            elif t in name:
                s = max(s, 0.8)
            # الأزرار أولى من نص طويل
            s -= 0.04 if it[4] in ("ListItem", "DataItem", "TreeItem") else 0
            if s > best_s:
                best, best_s = it, s
    if not best or best_s < 0.62:
        names = "، ".join(sorted({i[5] for i in items if len(i[5]) < 25})[:8])
        raise VAError(f"ما لقيت «{spoken}» في النافذة هذي" + (f" — اللي لقيته: {names}" if names else ""))
    x, y, w, h = best[:4]
    click(x + w // 2, y + h // 2, button=button, double=double)
    return best[5]


# ================================================================ windows: arrange / close others
def arrange(hwnd, where):
    """where: left / right / top / bottom / full / center."""
    user32 = ctypes.windll.user32
    r = _rect(hwnd)
    if not r:
        raise VAError("ما لقيت النافذة")
    _dev, _mon, work = monitor_of_point((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
    L, T, R, B = work
    W, H = R - L, B - T
    if where == "full":
        user32.ShowWindow(hwnd, 3)
        return
    user32.ShowWindow(hwnd, 9)
    rect = {"left": (L, T, W // 2, H), "right": (L + W // 2, T, W - W // 2, H),
            "top": (L, T, W, H // 2), "bottom": (L, T + H // 2, W, H - H // 2),
            "center": (L + W // 6, T + H // 8, W * 2 // 3, H * 3 // 4)}[where]
    user32.SetWindowPos(hwnd, 0, rect[0], rect[1], rect[2], rect[3], 0x0004 | 0x0040)


def close_all_except(keep_names):
    """يسكّر نوافذ البرامج (بطريقة نظيفة) إلا اللي تبيها وK7 نفسه."""
    from .system import PROTECTED_PROCS, _top_windows, app_score
    me = os.path.basename(sys.executable).lower()
    keep_names = [k for k in keep_names if k]
    closed = set()
    for hwnd, title, exe in _top_windows():
        stem = os.path.splitext(exe)[0].lower()
        if not exe or stem in PROTECTED_PROCS or exe.lower() in (me, "explorer.exe", "python.exe", "pythonw.exe") \
                or "k7" in stem or "claude" in stem:
            continue
        if any(app_score(k, stem) >= 0.66 or app_score(k, title) >= 0.7 for k in keep_names):
            continue
        ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        closed.add(stem)
    return sorted(closed)


# ================================================================ files
def empty_recycle_bin():
    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND — التأكيد يصير من البرنامج قبلها
    res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    if res not in (0, -2147418113):  # E_UNEXPECTED = السلة فاضية أصلاً
        raise VAError("ما قدرت أفضّي السلة")


def open_recycle_bin():
    os.startfile("shell:RecycleBinFolder")


def latest_download(open_it=True):
    from .system import known_folder
    folder = known_folder("Downloads")
    best, best_t = None, 0
    try:
        for e in os.scandir(folder):
            if e.is_file() and not e.name.lower().endswith((".crdownload", ".part", ".tmp", ".ini")):
                t = e.stat().st_mtime
                if t > best_t:
                    best, best_t = e.path, t
    except OSError:
        pass
    if not best:
        raise VAError("ما فيه ملفات في التنزيلات")
    if open_it:
        os.startfile(best)
    return os.path.basename(best)


def find_file(spoken, limit_secs=6.0):
    """يدوّر في سطح المكتب والتنزيلات والمستندات والصور والفيديو والموسيقى."""
    from .system import _compact, app_score, known_folder
    roots = [known_folder(n) for n in ("Desktop", "Downloads", "Documents", "Pictures", "Videos", "Music")]
    target = norm(spoken)
    t_c = _compact(target)
    best, best_s = None, 0.0
    end = time.time() + limit_secs
    for root in roots:
        stack = [(root, 0)]
        while stack and time.time() < end:
            path, depth = stack.pop()
            try:
                entries = list(os.scandir(path))
            except OSError:
                continue
            for e in entries:
                if e.name.startswith((".", "$")) or e.name in ("node_modules", "AppData", "__pycache__"):
                    continue
                stem = os.path.splitext(e.name)[0]
                s = max(similarity(target, norm(stem)), app_score(spoken, stem))
                if t_c and t_c in _compact(stem):
                    s = max(s, 0.85)
                if s > best_s:
                    best, best_s = e.path, s
                if e.is_dir(follow_symlinks=False) and depth < 4:
                    stack.append((e.path, depth + 1))
    if best and best_s >= 0.66:
        subprocess.Popen(["explorer", "/select,", best])
        return os.path.basename(best)
    # ما لقيناه: نفتح بحث ويندوز
    os.startfile(f"search-ms:query={spoken}")
    return None


def rename_selected(new_name):
    from .system import _keys, type_text
    _keys("f2")
    time.sleep(0.35)
    _keys("ctrl+a")
    type_text(new_name)
    time.sleep(0.1)
    _keys("enter")


# ================================================================ screen / system status
def monitors_off():
    # بعد ثانية عشان حركة الماوس/الكلام ما ترجّعها على طول
    time.sleep(1.0)
    ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)


def _cpu_times():
    from ctypes import wintypes
    idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))

    def v(ft):
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
    return v(idle), v(kern), v(user)


def system_status():
    from ctypes import wintypes

    class MEMSTAT(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    ms = MEMSTAT()
    ms.dwLength = ctypes.sizeof(MEMSTAT)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    i1, k1, u1 = _cpu_times()
    time.sleep(0.6)
    i2, k2, u2 = _cpu_times()
    busy = (k2 - k1) + (u2 - u1)
    cpu = 0 if busy <= 0 else max(0, min(100, round(100 * (busy - (i2 - i1)) / busy)))
    total_gb = ms.ullTotalPhys / 2 ** 30
    used_gb = (ms.ullTotalPhys - ms.ullAvailPhys) / 2 ** 30
    top = top_memory_process()
    return {"cpu": cpu, "ram_pct": ms.dwMemoryLoad, "ram_used": used_gb, "ram_total": total_gb, "top": top}


def top_memory_process():
    """أكثر برنامج ياكل رام (نجمع كل عمليات نفس البرنامج، مثل كروم)."""
    import csv
    import io
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                         creationflags=CREATE_NO_WINDOW, errors="replace").stdout
    sums = {}
    for row in csv.reader(io.StringIO(out)):
        if len(row) < 5:
            continue
        name = row[0]
        kb = re.sub(r"[^\d]", "", row[4])
        if not kb:
            continue
        low = name.lower()
        if low in ("memory compression", "system", "registry", "vmmem", "svchost.exe", "dwm.exe"):
            continue
        sums[name] = sums.get(name, 0) + int(kb)
    if not sums:
        return None
    name, kb = max(sums.items(), key=lambda kv: kv[1])
    return os.path.splitext(name)[0], kb / 1024 / 1024


def ping_ms(host="1.1.1.1", port=443, tries=3):
    """وقت الاتصال بالإنترنت (تقريب للبنق) بدون ما نعتمد على لغة ويندوز."""
    times = []
    for _ in range(tries):
        t0 = time.perf_counter()
        try:
            s = socket.create_connection((host, port), timeout=3)
            s.close()
            times.append((time.perf_counter() - t0) * 1000)
        except OSError:
            pass
    if not times:
        raise VAError("ما فيه اتصال بالإنترنت")
    return round(min(times))


# ================================================================ video in front of you
_VIDEO_TITLES = re.compile(r"(youtube|twitch|netflix|kick|shahid|شاهد|vimeo|tiktok|prime video|disney|"
                           r"crunchyroll|anime|vlc|media player|movies & tv|افلام|osn|ستارزبلاي|starzplay)", re.I)
_PLAYERS = ("vlc.exe", "mpc-hc64.exe", "mpc-hc.exe", "mpc-be64.exe", "potplayermini64.exe", "potplayer.exe",
            "wmplayer.exe", "microsoft.media.player.exe", "video.ui.exe", "mpv.exe")
_BROWSERS = ("chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vivaldi.exe", "arc.exe",
             "operagx.exe", "yandex.exe")


def video_window():
    """النافذة اللي فيها الفيديو: اللي قدامك لو متصفح/مشغل، وإلا أقرب نافذة فيها يوتيوب/تويتش…"""
    from .system import _top_windows
    wins = _top_windows()
    fg = ctypes.windll.user32.GetForegroundWindow()
    for hwnd, title, exe in wins:
        if hwnd == fg and (exe in _PLAYERS or exe in _BROWSERS):
            return hwnd, title, exe
    for hwnd, title, exe in wins:
        if exe in _PLAYERS or (exe in _BROWSERS and _VIDEO_TITLES.search(title or "")):
            return hwnd, title, exe
    for hwnd, title, exe in wins:
        if exe in _BROWSERS:
            return hwnd, title, exe
    raise VAError("ما لقيت فيديو مفتوح")


def video_control(op, value=None):
    """op: fullscreen / exit_fullscreen / pause / play / toggle / volume_set / volume_up / volume_down / mute."""
    from . import audio_apps
    from .system import _keys, focus_window
    hwnd, title, exe = video_window()
    stem = os.path.splitext(exe)[0]
    if op in ("volume_set", "volume_up", "volume_down", "mute", "unmute"):
        if op == "volume_set":
            return audio_apps.change(stem, absolute=max(0, min(100, int(value))))
        if op == "mute":
            return audio_apps.change(stem, mute=True)
        if op == "unmute":
            return audio_apps.change(stem, mute=False)
        return audio_apps.change(stem, delta=(10 if op == "volume_up" else -10) * int(value or 1))
    if not focus_window(hwnd):
        raise VAError("ما قدرت أجيب الفيديو قدام")
    time.sleep(0.15)
    is_yt = bool(re.search(r"youtube", title or "", re.I))
    # نضغط بكود الزر نفسه: لو الكيبورد عربي، «f» تطلع «ب» واليوتيوب ما يفهمها
    if op == "fullscreen":
        vk_tap(0x46)  # F
    elif op == "exit_fullscreen":
        vk_tap(0x1B)  # Esc
    elif op in ("pause", "play", "toggle"):
        vk_tap(0x4B if is_yt else 0x20)  # K / Space
    return (title or stem)[:60]
