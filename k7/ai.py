"""Optional: ask Claude to understand free-form commands the rule parser didn't catch."""
import json
import re
import urllib.error
import urllib.request

from .parser import ACTION_SPECS, Action

SYSTEM = """You convert a streamer's spoken command (Arabic, often Saudi dialect, or English) into ONE JSON action for the app "K7 COMMAND".
Reply with JSON only, no prose. Format: {"kind": "<kind>", "params": {...}}.
If the sentence is just chatting and not a command, reply {"kind": "none"}.
Allowed kinds and their params:
%s
Extra context (names the streamer configured):
- OBS scenes: %s
- OBS sources: %s
- Audio sources: %s
- Counters: %s
- Macros: %s
- Apps: %s
Rules: keep chat messages/titles in the streamer's own words and language. For durations give seconds as integers.
For "on" use true/false. For poll/prediction "choices" use a comma-separated string. Use exact configured names when one matches."""


def _kinds_text():
    lines = []
    for kind, (label, params) in ACTION_SPECS.items():
        ps = ", ".join(p for p, _ in params) or "-"
        lines.append(f"- {kind}: {label} (params: {ps})")
    lines.append("- macro: run a saved macro (params: name)")
    return "\n".join(lines)


class AIIntent:
    def __init__(self, cfg, obs_cache_getter):
        self.cfg = cfg
        self.obs_cache_getter = obs_cache_getter

    @property
    def enabled(self):
        return bool(self.cfg.get("ai_enabled") and self.cfg.get("ai_api_key"))

    def parse(self, text):
        if not self.enabled:
            return None
        cache = self.obs_cache_getter() or {}
        system = SYSTEM % (
            _kinds_text(),
            cache.get("scenes", []) + list((self.cfg.get("scene_aliases") or {}).values()),
            cache.get("sources", []), cache.get("audio", []),
            list((self.cfg.get("counters") or {}).keys()),
            [m.get("name") for m in self.cfg.get("macros") or []],
            list((self.cfg.get("apps") or {}).keys()))
        body = {
            "model": self.cfg.get("ai_model") or "claude-haiku-5-5",
            "max_tokens": 300,
            "system": system,
            "messages": [{"role": "user", "content": text}],
        }
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(), method="POST",
            headers={"x-api-key": self.cfg.get("ai_api_key"), "anthropic-version": "2023-06-01",
                     "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"خطأ من الذكاء الاصطناعي ({e.code})")
        except Exception as e:
            raise RuntimeError(f"ما قدرت أوصل للذكاء الاصطناعي: {e}")
        out = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        m = re.search(r"\{.*\}", out, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group())
        except ValueError:
            return None
        kind = obj.get("kind")
        if not kind or kind == "none" or (kind not in ACTION_SPECS and kind != "macro"):
            return None
        params = obj.get("params") or {}
        return Action(kind, params)
