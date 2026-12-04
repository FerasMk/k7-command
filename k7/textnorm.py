"""Arabic/English text normalization, number words, durations, fuzzy matching."""
import difflib
import re

_TASHKEEL = set(chr(c) for c in range(0x064B, 0x0653)) | {"ـ", "ٰ"}
_REPLACE = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي", "ء": "",
    "گ": "ك", "ڤ": "ف", "پ": "ب", "چ": "ج",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
}
_KEEP = re.compile(r"[\w\s+]", re.UNICODE)


def norm_map(text: str):
    """Normalize text and return (normalized, index_map) where index_map[i]
    is the index in the original text of normalized char i."""
    out, idx = [], []
    prev_space = True
    for i, ch in enumerate(text):
        if ch in _TASHKEEL:
            continue
        ch = _REPLACE.get(ch, ch)
        if ch == "":
            continue
        ch = ch.lower()[:1] or ch
        if not _KEEP.match(ch) or ch == "_":
            ch = " " if ch != "_" else "_"
        if ch.isspace():
            if prev_space:
                continue
            ch = " "
            prev_space = True
        else:
            prev_space = False
        out.append(ch)
        idx.append(i)
    while out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def norm(text: str) -> str:
    return norm_map(text or "")[0]


# ---------------------------------------------------------------- numbers
_NUM_WORDS = {
    "صفر": 0, "واحد": 1, "وحده": 1, "واحده": 1, "اثنين": 2, "ثنين": 2, "اثنان": 2,
    "ثلاث": 3, "ثلاثه": 3, "تلات": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
    "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثمانيه": 8, "ثمنيه": 8,
    "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10, "احدعش": 11, "احدعشر": 11, "اطنعش": 12,
    "اثنعش": 12, "ربعطعش": 14, "خمسطعش": 15, "عشرين": 20, "ثلاثين": 30, "اربعين": 40,
    "خمسين": 50, "ستين": 60, "سبعين": 70, "ثمانين": 80, "تسعين": 90, "ميه": 100, "مايه": 100,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100,
}


def first_number(text: str):
    """Return the first number found (digits or Arabic/English word)."""
    n = norm(text)
    m = re.search(r"\d+", n)
    best = (m.start(), int(m.group())) if m else None
    for tok_m in re.finditer(r"\S+", n):
        tok = tok_m.group()
        if tok.startswith("و") and tok[1:] in _NUM_WORDS:
            tok = tok[1:]
        if tok in _NUM_WORDS:
            if best is None or tok_m.start() < best[0]:
                best = (tok_m.start(), _NUM_WORDS[tok])
            break
    return best[1] if best else None


_UNITS = [
    (r"(ساعتين)", 7200, True), (r"(دقيقتين|دقيقتان)", 120, True), (r"(ثانيتين)", 2, True),
    (r"(نص ساعه|نصف ساعه|half hour)", 1800, True), (r"(ربع ساعه)", 900, True),
    (r"(ساعه|ساعات|hours?|hr)", 3600, False),
    (r"(دقيقه|دقايق|دقائق|دقيق|minutes?|mins?|د)", 60, False),
    (r"(ثانيه|ثواني|ثوان|seconds?|secs?|ث)", 1, False),
]


def parse_duration(text: str, default_unit: int = 60):
    """'10 دقايق' -> 600, 'دقيقتين' -> 120, '30 ثانيه' -> 30. None if no number/unit."""
    n = norm(text)
    for pattern, secs, standalone in _UNITS:
        m = re.search(r"(?:^|\s)" + pattern + r"(?:\s|$)", n)
        if m:
            if standalone:
                return secs
            before = n[:m.start() + 1]
            num = first_number(before) if before.strip() else None
            if num is None:
                num = first_number(n)
            return (num if num is not None else 1) * secs
    num = first_number(n)
    if num is not None:
        return num * default_unit
    return None


def strip_numbers_and_units(text: str) -> str:
    n = norm(text)
    words = [w for w in n.split() if not re.fullmatch(r"\d+", w) and w not in _NUM_WORDS
             and not re.fullmatch(r"(ساعه|ساعات|ساعتين|دقيقه|دقايق|دقائق|دقيقتين|ثانيه|ثواني|"
                                  r"ثوان|ثانيتين|minutes?|mins?|seconds?|secs?|hours?|لمده|مده|for)", w)]
    return " ".join(words)


# ---------------------------------------------------------------- fuzzy
def similarity(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    # تجاهل "ال" التعريف
    a2 = a[2:] if a.startswith("ال") and len(a) > 3 else a
    b2 = b[2:] if b.startswith("ال") and len(b) > 3 else b
    if a2 == b2:
        return 0.97
    return max(difflib.SequenceMatcher(None, a, b).ratio(),
               difflib.SequenceMatcher(None, a2, b2).ratio())


def best_match(spoken: str, options: dict, threshold: float = 0.72):
    """options: {real_name: [aliases...]}. Returns (real_name, score) or (None, 0)."""
    best, best_score = None, 0.0
    for real, aliases in options.items():
        for cand in [real] + list(aliases or []):
            s = similarity(spoken, cand)
            if s > best_score:
                best, best_score = real, s
    if best_score >= threshold:
        return best, best_score
    return None, best_score


# ---------------------------------------------------------------- transliteration
_TRANSLIT = {
    "ا": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d",
    "ذ": "th", "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t",
    "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m",
    "ن": "n", "ه": "h", "و": "o", "ي": "i", " ": "",
}


def to_latin(text: str) -> str:
    n = norm(text)
    return "".join(_TRANSLIT.get(c, c) for c in n)


def _skeleton(s: str) -> str:
    s = re.sub(r"[^a-z]", "", s.lower())
    s = s.replace("q", "k").replace("c", "k").replace("w", "o").replace("y", "i").replace("v", "f")
    s = s.replace("ph", "f").replace("ee", "i").replace("oo", "o")
    return re.sub(r"[aeiou]", "", s)


def username_score(spoken: str, login: str) -> float:
    lat = to_latin(spoken) if re.search(r"[؀-ۿ]", spoken) else norm(spoken).replace(" ", "")
    login_c = re.sub(r"[^a-z]", "", login.lower())
    lat_c = re.sub(r"[^a-z]", "", lat)
    if not lat_c or not login_c:
        return 0.0
    full = difflib.SequenceMatcher(None, lat_c, login_c).ratio()
    sk = difflib.SequenceMatcher(None, _skeleton(lat_c), _skeleton(login_c)).ratio()
    return max(full, sk * 0.95)
