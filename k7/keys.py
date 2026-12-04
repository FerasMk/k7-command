"""Push-to-talk key reading WITHOUT a global keyboard hook (safe with game anti-cheat).

We just ask Windows "is this key down right now?" (GetAsyncKeyState) a few times per second.
Supports keyboard keys and the mouse side buttons."""
import sys
import time

VK = {
    "mouse4": 0x05, "mouse5": 0x06, "xbutton1": 0x05, "xbutton2": 0x06, "middle": 0x04, "mouse3": 0x04,
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "pause": 0x13,
    "caps lock": 0x14, "esc": 0x1B, "space": 0x20, "page up": 0x21, "page down": 0x22, "end": 0x23,
    "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D, "delete": 0x2E,
    "left windows": 0x5B, "num lock": 0x90, "scroll lock": 0x91,
    "left shift": 0xA0, "right shift": 0xA1, "left ctrl": 0xA2, "right ctrl": 0xA3,
    "left alt": 0xA4, "right alt": 0xA5, "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD,
    ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF, "\\": 0xDC,
}
for i in range(1, 25):
    VK[f"f{i}"] = 0x6F + i
for c in "abcdefghijklmnopqrstuvwxyz":
    VK[c] = ord(c.upper())
for d in "0123456789":
    VK[d] = ord(d)
    VK[f"num {d}"] = 0x60 + int(d)

NAMES = {v: k for k, v in VK.items()}
NAMES.update({0x05: "mouse4", 0x06: "mouse5", 0x04: "middle", 0x10: "shift", 0x11: "ctrl", 0x12: "alt"})
# أزرار ما نسمح فيها كزر كلام (تخرب الاستخدام العادي)
FORBIDDEN = {0x01, 0x02}


def vk_of(name):
    name = (name or "").strip().lower()
    return VK.get(name)


def is_down(vk):
    if sys.platform != "win32" or not vk:
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def wait_for_any_key(timeout=10.0):
    """Returns the name of the next key/mouse side button pressed (for «سجّل زر»)."""
    if sys.platform != "win32":
        return None
    import ctypes
    gks = ctypes.windll.user32.GetAsyncKeyState
    candidates = sorted(set(VK.values()) - FORBIDDEN)
    # نتجاهل الأزرار المضغوطة أصلاً لحظة البداية
    held = {vk for vk in candidates if gks(vk) & 0x8000}
    end = time.time() + timeout
    while time.time() < end:
        for vk in candidates:
            down = bool(gks(vk) & 0x8000)
            if down and vk not in held:
                return NAMES.get(vk)
            if not down:
                held.discard(vk)
        time.sleep(0.02)
    return None
