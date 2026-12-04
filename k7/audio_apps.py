"""Per-app volume (Windows audio sessions) — «وطّ صوت الديسكورد», «علّ صوت اللعبة»."""
import os

from .system import SystemError_, app_score, foreground_process


def _sessions():
    try:
        import comtypes
        try:
            comtypes.CoInitialize()
        except OSError:
            pass  # الثريد مهيأ من قبل
        from pycaw.pycaw import AudioUtilities
    except ImportError:
        raise SystemError_("مكتبة pycaw مو مثبتة — شغّل START.bat عشان تتثبت")
    out = []
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.Process:
                out.append((os.path.splitext(s.Process.name())[0], s))
        except Exception:
            continue
    return out


def _find(spoken):
    sessions = _sessions()
    if not sessions:
        raise SystemError_("ما فيه برنامج يطلع صوت الحين")
    from .textnorm import norm
    n = norm(spoken)
    if n in ("اللعبه", "لعبه", "البرنامج", "هذا", "اللي قدامي"):
        fg = os.path.splitext(foreground_process())[0].lower()
        match = [s for name, s in sessions if name.lower() == fg]
        if match:
            return fg, match
        raise SystemError_("البرنامج اللي قدامك ما يطلع صوت")
    best, best_s = None, 0.0
    for name, _ in sessions:
        sc = app_score(spoken, name)
        if sc > best_s:
            best, best_s = name, sc
    if not best or best_s < 0.6:
        names = ", ".join(sorted({n for n, _ in sessions})[:8])
        raise SystemError_(f"ما لقيت صوت لـ«{spoken}» — البرامج اللي تطلع صوت الحين: {names}")
    return best, [s for name, s in sessions if name == best]


def change(spoken, delta=None, absolute=None, mute=None):
    """delta / absolute in percent (0-100). Returns a short result text."""
    name, sess = _find(spoken)
    level = None
    for s in sess:
        v = s.SimpleAudioVolume
        if mute is not None:
            v.SetMute(1 if mute else 0, None)
            continue
        cur = v.GetMasterVolume()
        new = absolute / 100.0 if absolute is not None else cur + (delta or 0) / 100.0
        new = max(0.0, min(1.0, new))
        if new > 0:
            v.SetMute(0, None)
        v.SetMasterVolume(new, None)
        level = round(new * 100)
    if mute is not None:
        return f"{name}: {'مكتوم' if mute else 'رجع الصوت'}"
    return f"{name}: {level}%"


def set_master(percent):
    """صوت الجهاز كله على نسبة معيّنة (0-100)."""
    try:
        import comtypes
        try:
            comtypes.CoInitialize()
        except OSError:
            pass
        from pycaw.pycaw import AudioUtilities
    except ImportError:
        raise SystemError_("مكتبة pycaw مو مثبتة")
    dev = AudioUtilities.GetSpeakers()
    vol = getattr(dev, "EndpointVolume", None)
    if vol is None:  # نسخ pycaw القديمة
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
    p = max(0, min(100, int(percent)))
    if p > 0:
        vol.SetMute(0, None)
    vol.SetMasterVolumeLevelScalar(p / 100.0, None)
    return f"صوت الجهاز {p}%"
