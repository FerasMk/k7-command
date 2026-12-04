"""OBS control over the built-in OBS WebSocket (v5)."""
import threading

try:
    import obsws_python as obsws
except ImportError:  # pragma: no cover
    obsws = None

AUDIO_HINTS = ("wasapi", "pulse", "coreaudio", "audio", "alsa", "jack", "app_capture", "application_audio")


class OBSError(Exception):
    pass


class OBSController:
    def __init__(self, cfg):
        self.cfg = cfg
        self.client = None
        self._lock = threading.RLock()
        self.cache = {"scenes": [], "sources": [], "audio": [], "text": []}

    @property
    def connected(self):
        return self.client is not None

    def connect(self):
        if obsws is None:
            raise OBSError("مكتبة obsws-python مو مثبتة")
        with self._lock:
            self.disconnect()
            try:
                self.client = obsws.ReqClient(
                    host=self.cfg.get("obs_host", "localhost"),
                    port=int(self.cfg.get("obs_port", 4455)),
                    password=self.cfg.get("obs_password", "") or "",
                    timeout=4)
            except Exception as e:
                self.client = None
                raise OBSError(f"ما قدرت أتصل بـ OBS — تأكد إن OBS مفتوح وإن WebSocket مفعّل ({e})")
            self.refresh()
            return True

    def disconnect(self):
        with self._lock:
            if self.client is not None:
                try:
                    if hasattr(self.client, "disconnect"):
                        self.client.disconnect()
                    else:
                        self.client.base_client.ws.close()
                except Exception:
                    pass
            self.client = None

    def _call(self, name, *args, **kwargs):
        with self._lock:
            if self.client is None:
                self.connect()
            for attempt in range(2):
                try:
                    return getattr(self.client, name)(*args, **kwargs)
                except Exception as e:
                    msg = str(e)
                    is_request_error = "request" in type(e).__name__.lower() or "code" in msg.lower()
                    if attempt == 0 and not is_request_error:
                        self.connect()  # اتصال انقطع، نعيد المحاولة مرة
                        continue
                    raise OBSError(msg)

    def refresh(self):
        scenes = [s["sceneName"] for s in self._call("get_scene_list").scenes]
        inputs = self._call("get_input_list").inputs
        sources = set()
        for sc in scenes:
            try:
                for item in self._call("get_scene_item_list", sc).scene_items:
                    sources.add(item["sourceName"])
            except OBSError:
                pass
        audio, text = [], []
        for inp in inputs:
            kind = (inp.get("inputKind") or "").lower()
            name = inp["inputName"]
            sources.add(name)
            if any(h in kind for h in AUDIO_HINTS):
                audio.append(name)
            if kind.startswith("text_"):
                text.append(name)
        self.cache = {"scenes": scenes, "sources": sorted(sources - set(scenes)) + [],
                      "audio": audio, "text": text, "all_inputs": [i["inputName"] for i in inputs]}
        return self.cache

    # ------------------------------------------------------------ actions
    def set_scene(self, scene):
        if self.cache.get("scenes") and scene not in self.cache["scenes"]:
            raise OBSError(f"ما فيه مشهد اسمه «{scene}» في OBS — اربطه من صفحة OBS")
        self._call("set_current_program_scene", scene)

    def current_scene(self):
        return self._call("get_current_program_scene").current_program_scene_name

    def set_source_visible(self, source, visible):
        current = self.current_scene()
        scenes = [current] + [s for s in self.cache.get("scenes", []) if s != current]
        done = False
        for sc in scenes:
            try:
                item_id = self._call("get_scene_item_id", sc, source).scene_item_id
            except OBSError:
                continue
            self._call("set_scene_item_enabled", sc, item_id, visible)
            done = True
            if sc == current:
                break
        if not done:
            raise OBSError(f"ما لقيت سورس «{source}» في المشاهد")

    def mic_name(self):
        mic = self.cfg.get("mic_input") or ""
        if mic:
            return mic
        for name in self.cache.get("audio", []):
            low = name.lower()
            if "mic" in low or "مايك" in name:
                return name
        raise OBSError("حدد سورس المايك من صفحة OBS")

    def set_mute(self, target, muted):
        name = target or self.mic_name()
        self._call("set_input_mute", name, muted)
        return name

    def record(self, mode):
        if mode == "start":
            self._call("start_record")
        elif mode == "stop":
            self._call("stop_record")
        else:
            self._call("toggle_record")

    def save_replay(self):
        try:
            self._call("save_replay_buffer")
        except OBSError as e:
            raise OBSError(f"الريبلاي بفر مو شغال في OBS — شغّله من Settings > Output ({e})")

    def set_text(self, source, text):
        if source:
            self._call("set_input_settings", source, {"text": text}, True)
