"""Turns a spoken command (after the wake word) into an Action."""
import re
from dataclasses import dataclass, field

from . import system as _system
from .textnorm import (best_match, first_number, norm, norm_map, parse_duration,
                       similarity, strip_numbers_and_units)

DANGEROUS = {"ban", "timeout", "raid", "ad"}

GROUP_OF = {
    "chat": "chat", "title": "title", "category": "category", "clip": "clip", "marker": "marker",
    "poll": "poll", "prediction": "prediction",
    "slow": "chat_modes", "followers": "chat_modes", "subs": "chat_modes", "emotes": "chat_modes",
    "timeout": "moderation", "ban": "moderation", "unban": "moderation",
    "raid": "raid", "ad": "ad", "shoutout": "shoutout", "read_chat": "read_chat",
    "scene": "scene", "hide": "source", "show": "source", "mute": "audio", "unmute": "audio",
    "record_start": "record", "record_stop": "record", "record_toggle": "record",
    "replay": "replay", "youtube": "youtube", "spotify": "spotify",
    "volume_up": "volume", "volume_down": "volume", "volume_mute": "volume",
    "media_pause": "media", "media_next": "media", "media_prev": "media",
    "open_app": "open_app", "screenshot": "screenshot",
    "counter_inc": "counter", "counter_dec": "counter", "counter_reset": "counter",
    "counter_get": "counter", "timer_start": "timer", "timer_stop": "timer",
    "macro": "macro", "wait": "macro", "say": "macro", "error": None,
    "open_any": "open_app", "website": "open_app", "close_app": "pc_close",
    "search_google": "web_search", "search_youtube": "web_search",
    "type_text": "keyboard", "press_key": "keyboard", "window": "windows", "power": "power",
    "undo": None, "close_last": None, "close_folder": "pc_close", "close_procs": "pc_close",
    "close_tab_browser": "windows", "close_tabs": "windows", "tab_index": "windows",
    "reopen_tabs": "windows", "move_window": "windows", "game": "open_app", "window_app": "windows",
    "restart_self": None, "sequence": None,
    "app_volume": "volume", "discord": "audio", "reminder": "timer", "reminders_list": "timer",
    "reminders_clear": "timer", "time_now": None, "date_now": None, "nvidia_replay": "replay",
}

INTERNAL_LABELS = {"undo": "تراجع عن آخر أمر", "close_last": "سكّر آخر شي فتحته", "close_folder": "سكّر المجلد",
                   "close_procs": "سكّر البرنامج", "close_tab_browser": "سكّر تاب المتصفح",
                   "close_tabs": "سكّر صفحات", "reopen_tabs": "رجّع الصفحات المسكّرة",
                   "move_window": "انقل للشاشة", "game": "شغّل لعبة", "window_app": "النافذة", "sequence": "أوامر",
                   "app_volume": "صوت برنامج", "discord": "الديسكورد", "reminder": "ذكّرني",
                   "reminders_list": "التذكيرات", "reminders_clear": "إلغاء التذكيرات", "time_now": "كم الساعة",
                   "date_now": "التاريخ", "nvidia_replay": "احفظ آخر لقطة (NVIDIA)"}

# وصف كل نوع (يستخدم في محرر الماكرو والإشعارات)
ACTION_SPECS = {
    "chat": ("اكتب في الشات", [("message", "الرسالة")]),
    "title": ("غيّر العنوان", [("title", "العنوان")]),
    "category": ("غيّر اللعبة", [("name", "اسم اللعبة")]),
    "clip": ("سوّ كليب", []),
    "marker": ("حط ماركر", [("description", "وصف (اختياري)")]),
    "poll": ("تصويت", [("title", "السؤال"), ("choices", "الخيارات (افصلها بفاصلة ,)")]),
    "prediction": ("توقّع", [("title", "السؤال"), ("choices", "الخيارات (افصلها بفاصلة ,)")]),
    "slow": ("سلو مود", [("on", "تشغيل؟ (نعم/لا)"), ("seconds", "الثواني")]),
    "followers": ("وضع المتابعين", [("on", "تشغيل؟ (نعم/لا)"), ("minutes", "الدقائق")]),
    "subs": ("وضع المشتركين", [("on", "تشغيل؟ (نعم/لا)")]),
    "emotes": ("وضع الإيموت", [("on", "تشغيل؟ (نعم/لا)")]),
    "timeout": ("تايم أوت", [("user", "اسم الشخص"), ("seconds", "الثواني")]),
    "ban": ("بان", [("user", "اسم الشخص")]),
    "unban": ("فك البان", [("user", "اسم الشخص")]),
    "raid": ("رِيد", [("user", "القناة")]),
    "ad": ("إعلان", [("seconds", "المدة بالثواني")]),
    "shoutout": ("شاوت أوت", [("user", "القناة")]),
    "read_chat": ("اقرأ الشات", [("count", "عدد الرسائل")]),
    "scene": ("حوّل المشهد", [("target", "المشهد")]),
    "hide": ("اخفِ سورس", [("target", "السورس")]),
    "show": ("أظهر سورس", [("target", "السورس")]),
    "mute": ("اكتم", [("target", "الصوت (فاضي = المايك)")]),
    "unmute": ("فك الكتم", [("target", "الصوت (فاضي = المايك)")]),
    "record_start": ("ابدأ التسجيل", []),
    "record_stop": ("وقّف التسجيل", []),
    "record_toggle": ("شغّل/وقّف التسجيل", []),
    "replay": ("احفظ الريبلاي", []),
    "youtube": ("شغّل يوتيوب", [("query", "البحث")]),
    "spotify": ("شغّل سبوتيفاي", [("query", "البحث")]),
    "volume_up": ("علّ صوت الجهاز", [("steps", "الدرجات")]),
    "volume_down": ("وطّ صوت الجهاز", [("steps", "الدرجات")]),
    "volume_mute": ("اكتم صوت الجهاز", []),
    "media_pause": ("إيقاف/تشغيل الميديا", []),
    "media_next": ("الأغنية التالية", []),
    "media_prev": ("الأغنية السابقة", []),
    "open_app": ("افتح برنامج", [("name", "اسم البرنامج")]),
    "screenshot": ("سكرين شوت", []),
    "counter_inc": ("زِد عداد", [("name", "العداد"), ("amount", "الكمية")]),
    "counter_dec": ("نقّص عداد", [("name", "العداد"), ("amount", "الكمية")]),
    "counter_reset": ("صفّر عداد", [("name", "العداد")]),
    "counter_get": ("كم العداد", [("name", "العداد")]),
    "timer_start": ("مؤقت", [("seconds", "الثواني")]),
    "timer_stop": ("وقّف المؤقت", []),
    "say": ("قل بصوت", [("text", "الكلام")]),
    "open_any": ("افتح", [("name", "البرنامج / الموقع / المجلد")]),
    "website": ("افتح موقع", [("url", "الرابط")]),
    "close_app": ("سكّر برنامج", [("name", "البرنامج")]),
    "search_google": ("ابحث في قوقل", [("query", "البحث")]),
    "search_youtube": ("ابحث في يوتيوب", [("query", "البحث")]),
    "type_text": ("اكتب بالكيبورد", [("text", "النص")]),
    "press_key": ("اضغط زر", [("keys", "الزر (مثال: enter أو ctrl+c)")]),
    "window": ("النافذة", [("action", "minimize / maximize / switch / desktop / close_window / close_tab / new_tab / next_tab / refresh / fullscreen")]),
    "power": ("الجهاز", [("action", "lock / shutdown / restart / abort / sleep")]),
    "wait": ("انتظر", [("seconds", "الثواني")]),
}


@dataclass
class Action:
    kind: str
    params: dict = field(default_factory=dict)
    label: str = ""
    dangerous: bool = False

    @property
    def group(self):
        return GROUP_OF.get(self.kind)

    def __post_init__(self):
        if not self.dangerous:
            self.dangerous = self.kind in DANGEROUS
        if not self.label:
            self.label = describe(self.kind, self.params)


def describe(kind, p):
    base = ACTION_SPECS.get(kind, (kind, []))[0]
    if kind == "error":
        return p.get("message", "خطأ")
    if kind == "macro":
        return f"ماكرو: {p.get('name', '')}"
    if kind in INTERNAL_LABELS:
        name = p.get("name")
        return INTERNAL_LABELS[kind] + (f": {name}" if name else "")
    if kind == "window":
        return WINDOW_LABELS.get(p.get("action"), "النافذة")
    if kind == "power":
        return POWER_LABELS.get(p.get("action"), "الجهاز")
    if kind == "open_any":
        return f"افتح: {p.get('name', '')}"
    if kind == "timer_start":
        secs = int(p.get("seconds", 0) or 0)
        m, s = divmod(secs, 60)
        return f"مؤقت {m} دقيقة" + (f" و {s} ثانية" if s else "") if m else f"مؤقت {s} ثانية"
    extra = [str(v) for k, v in p.items() if v not in ("", None) and k not in ("on",)]
    if kind in ("slow", "followers", "subs", "emotes"):
        base += " (تشغيل)" if p.get("on", True) else " (إطفاء)"
    return base + (": " + " | ".join(extra) if extra else "")


WINDOW_LABELS = {"minimize": "صغّر النافذة", "maximize": "كبّر النافذة", "switch": "بدّل النافذة (Alt+Tab)",
                 "desktop": "سطح المكتب", "close_window": "سكّر النافذة", "close_tab": "سكّر التاب",
                 "new_tab": "تاب جديد", "next_tab": "التاب اللي بعده", "refresh": "تحديث الصفحة",
                 "fullscreen": "ملء الشاشة"}
POWER_LABELS = {"lock": "قفل الجهاز", "shutdown": "طفي الجهاز (بعد دقيقة)", "restart": "ريستارت للجهاز (بعد دقيقة)",
                "abort": "إلغاء الطفي/الريستارت", "sleep": "نوم الجهاز"}

# ------------------------------------------------------------------ helpers
OFF_RE = re.compile(r"(?:^|\s)(?:طف|طفي|اطفي|اطف|وقف|وقفي|سكر|الغ|الغي|شيل|بطل|اقفل|"
                    r"off|disable|stop|remove|turn off)(?:\s|$)")
MIC_WORDS = {"مايك", "المايك", "ميك", "الميك", "مايكروفون", "المايكروفون", "صوتي", "mic",
             "microphone", "المايك حقي", "مايكي"}
CHOICE_SPLIT = re.compile(r"\s*(?:\s(?:ولا|والا|او|أو|اول|ولّا|or|vs|versus|ضد)\s|[,،/]|\s-\s)\s*")


COMMAND_VERBS = {"افتح", "افتحي", "شغل", "شغلي", "سكر", "سكري", "قفل", "اقفل", "انقل", "نقل", "حط", "خل", "خلي",
                 "صغر", "كبر", "اكتب", "اضغط", "ابحث", "دور", "روح", "حول", "وطي", "علي", "ارفع", "اكتم", "فك",
                 "زد", "زود", "نقص", "ذكرني", "جيب", "طلع", "رجع", "العب", "ابي", "سوي", "سو", "غير", "بدل",
                 "اخف", "اظهر", "ودي", "خذني", "انقلني", "وديني", "حولني", "مؤقت", "موقت", "كم"}
SEPARATORS = {"ثم", "بعدين", "وبعدين", "وبعدها", "بعدها", "وبعد", "and", "then"}
NO_SPLIT_KINDS = {"chat", "type_text", "title"}


def split_commands(text):
    """«افتح ديسكورد وشغل سبوتيفاي ثم انقل كروم للشاشه الثانيه» -> three commands (original wording kept)."""
    n, idx = norm_map(text or "")
    toks = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", n)]
    cuts = []  # (end_of_previous_in_norm, start_of_next_in_norm)
    for i, (st, en, tok) in enumerate(toks):
        if i == 0:
            continue
        nxt = toks[i + 1][2] if i + 1 < len(toks) else ""
        if tok in SEPARATORS and nxt:
            cuts.append((st, toks[i + 1][0]))
        elif tok == "و" and nxt in COMMAND_VERBS:
            cuts.append((st, toks[i + 1][0]))
        elif tok.startswith("و") and tok[1:] in COMMAND_VERBS:
            cuts.append((st, st + 1))
    if not cuts:
        return [text]
    parts, prev = [], 0
    for end_n, start_n in cuts:
        parts.append(text[idx[prev]:idx[end_n]] if prev < len(idx) else "")
        prev = start_n
    parts.append(text[idx[prev]:] if prev < len(idx) else "")
    return [p.strip(" ،,.") for p in parts if p.strip(" ،,.")]


def _yes(v):
    return str(v).strip().lower() not in ("لا", "no", "false", "0", "off", "")


def split_choices(body: str):
    title = None
    for sep in ("؟", "?", ":"):
        if sep in body:
            t, rest = body.split(sep, 1)
            if rest.strip():
                title, body = t.strip() + "؟", rest.strip()
            break
    b = body.strip()
    if b.startswith("بين "):
        b = b[4:]
    parts = [p.strip(" .") for p in CHOICE_SPLIT.split(b) if p and p.strip(" .")]
    if len(parts) < 2 and " و" in b:
        a, c = b.split(" و", 1)
        parts = [a.strip(), c.strip()]
    return title, parts


class Parser:
    def __init__(self, cfg, obs_cache=None):
        self.cfg = cfg
        self.obs_cache = obs_cache or {}

    # ---------------------------------------------------- name resolution
    def scene_options(self):
        opts = {s: [] for s in self.obs_cache.get("scenes", [])}
        for real, al in (self.cfg.get("scene_aliases") or {}).items():
            opts.setdefault(real, []).extend(al)
        return opts

    def source_options(self):
        opts = {s: [] for s in self.obs_cache.get("sources", [])}
        for real, al in (self.cfg.get("source_aliases") or {}).items():
            opts.setdefault(real, []).extend(al)
        return opts

    def audio_options(self):
        opts = {s: [] for s in self.obs_cache.get("audio", [])}
        for real, al in (self.cfg.get("audio_aliases") or {}).items():
            opts.setdefault(real, []).extend(al)
        return opts

    def counter_options(self):
        return {k: v.get("aliases", []) for k, v in (self.cfg.get("counters") or {}).items()}

    def app_options(self):
        return {k: [] for k in (self.cfg.get("apps") or {}).keys()}

    @staticmethod
    def _variants(target):
        t = norm(target)
        out = [t]
        for pre, rep in (("لل", "ال"), ("ل", ""), ("ع", ""), ("ب", "")):
            if t.startswith(pre) and len(t) > len(pre) + 2:
                out.append(rep + t[len(pre):])
        for pre in ("مشهد ", "سين ", "شاشه ", "scene "):
            if t.startswith(pre):
                out.append(t[len(pre):])
        return out

    def match_in(self, target, options, threshold=0.72):
        best, score = None, 0.0
        for v in self._variants(target):
            b, s = best_match(v, options, threshold=0)
            if s > score:
                best, score = b, s
        return (best, score) if score >= threshold else (None, score)

    # ---------------------------------------------------- main
    def parse(self, text: str):
        n, idx = norm_map(text or "")
        if not n:
            return None

        def tail(m, g=1):
            start = m.start(g)
            if start < 0 or start >= len(idx):
                return ""
            return text[idx[start]:].strip(" .،,!")

        for rule in self.RULES:
            act = rule(self, n, text, tail)
            if act is not None:
                return act
        return None

    # ---------------------------------------------------- rules
    def r_macro_exact(self, n, text, tail):
        m = re.match(r"^(?:شغل |نفذ |run )?(?:ال)?(?:ماكرو|macro)\s+(.+)$", n)
        key = m.group(1) if m else n
        threshold = 0.75 if m else 0.88
        best, best_s = None, 0.0
        for mac in self.cfg.get("macros") or []:
            for t in [mac.get("name", "")] + list(mac.get("triggers") or []):
                s = similarity(key, t)
                if s > best_s:
                    best, best_s = mac, s
        if best and best_s >= threshold:
            steps = best.get("steps") or []
            dangerous = any(s.get("kind") in DANGEROUS for s in steps)
            return Action("macro", {"name": best.get("name", "")}, dangerous=dangerous)
        return None

    ORDINALS = {"الاولي": 1, "اولي": 1, "الاول": 1, "اول": 1, "الثانيه": 2, "ثانيه": 2, "الثاني": 2, "ثاني": 2,
                "الثالثه": 3, "ثالثه": 3, "الثالث": 3, "ثالث": 3, "الرابعه": 4, "رابعه": 4, "الرابع": 4,
                "الخامسه": 5, "خامسه": 5, "الخامس": 5, "السادسه": 6, "سادسه": 6, "السادس": 6,
                "السابعه": 7, "سابعه": 7, "السابع": 7, "الثامنه": 8, "ثامنه": 8, "الثامن": 8,
                "التاسعه": 9, "تاسعه": 9, "التاسع": 9, "العاشره": 10, "عاشره": 10, "العاشر": 10,
                "الاخيره": -1, "اخيره": -1, "الاخير": -1, "first": 1, "second": 2, "third": 3, "fourth": 4,
                "fifth": 5, "last": -1}

    def r_reopen(self, n, text, tail):
        starts = re.search(r"^(?:رجع|رجعي|ارجع|افتح|رجعلي|رجع لي|reopen)\s+(?:لي\s+)?(?:(?:ال)?اخر\s+)?(?:ال)?"
                           r"(?:صفحه|صفحات|صفحتين|تاب|تابات|اللي)(?:\s|$)", n)
        bare = re.fullmatch(r"(?:رجع|رجعي|ارجع|رجعلي|رجع لي)\s+(?:لي\s+)?(?:ال)?(?:صفحه|صفحات|صفحتين|تاب|تابات)", n)
        if bare or (starts and re.search(r"(?:قفلت|سكرت|انقفل|تسكر|انسكر|سكرتها|قفلتها|اخر|الاخيره|المسكره|"
                                         r"المقفله|closed)", n)):
            count = first_number(n) or (2 if "صفحتين" in n else ("auto" if re.search(r"(?:صفحات|تابات)", n) else 1))
            if count == "auto":
                return Action("reopen_tabs", {"count": "auto"}, label="رجّع الصفحات اللي تسكّرت")
            return Action("reopen_tabs", {"count": count}, label="رجّع " + ("آخر صفحة مسكّرة" if count == 1
                                                                            else f"آخر {count} صفحات مسكّرة"))
        return None

    def r_move_screen(self, n, text, tail):
        mp = re.search(r"^(?:انقله|انقلها|حطه|حطها|خله|خلها|وده|ودها|نقله|نقلها|حوله|حولها)\s+"
                       r"(?:(?:في|علي|الي|ع)\s+)?(?:لل|ل|ال|بال|ب)?(?:شاشه|مونيتر)(?:\s+(?:ال)?(\S+))?", n)
        if mp:
            n = "انقل النافذه في الشاشه " + (mp.group(1) or "")
        m = re.search(r"^(?:خل|خلي|حط|حطي|انقل|نقل|ودي|ارسل|حول|طلع|move|put|send)\s+(.+?)\s+"
                      r"(?:(?:في|علي|الي|ع|to|on)\s+)?(?:لل|ل|ال|بال|ب)?(?:شاشه|مونيتر|monitor|screen)"
                      r"(?:\s+(?:ال)?(\S+))?", n)
        if not m:
            m = re.search(r"^(?:خل|خلي|حط|انقل|ودي|حول|move)\s+(?:لل|ل|ال)?(?:شاشه|مونيتر|monitor|screen)"
                          r"\s+(?:ال)?(\S+)\s+(.+)$", n)
            if m:
                target, which = m.group(2), m.group(1)
            else:
                # بدون فعل: «كوماند للشاشة الثانية» / «جوجل في الشاشة الأولى»
                m = re.search(r"^(.+?)\s+(?:(?:في|علي|الي|ع|to|on)\s+)?(?:لل|ل|ال|بال|ب)?"
                              r"(?:شاشه|مونيتر|monitor|screen)\s+(?:ال)?(\S+)$", n)
                if not m or re.search(r"(?:صفحه|تاب)", m.group(1)):
                    return None
                target, which = m.group(1), m.group(2)
        else:
            target, which = m.group(1), m.group(2) or ""
        which = norm(which)
        if which in ("يمين", "اليمين", "right"):
            idx = "right"
        elif which in ("يسار", "اليسار", "left", "شمال", "الشمال"):
            idx = "left"
        elif which.isdigit():
            idx = int(which)
        else:
            idx = self.ORDINALS.get(which) or self.ORDINALS.get("ال" + which)
            if idx is None:
                idx = 2  # «انقله للشاشة الثانية» هو الأشهر
        target = re.sub(r"^(?:ال)?(?:برنامج|لعبه)\s+", "", target.strip())
        target = re.sub(r"^(?:لل|ل)(?=\S{3,})", "", target) if target.startswith("ل") and not target.startswith("لعب") else target
        current = target in ("النافذه", "نافذه", "هذا", "هذي", "البرنامج", "الويندو", "window", "this", "ه", "ها")
        where = {"right": "اليمين", "left": "اليسار", -1: "الأخيرة"}.get(idx, str(idx))
        return Action("move_window", {"name": "" if current else target, "index": idx},
                      label=f"انقل {'النافذة' if current else target} للشاشة {where}")

    def r_tab_index(self, n, text, tail):
        if not re.search(r"(?:صفحه|الصفحه|تاب|التاب|تبويب|tab)", n):
            return None
        idx = None
        for w in n.split():
            if w in self.ORDINALS:
                idx = self.ORDINALS[w]
                break
        if idx is None:
            m = re.search(r"(?:صفحه|الصفحه|تاب|التاب|تبويب|tab|رقم)\s+(?:رقم\s+)?(\d+)", n)
            idx = int(m.group(1)) if m else None
        if idx is None or idx == 0:
            return None
        where = "الأخيرة" if idx == -1 else str(idx)
        browser = _system.browser_in_text(n)
        bname = {"chrome": "كروم", "msedge": "إيدج", "opera": "أوبرا", "firefox": "فايرفوكس",
                 "brave": "بريف", "vivaldi": "فيفالدي"}.get(browser, "")
        where += f" في {bname}" if bname else ""
        if re.search(r"(?:^|\s)(?:قفل|اقفل|سكر|سكري|close)(?:ه|ها|ي|لي)?(?:\s|$)", n):
            return Action("tab_index", {"index": idx, "mode": "close", "browser": browser or ""},
                          label=f"سكّر الصفحة {where}")
        if re.search(r"(?:^|\s)(?:روح|رح|روحني|افتح|افتحلي|حول|حولني|حولنا|انتقل|انقل|انقلني|انقلنا|نقلني|نقلنا|"
                     r"ودنا|ودينا|خذنا|"
                     r"ودني|وديني|خذني|"
                     r"اختار|اعرض|وريني|go|switch)(?:\s|$)", n):
            return Action("tab_index", {"index": idx, "mode": "select", "browser": browser or ""},
                          label=f"روح للصفحة {where}")
        if re.match(r"^(?:ال)?(?:صفحه|تاب|تبويب)\s+\S+(?:\s+(?:في|ب|علي)\s+\S+)?$", n):
            return Action("tab_index", {"index": idx, "mode": "select", "browser": browser or ""},
                          label=f"روح للصفحة {where}")
        return None

    def r_close_tabs(self, n, text, tail):
        if not re.search(r"(?:^|\s)(?:قفل|اقفل|سكر|سكري|طفي|close)(?:ه|ها|هم|وا|و|يه|يها|ي|لي)?(?:\s|$)", n):
            return None
        n2 = re.sub(r"(?:في|علي|ب|من)\s+(?:ال)?(?:جوجل|قوقل|كروم|قوقل كروم|المتصفح|chrome|اوبرا|ايدج)", " ", n)
        page_word = re.search(r"(?:صفحه|صفحات|صفحتين|تاب|تابات|تبويب|موقع)", n2) is not None
        table = dict(_system.SITE_TITLES)
        if page_word:
            table.update(_system.SITE_TITLES_AMBIGUOUS)
        best = None
        for key, title in table.items():
            m = re.search(r"(?:^|\s)(?:ال)?" + re.escape(norm(key)) + r"(?:\s|$)", n2)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), key, title)
        if best:
            return Action("close_tabs", {"title": best[2], "name": best[1]})
        return None

    def r_undo(self, n, text, tail):
        verbs = r"(?:تراجع|الغ|الغي|صلح|صلحي|عدل|عدلي|رجع|رجعي|اعكس|undo|كنسل|امسح)"
        if re.search(r"^" + verbs + r"(?:\s+\S+){0,2}?\s+(?:ال)?(?:اخر|اخير)\s+"
                     r"(?:امر|اوامر|شي|حاجه|خطوه|تعديل|حركه|سويته|عملته)", n) or \
                re.fullmatch(r"(?:رجع|ارجع|رجعي|رجعه|رجعها|رجعهم|رجع زي ما كان|رجع مثل ما كان|رجعه زي ما كان|undo|"
                             r"تراجع عنه|الغه|الغيه|اعكسه|صلحه|عدله|الغ اللي سويته|صلح اللي سويته)", n):
            return Action("undo", {})
        return None

    def r_close_it(self, n, text, tail):
        if re.fullmatch(r"(?:قفل|اقفل|سكر|سكري|طلع من|اطلع من|close)(?:ه|ها|هم|وا|و|يه|يها|ي)?"
                        r"(?:\s+(?:لي|الحين|اللي فتحته|اخر شي فتحته|اخر شي|it))?", n) or \
                n in ("close it", "سكرلي ياه"):
            return Action("close_last", {})
        return None

    def r_chat(self, n, text, tail):
        for pat in (r"^(?:اكتب|اكتبي|قل|قول|ارسل|ارسلي|حط)(?:\s+لي)?(?:\s+(?:في|بال|ب|علي|ع))?\s*(?:ال)?شات"
                    r"(?:\s+رساله)?(?:\s+(?:انه|ان))?\s+(.+)$",
                    r"^(?:اكتب|ارسل)\s+(?:ال)?(?:رساله|مسج)(?:\s+(?:في|بال)\s*(?:ال)?شات)?\s+(.+)$",
                    r"^(?:say|write|type|send)(?:\s+(?:in|to))?(?:\s+the)?(?:\s+chat)\s+(.+)$",
                    r"^(?:type|write|say|send)\s+(.+)$"):
            m = re.match(pat, n)
            if m:
                msg = tail(m)
                if msg:
                    return Action("chat", {"message": msg})
        return None

    def r_title(self, n, text, tail):
        for pat in (r"^(?:غير|غيري|بدل|حط|خل|سوي)\s+(?:ال)?عنوان(?:\s+(?:ال)?(?:بث|ستريم))?"
                    r"(?:\s+(?:الي|ل|يكون|يصير|ب))?\s+(.+)$",
                    r"^(?:change|set)(?:\s+the)?(?:\s+stream)?\s+title(?:\s+to)?\s+(.+)$",
                    r"^(?:ال)?عنوان\s+(.+)$"):
            m = re.match(pat, n)
            if m and tail(m):
                return Action("title", {"title": tail(m)})
        return None

    def r_category(self, n, text, tail):
        for pat in (r"^(?:غير|غيري|بدل|حط|خل)\s+(?:ال)?(?:لعبه|كاتيقوري|كاتيجوري|كاتقوري|تصنيف|قسم|قيم|جيم)"
                    r"(?:\s+(?:الي|ل|تكون|تصير|ب))?\s+(.+)$",
                    r"^(?:change|set)(?:\s+the)?\s+(?:game|category)(?:\s+to)?\s+(.+)$"):
            m = re.match(pat, n)
            if m and tail(m):
                return Action("category", {"name": tail(m)})
        return None

    def r_search(self, n, text, tail):
        m = re.match(r"^(?:دور|دوري|ابحث|ابحثي|سيرش|search|قوقل|google)(?:\s+(?:لي|عن|علي|for))*"
                     r"(?:\s+(?:في|ب|علي|ع|on|in)\s*(?:ال)?(قوقل|جوجل|google|يوتيوب|youtube))?"
                     r"(?:\s+(?:عن|علي))?\s+(.+)$", n)
        if m:
            q = tail(m, 2)
            if m.group(1) and m.group(1) in ("يوتيوب", "youtube"):
                return Action("search_youtube", {"query": q})
            return Action("search_google", {"query": q})
        return None

    PLATFORM_AR = {"steam": "ستيم", "ubisoft": "يوبي سوفت", "epic": "إيبك", "battlenet": "باتل نت", "ea": "EA",
                   "rockstar": "روكستار", "riot": "ريوت", "xbox": "إكس بوكس", "app": ""}

    SYSTEM_WORDS = r"(?:ال)?(?:جهاز|كمبيوتر|بيسي|بي سي|pc|computer|سماعات|سماعه)"

    def r_app_volume(self, n, text, tail):
        up = r"(?:علي|عل|ارفع|زيد|زود|كبر|up|raise)"
        down = r"(?:وطي|وط|نزل|خفض|اخفض|قلل|صغر|down|lower)"
        m = re.match(r"^(" + up + "|" + down + r")\s+(?:ال)?صوت\s+(?:ال)?(.+?)(?:\s+(\d+))?$", n)
        if m and not re.fullmatch(self.SYSTEM_WORDS, m.group(2)):
            step = int(m.group(3)) if m.group(3) else 15
            sign = 1 if re.fullmatch(up, m.group(1)) else -1
            return Action("app_volume", {"name": m.group(2), "delta": sign * step},
                          label=("علّ" if sign > 0 else "وطّ") + f" صوت {m.group(2)}")
        m = re.match(r"^(?:خل|خلي|حط|حطي)\s+(?:ال)?صوت\s+(?:ال)?(.+?)\s+(\d+)(?:\s*%)?$", n)
        if m and not re.fullmatch(self.SYSTEM_WORDS, m.group(1)):
            return Action("app_volume", {"name": m.group(1), "absolute": min(100, int(m.group(2)))},
                          label=f"صوت {m.group(1)} على {m.group(2)}%")
        m = re.match(r"^(اكتم|كتم|mute|فك كتم|رجع)\s+(?:ال)?صوت\s+(?:ال)?(.+)$", n)
        if m and not re.fullmatch(self.SYSTEM_WORDS, m.group(2)) and not re.fullmatch(r"(?:ال)?(?:مايك|ميك)", m.group(2)):
            mute = not m.group(1).startswith(("فك", "رجع"))
            return Action("app_volume", {"name": m.group(2), "mute": mute},
                          label=("اكتم" if mute else "رجّع") + f" صوت {m.group(2)}")
        return None

    def r_discord(self, n, text, tail):
        if "ديسكورد" not in n and "discord" not in n and "دسكورد" not in n:
            return None
        if re.search(r"(?:ديفن|دفن|اطرش|طرش|deafen|السماعه|السماعات|اسمع)", n):
            return Action("discord", {"kind": "deafen"}, label="ديفن في الديسكورد")
        if re.search(r"(?:^|\s)(?:اكتم|اكتمني|كتم|ميوت|mute|فك|افتح المايك|فك الكتم|اقفل المايك|سكر المايك)", n) and \
                "صوت" not in n:
            return Action("discord", {"kind": "mute"}, label="كتم/فك المايك في الديسكورد")
        return None

    def r_reminder(self, n, text, tail):
        if re.search(r"^(?:وش|ايش|اعرض|وريني)\s+(?:ال)?تذكيرات", n):
            return Action("reminders_list", {})
        if re.search(r"^(?:الغ|الغي|امسح|احذف)\s+(?:كل\s+)?(?:ال)?تذكيرات", n):
            return Action("reminders_clear", {})
        m = re.match(r"^(?:ذكرني|ذكرنا|نبهني|نبهنا|remind me)\s+(.+)$", n)
        if not m:
            return None
        rest_n = m.group(1)
        at = re.search(r"(?:الساعه|ساعه)\s+(\d{1,2})(?:[:\s](\d{2}))?", rest_n)
        secs = None
        if not at:
            dm = re.search(r"(?:بعد|خلال|in)\s+(.+?)(?=\s+(?:ان|عشان|اني|ب)\s|$)", rest_n)
            secs = parse_duration(dm.group(1) if dm else rest_n, default_unit=60)
        msg = tail(m)
        msg = re.sub(r"(?:بعد|خلال)\s+(?:\d+|\S+)\s*(?:دقيقه|دقيقة|دقايق|دقائق|دقيقتين|ساعه|ساعة|ساعتين|ساعات|ثانيه|ثانية|ثواني|نص ساعه|نص ساعة)?",
                     "", msg).strip()
        msg = re.sub(r"(?:الساعه|الساعة)\s+\d{1,2}(?:[:\s]\d{2})?", "", msg).strip()
        msg = re.sub(r"^(?:ان|أن|اني|إني|عشان|ب)\s+", "", msg).strip() or "تذكير"
        if at:
            return Action("reminder", {"hour": int(at.group(1)), "minute": int(at.group(2) or 0), "text": msg},
                          label=f"ذكّرني الساعة {at.group(1)}" + (f":{at.group(2)}" if at.group(2) else "") + f" — {msg}")
        if not secs:
            return Action("error", {"message": "قل متى أذكّرك (مثال: ذكّرني بعد 10 دقايق أطلع الأكل)"})
        mins = secs // 60
        when = f"{mins} دقيقة" if secs >= 60 else f"{secs} ثانية"
        return Action("reminder", {"seconds": secs, "text": msg}, label=f"ذكّرني بعد {when} — {msg}")

    def r_time(self, n, text, tail):
        if re.fullmatch(r"(?:كم الساعه|الساعه كم|وش الوقت|ايش الوقت|كم الوقت|الوقت كم|what time is it|time)", n):
            return Action("time_now", {})
        if re.fullmatch(r"(?:وش التاريخ|ايش التاريخ|كم التاريخ|التاريخ|وش اليوم|ايش اليوم|اي يوم اليوم|وش تاريخ اليوم|"
                        r"what day is it|date)", n):
            return Action("date_now", {})
        return None

    def r_nvidia(self, n, text, tail):
        if re.search(r"(?:نفيديا|انفيديا|نيفيديا|nvidia|شادوبلاي|shadowplay)", n) or \
                re.search(r"^(?:احفظ|سجل)\s+(?:اخر|آخر)\s+(?:\d+\s+)?(?:ثانيه|ثواني|دقيقه|دقايق|لقطه)", n):
            return Action("nvidia_replay", {})
        return None

    def r_restart_self(self, n, text, tail):
        if re.fullmatch(r"(?:اعد|عيد|سو|سوي)?\s*(?:تشغيل|ريستارت|ري ستارت|تحديث|حدث)\s*(?:نفسك|حالك|البرنامج|لنفسك|"
                        r"لحالك)|(?:ريستارت|حدث|اعد تشغيل) (?:نفسك|حالك)|restart yourself|reload yourself", n):
            return Action("restart_self", {}, label="أعيد تشغيل نفسي")
        return None

    def r_game(self, n, text, tail):
        m = re.match(r"^(?:شغل|شغلي|افتح|افتحي|ابي العب|ابغي العب|ابغى العب|خلني العب|العب|play|launch|run|start)"
                     r"(?:\s+لي)?\s+(.+)$", n)
        if not m:
            return None
        rest = m.group(1)
        platform = _system.platform_in_text(rest)
        is_game = re.match(r"^(?:ال)?لعبه\s+", rest) is not None or \
            re.match(r"^(?:ابي العب|ابغي العب|ابغى العب|خلني العب|العب)\s", n) is not None
        if not is_game and not platform:
            return None
        name = re.sub(r"^(?:ال)?لعبه\s+", "", rest)
        if platform:  # شيل «في يوبي سوفت» / «من ستيم» من الاسم
            for word in sorted(_system.PLATFORM_WORDS, key=len, reverse=True):
                name = re.sub(r"\s*(?:في|من|علي|ع|on|from|ب)?\s*(?:ال)?" + re.escape(norm(word)) + r"(?=\s|$)", "", name)
            name = name.strip()
        if not name:
            return None  # «افتح ستيم» لحالها = افتح برنامج ستيم
        g = _system.find_game(name, platform)
        if not g:
            where = f" في {self.PLATFORM_AR.get(platform, platform)}" if platform else ""
            return Action("error", {"message": f"ما لقيت لعبة اسمها «{name}»{where} — تأكد إنها مثبتة"})
        plat = self.PLATFORM_AR.get(g["platform"], "")
        return Action("game", {"name": g["name"], "target": g["uri"], "platform": g["platform"]},
                      label=f"شغّل {g['name']}" + (f" ({plat})" if plat else ""))

    def r_window_app(self, n, text, tail):
        ops = ((r"^(?:صغر|صغري|نزل|minimize|خبي|اخفي)\s+(?:ال)?(?:لعبه\s+|برنامج\s+)?(.+)$", "minimize"),
               (r"^(?:كبر|كبري|maximize)\s+(?:ال)?(?:لعبه\s+|برنامج\s+)?(.+)$", "maximize"),
               (r"^(?:جيب|طلع|رجع|اعرض|حولني علي|حولني ل|ودني علي|ودني ل)\s+(?:ال)?(?:لعبه\s+|برنامج\s+)?(.+?)\s+(?:قدام|قدامي)$",
                "focus"))
        for pat, op in ops:
            m = re.match(pat, n)
            if m:
                target = m.group(1).strip()
                if re.fullmatch(r"(?:ال)?(?:نافذه|شاشه|ويندو|window|صوت)", target):
                    return None
                label = {"minimize": "صغّر", "maximize": "كبّر", "focus": "جيب قدام"}[op] + f" {target}"
                return Action("window_app", {"name": target, "op": op}, label=label)
        return None

    def r_youtube(self, n, text, tail):
        if re.search(r"(?:^|\s)(?:ال)?(?:يوتيوب|يوتوب|youtube)(?:\s|$)", n) and \
                re.match(r"^(?:شغل|شغلي|شغلنا|حط|حطي|play|ابي|ابغي|افتح|(?:ال)?يوتيوب|youtube)", n):
            filler = {"شغل", "شغلي", "شغلنا", "حط", "حطي", "play", "ابي", "ابغي", "افتح", "لي", "في", "من", "علي",
                      "ع", "on", "from", "مقطع", "المقطع", "فيديو", "الفيديو", "video", "يوتيوب", "اليوتيوب",
                      "يوتوب", "youtube", "حق", "تبع"}
            words = [w for w in text.split() if norm(w) not in filler]
            q = " ".join(words).strip(" .،")
            if not q:
                return Action("website", {"url": "https://www.youtube.com"})
            return Action("youtube", {"query": q})
        return None

    def _old_youtube(self, n, text, tail):
        m = re.match(r"^(?:(?:شغل|شغلي|شغلنا|افتح|حط|play|open)(?:\s+لي)?(?:\s+(?:في|من|علي|ع|on|from))?\s+)?"
                     r"(?:ال)?(?:يوتيوب|يوتوب|youtube|you tube)(?:\s+(?:مقطع|فيديو|video))?\s+(.+)$", n)
        if m:
            return Action("youtube", {"query": tail(m)})
        m = re.match(r"^(?:شغل|شغلي|play)(?:\s+لي)?\s+(?:مقطع|فيديو|video)\s+(.+?)(?:\s+(?:في|من|علي)\s+(?:ال)?يوتيوب)?$", n)
        if m:
            q = re.sub(r"\s+(?:في|من|على|علي)\s+(?:ال)?يوتيوب$", "", tail(m))
            return Action("youtube", {"query": q})
        return None

    def r_type(self, n, text, tail):
        m = re.match(r"^(?:اكتب|اكتبي|type|write)\s+(.+)$", n)
        if m and tail(m):
            return Action("type_text", {"text": tail(m)})
        return None

    def r_press(self, n, text, tail):
        if n in ("انسخ", "الصق", "قص", "تراجع", "حدد الكل", "احفظ"):
            return Action("press_key", {"keys": _system.KEY_NAMES[n]})
        m = re.match(r"^(?:اضغط|اضغطي|دوس|press)(?:\s+(?:علي|ع|زر))*\s+(.+)$", n)
        if m:
            k = m.group(1).strip()
            k = _system.KEY_NAMES.get(k) or _system.KEY_NAMES.get(re.sub(r"^ال", "", k)) or \
                k.replace(" + ", "+").replace(" ", "+")
            if re.search(r"[\u0600-\u06FF]", k):
                return Action("error", {"message": f"ما أعرف الزر «{m.group(1)}» — جرّب: انتر، مسافة، اسكيب، F5…"})
            return Action("press_key", {"keys": k})
        return None

    def r_window(self, n, text, tail):
        if n.startswith(("افتح", "open")):
            return None
        rules = (
            (r"^(?:صغر|صغري|نزل|minimize)(?:\s+(?:ال)?(?:نافذه|شاشه|برنامج|ويندو|window))?$", "minimize"),
            (r"^(?:كبر|كبري|maximize)(?:\s+(?:ال)?(?:نافذه|شاشه|برنامج|ويندو|window))?$", "maximize"),
            (r"(?:فل سكرين|ملء الشاشه|ملئ الشاشه|full ?screen)", "fullscreen"),
            (r"^(?:بدل|غير|switch)\s+(?:ال)?(?:نافذه|برنامج|ويندو|window)$|alt ?tab|الت تاب", "switch"),
            (r"^(?:وريني |روح |رح )?(?:ال)?(?:سطح المكتب|ديسكتوب|desktop)$", "desktop"),
            (r"^(?:سكر|سكري|اقفل|قفل|close)\s+(?:ال)?(?:نافذه|ويندو|window)$", "close_window"),
            (r"^(?:سكر|سكري|اقفل|قفل|close)\s+(?:ال)?(?:تاب|صفحه|tab)$", "close_tab"),
            (r"(?:تاب جديد|افتح تاب|new tab)", "new_tab"),
            (r"(?:التاب الجاي|التاب التالي|التاب اللي بعده|next tab)", "next_tab"),
            (r"^(?:حدث|ريفرش|تحديث|refresh|reload)(?:\s+(?:ال)?(?:صفحه|page))?$", "refresh"),
        )
        for pat, act in rules:
            if re.search(pat, n):
                return Action("window", {"action": act})
        return None

    def r_power(self, n, text, tail):
        dev = r"(?:ال)?(?:جهاز|كمبيوتر|كمبيوترر|بي سي|بيسي|pc|computer)"
        if re.search(r"^(?:الغ|الغي|وقف|كنسل|cancel)\s+(?:ال)?(?:طفي|ايقاف|اطفاء|ريستارت|shutdown|restart)", n):
            return Action("power", {"action": "abort"})
        if re.match(r"^(?:قفل|اقفل|لوك|lock)\s+(?:ال)?(?:جهاز|كمبيوتر|بي سي|بيسي|pc|computer|شاشه)$", n):
            return Action("power", {"action": "lock"})
        if re.search(r"^(?:طف|طفي|اطفي|سكر|shut ?down|شت ?داون)\s+" + dev + "$", n) or n in ("شت داون", "shutdown"):
            return Action("power", {"action": "shutdown"}, dangerous=True)
        if re.search(r"(?:ريستارت|ري ستارت|اعاده تشغيل|restart)(?:\s+" + dev + ")?$", n) and \
                not re.search(r"(?:obs|اوبس|تسجيل)", n):
            return Action("power", {"action": "restart"}, dangerous=True)
        if re.search(r"^(?:نوم|نيم|سليب|sleep)(?:\s+" + dev + ")?$", n):
            return Action("power", {"action": "sleep"}, dangerous=True)
        return None

    def r_close_app(self, n, text, tail):
        if re.fullmatch(r"(?:سكر|سكري|اقفل|اقفلي|قفل|طلع من|اطلع من)\s+(?:ال)?لعبه", n):
            return Action("close_last", {})
        m = re.match(r"^(?:سكر|سكري|اقفل|اقفلي|قفل|طلع من|اطلع من|close|kill|exit)\s+(?:(?:ال)?برنامج\s+|(?:ال)?لعبه\s+)?(.+)$", n)
        if m:
            folder = _system.find_folder(m.group(1))
            if folder:
                return Action("close_folder", {"path": folder, "name": m.group(1).strip()})
            return Action("close_app", {"name": m.group(1).strip()})
        return None

    def r_spotify(self, n, text, tail):
        m = re.match(r"^(?:(?:شغل|شغلي|افتح|حط|play|open)(?:\s+لي)?(?:\s+(?:في|من|علي|ع|on|from))?\s+)?"
                     r"(?:سبوتيفاي|سبوتفاي|سبوتي فاي|spotify)(?:\s+(?:اغنيه|song))?\s+(.+)$", n)
        if m:
            return Action("spotify", {"query": tail(m)})
        m = re.match(r"^(?:شغل|شغلي|play)(?:\s+لي)?\s+(?:اغنيه|الاغنيه|song)\s+(.+)$", n)
        if m:
            return Action("spotify", {"query": tail(m)})
        return None

    def _two_option(self, kind, n, text, tail, pats):
        for pat in pats:
            m = re.match(pat, n)
            if m:
                body = tail(m)
                title, choices = split_choices(body)
                if len(choices) < 2:
                    return Action("error", {"message": "يحتاج خيارين على الأقل (مثال: ماريو ولا سونيك)"})
                if not title:
                    title = (" ولا ".join(choices[:2]) + "؟") if re.search(r"[\u0600-\u06FF]", body) \
                        else (" or ".join(choices[:2]) + "?")
                return Action(kind, {"title": title, "choices": ", ".join(choices)})
        return None

    def r_poll(self, n, text, tail):
        return self._two_option("poll", n, text, tail, (
            r"^(?:سو|سوي|ابدا|افتح|حط|اعمل)?\s*(?:ال)?(?:تصويت|فوت)\s+(.+)$",
            r"^(?:start\s+|make\s+|create\s+)?(?:a\s+)?poll\s+(.+)$"))

    def r_prediction(self, n, text, tail):
        return self._two_option("prediction", n, text, tail, (
            r"^(?:سو|سوي|ابدا|افتح|حط|اعمل)?\s*(?:ال)?(?:توقع|تخمين|بريدكشن|بريديكشن|رهان)\s+(.+)$",
            r"^(?:start\s+|make\s+|create\s+)?(?:a\s+)?(?:prediction|predict|bet)\s+(.+)$"))

    def r_read_chat(self, n, text, tail):
        if re.search(r"(?:اقرا|اقري|اقرالي|read|وش يقول|وش قال|ايش يقول|ايش قال|وش كتب|وش يقولون)", n) and \
                re.search(r"(?:رساله|رسايل|رسائل|الشات|شات|chat|message|اخر)", n):
            count = first_number(n) or 1
            return Action("read_chat", {"count": max(1, min(5, count))})
        return None

    def r_unban(self, n, text, tail):
        for pat in (r"^(?:فك|فكي|شيل|الغ|الغي)\s+(?:ال)?(?:بان|باند|حظر|تايم ?اوت)(?:\s+(?:عن|من|ل|علي))?\s+(.+)$",
                    r"^(?:unban|untimeout)\s+(.+)$"):
            m = re.match(pat, n)
            if m:
                return Action("unban", {"user": m.group(1).strip()})
        return None

    def r_ban(self, n, text, tail):
        m = re.match(r"^(?:بان|باند|بند|احظر|حظر|اطرد|ban)(?:\s+(?:ل|علي|ع))?\s+(.+)$", n)
        if m:
            return Action("ban", {"user": m.group(1).strip()})
        return None

    def r_timeout(self, n, text, tail):
        m = re.match(r"^(?:اعط|اعطي|عط|حط)?\s*(?:تايم ?اوت|timeout|time out|اسكت|سكت)"
                     r"(?:\s+(?:ل|علي|الي|ع))?\s+(.+)$", n)
        if m:
            rest = m.group(1)
            secs = parse_duration(rest, default_unit=60) or int(self.cfg.get("timeout_seconds", 600))
            user = strip_numbers_and_units(rest)
            if not user:
                return Action("error", {"message": "قل اسم الشخص بعد تايم أوت"})
            return Action("timeout", {"user": user, "seconds": max(1, min(1209600, secs))})
        return None

    def r_raid(self, n, text, tail):
        m = re.match(r"^(?:سو|سوي|ابدا)?\s*(?:ريد|رايد|raid)(?:\s+(?:علي|ع|الي|ل|to|on))?\s+(.+)$", n)
        if m:
            return Action("raid", {"user": m.group(1).strip()})
        return None

    def r_shoutout(self, n, text, tail):
        m = re.match(r"^(?:سو|سوي|اعط|عط)?\s*(?:شاوت ?اوت|شاوتاوت|شاوت|شوت اوت|shout ?out)"
                     r"(?:\s+(?:ل|حق|علي|ع|to|for))?\s+(.+)$", n)
        if m:
            return Action("shoutout", {"user": m.group(1).strip()})
        return None

    def r_chat_modes(self, n, text, tail):
        off = bool(OFF_RE.search(n))
        if re.search(r"(?:سلو ?مود|سلومود|الوضع البطي|slow ?mode|(?:^|\s)slow(?:\s|$))", n):
            if off:
                return Action("slow", {"on": False})
            secs = first_number(n) or int(self.cfg.get("slow_seconds", 30))
            return Action("slow", {"on": True, "seconds": max(3, min(120, secs))})
        if re.search(r"(?:متابعين فقط|متابعين بس|للمتابعين|وضع المتابعين|فولورز|فولو مود|followers? only|followers? mode)", n):
            if off:
                return Action("followers", {"on": False})
            return Action("followers", {"on": True, "minutes": first_number(n) or 0})
        if re.search(r"(?:مشتركين فقط|مشتركين بس|للمشتركين|وضع المشتركين|سب مود|سبس فقط|"
                     r"subs? only|subscribers? only|sub mode)", n):
            return Action("subs", {"on": not off})
        if re.search(r"(?:ايموت|ايموجي فقط|ايموجي بس|emotes? only|emote mode)", n):
            return Action("emotes", {"on": not off})
        return None

    def r_ad(self, n, text, tail):
        if re.search(r"(?:^|\s)(?:اعلان|الاعلان|اعلانات|دعايه|ad|ads|commercial)(?:\s|$)", n):
            secs = parse_duration(n, default_unit=1) or int(self.cfg.get("ad_seconds", 60))
            secs = min((30, 60, 90, 120, 150, 180), key=lambda x: abs(x - secs))
            return Action("ad", {"seconds": secs})
        return None

    def r_clip(self, n, text, tail):
        if re.search(r"(?:^|\s)(?:كليب|كلب|الكليب|clip|قص اللقطه|قص هذي)(?:\s|$)", n):
            return Action("clip", {})
        return None

    def r_replay(self, n, text, tail):
        if re.search(r"(?:ريبلاي|ري بلاي|replay|احفظ اللقطه|احفظ اخر)", n):
            return Action("replay", {})
        return None

    def r_screenshot(self, n, text, tail):
        if re.search(r"(?:سكرين ?شوت|سكرينشوت|لقطه شاشه|لقطه للشاشه|صور الشاشه|صوره للشاشه|screenshot|screen shot)", n):
            return Action("screenshot", {})
        return None

    def r_marker(self, n, text, tail):
        m = re.search(r"(?:ماركر|علامه|marker|بوكمارك)(?:\s+(.+))?$", n)
        if m:
            return Action("marker", {"description": tail(m) if m.group(1) else ""})
        return None

    def r_record(self, n, text, tail):
        if re.search(r"(?:التسجيل|تسجيل|record|recording)", n):
            if re.search(r"(?:وقف|طف|اطفي|سكر|بطل|انهي|stop|end)", n):
                return Action("record_stop", {})
            if re.search(r"(?:ابدا|شغل|سجل|start|بدا|ابدي)", n):
                return Action("record_start", {})
            return Action("record_toggle", {})
        return None

    def r_timer(self, n, text, tail):
        if re.search(r"(?:موقت|تايمر|timer|عداد تنازلي|countdown)", n):
            if OFF_RE.search(n):
                return Action("timer_stop", {})
            secs = parse_duration(n, default_unit=60)
            if not secs:
                return Action("error", {"message": "قل مدة المؤقت (مثال: مؤقت 10 دقايق)"})
            return Action("timer_start", {"seconds": secs})
        return None

    def r_volume(self, n, text, tail):
        if re.search(r"(?:اكتم|كتم|mute)\s+(?:صوت\s+)?(?:الجهاز|الكمبيوتر|البيسي|البي سي|pc|computer)", n):
            return Action("volume_mute", {})
        if re.search(r"(?:الصوت|صوت|volume)", n):
            steps = first_number(n) or int(self.cfg.get("volume_step", 5))
            if re.search(r"(?:^|\s)(?:علي|عل|ارفع|زيد|زود|كبر|up|raise|increase)(?:\s|$)", n):
                return Action("volume_up", {"steps": steps})
            if re.search(r"(?:^|\s)(?:وطي|وط|نزل|قلل|خفض|اخفض|صغر|down|lower|decrease)(?:\s|$)", n):
                return Action("volume_down", {"steps": steps})
        return None

    def r_media(self, n, text, tail):
        if re.search(r"(?:وقف|اوقف|كمل|pause|resume)\s+(?:ال)?(?:اغنيه|المقطع|مقطع|الميوزك|الموسيقي|music|song)", n):
            return Action("media_pause", {})
        if re.search(r"(?:الاغنيه التاليه|اللي بعدها|اغنيه ثانيه|next song|next track|skip song|سكب)", n):
            return Action("media_next", {})
        if re.search(r"(?:الاغنيه السابقه|اللي قبلها|previous song|previous track)", n):
            return Action("media_prev", {})
        return None

    def _audio_target(self, target):
        t = norm(target).strip()
        if not t or t in {norm(w) for w in MIC_WORDS}:
            return ""
        real, _ = self.match_in(t, self.audio_options(), 0.6)
        return real or target.strip()

    def r_unmute(self, n, text, tail):
        for pat in (r"^(?:فك|فكي|شيل)\s+(?:ال)?كتم(?:\s+(?:عن|من))?\s*(.*)$", r"^unmute\s*(.*)$",
                    r"^(?:رجع|شغل|افتح|ارجع)\s+((?:ال)?(?:مايك|ميك|مايكروفون))$"):
            m = re.match(pat, n)
            if m:
                return Action("unmute", {"target": self._audio_target(m.group(1))})
        return None

    def r_mute(self, n, text, tail):
        for pat in (r"^(?:اكتم|اكتمي|كتم|mute)(?:\s+(?:ال)?صوت)?\s*(.*)$",
                    r"^(?:طف|اطفي|اقفل|سكر)\s+((?:ال)?(?:مايك|ميك|مايكروفون))$"):
            m = re.match(pat, n)
            if m:
                return Action("mute", {"target": self._audio_target(m.group(1))})
        return None

    def r_scene(self, n, text, tail):
        for pat in (r"^(?:حول|حولي|حولني|روح|انتقل|بدل|غير|switch|go|change)(?:\s+(?:ال)?(?:مشهد|سين|شاشه|scene))?"
                    r"(?:\s+(?:علي|ع|الي|ل|to))?\s+(.+)$",
                    r"^(?:ال)?(?:مشهد|scene)\s+(.+)$"):
            m = re.match(pat, n)
            if m:
                target = m.group(1)
                real, _ = self.match_in(target, self.scene_options(), 0.6)
                return Action("scene", {"target": real or target})
        return None

    def r_source(self, n, text, tail):
        clear_hide = r"^(?:اخف|اخفي|خبي|hide)\s+(.+)$"
        clear_show = r"^(?:اظهر|اظهري|show)\s+(.+)$"
        vague_hide = r"^(?:شيل|طف|اطفي|سكر|خف)\s+(.+)$"
        vague_show = r"^(?:طلع|بين|رجع|شغل|شغلي|افتح)\s+(.+)$"
        for pat, kind, vague in ((clear_hide, "hide", False), (clear_show, "show", False),
                                 (vague_hide, "hide", True), (vague_show, "show", True)):
            m = re.match(pat, n)
            if m:
                target = m.group(1)
                real, _ = self.match_in(target, self.source_options(), 0.7)
                if real:
                    return Action(kind, {"target": real})
                if not vague:
                    return Action(kind, {"target": target})
        return None

    def r_open_app(self, n, text, tail):
        m = re.match(r"^(افتح|افتحي|شغل|شغلي|open|launch|run|start|ادخل)(?:\s+لي)?"
                     r"(?:\s+(برنامج|لعبه|app|موقع|مجلد|ملف|فولدر))?\s+(.+)$", n)
        if not m:
            return None
        verb, kind_word, target = m.group(1), m.group(2) or "", m.group(3).strip()
        target_orig = tail(m, 3)
        folder = _system.find_folder(target)
        if folder and kind_word not in ("موقع", "برنامج", "لعبه", "app"):
            return Action("open_any", {"name": target_orig, "target": folder, "type": "folder"})
        if kind_word != "موقع":
            found = _system.find_app(target, self.cfg.get("apps") or {})
            if found:
                return Action("open_any", {"name": found[0], "target": found[1], "type": "app"})
        site = _system.find_site(target_orig) or _system.find_site(target)
        if site:
            return Action("open_any", {"name": target_orig, "target": site, "type": "site"})
        if kind_word == "موقع":
            return Action("search_google", {"query": target_orig})
        g = _system.find_game(target)
        if g:
            return Action("game", {"name": g["name"], "target": g["uri"], "platform": g["platform"]},
                          label=f"شغّل {g['name']}")
        if verb in ("شغل", "شغلي", "play"):
            return Action("youtube", {"query": target_orig})
        return Action("error", {"message": f"ما لقيت برنامج أو موقع باسم «{target_orig}» — "
                                           f"تقدر تضيفه من صفحة البرامج والأسماء"})

    def _counter(self, kind, rest):
        amount = first_number(rest) or 1
        name_spoken = strip_numbers_and_units(rest) or rest
        name_spoken = re.sub(r"^(?:علي|ع|في|ل|من|عن|to|from)\s+", "", name_spoken)
        real, _ = self.match_in(name_spoken, self.counter_options(), 0.7)
        if not real:
            if kind != "counter_inc":
                return Action("error", {"message": f"ما فيه عداد اسمه «{name_spoken}»"})
            real = name_spoken
        params = {"name": real}
        if kind in ("counter_inc", "counter_dec"):
            params["amount"] = amount
        return Action(kind, params)

    def r_counter(self, n, text, tail):
        for pat, kind in ((r"^(?:زد|زود|زيد|زودي|زيدي|ضيف|اضف|plus|add|increase)(?:\s+(?:واحد|1))?\s+(.+)$", "counter_inc"),
                          (r"^(?:نقص|نقصي|انقص|اطرح|minus|decrease|subtract)(?:\s+(?:واحد|1))?\s+(.+)$", "counter_dec"),
                          (r"^(?:شيل)(?:\s+(?:واحد|1))\s+(.+)$", "counter_dec"),
                          (r"^(?:صفر|صفري|ريست|reset|clear)\s+(.+)$", "counter_reset"),
                          (r"^(?:كم|how many)\s+(.+)$", "counter_get")):
            m = re.match(pat, n)
            if m:
                return self._counter(kind, m.group(1))
        return None

    def r_scene_alias(self, n, text, tail):
        real, _ = self.match_in(n, self.scene_options(), 0.82)
        if real:
            return Action("scene", {"target": real})
        return None

    def r_macro_fuzzy(self, n, text, tail):
        best, best_s = None, 0.0
        for mac in self.cfg.get("macros") or []:
            for t in [mac.get("name", "")] + list(mac.get("triggers") or []):
                s = similarity(n, t)
                if s > best_s:
                    best, best_s = mac, s
        if best and best_s >= 0.88:
            steps = best.get("steps") or []
            return Action("macro", {"name": best.get("name", "")},
                          dangerous=any(s.get("kind") in DANGEROUS for s in steps))
        return None

    RULES = [r_macro_exact, r_restart_self, r_time, r_reminder, r_discord, r_app_volume, r_nvidia, r_game, r_move_screen, r_reopen, r_tab_index, r_close_tabs, r_undo, r_close_it, r_chat, r_title, r_category, r_search, r_youtube, r_spotify, r_type, r_poll,
             r_prediction, r_read_chat, r_unban, r_ban, r_timeout, r_raid, r_shoutout, r_chat_modes, r_ad,
             r_clip, r_replay, r_screenshot, r_marker, r_record, r_timer, r_power, r_volume, r_media,
             r_press, r_window, r_window_app, r_unmute, r_mute, r_scene, r_source, r_open_app, r_close_app, r_counter,
             r_scene_alias, r_macro_fuzzy]


def action_from_step(step: dict) -> Action:
    """Build an Action from a saved macro step."""
    kind = step.get("kind", "")
    params = dict(step.get("params") or {})
    if kind in ("poll", "prediction") and isinstance(params.get("choices"), list):
        params["choices"] = ", ".join(params["choices"])
    for key in ("seconds", "minutes", "steps", "amount", "count"):
        if key in params and str(params[key]).strip():
            try:
                params[key] = int(float(params[key]))
            except ValueError:
                pass
    if "on" in params:
        params["on"] = _yes(params["on"])
    return Action(kind, params)
