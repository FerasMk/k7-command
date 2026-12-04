"""Twitch: Device-Code login, Helix API calls, and a lightweight chat reader (IRC)."""
import collections
import json
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import clear_tokens, load_tokens, save_tokens

ID_BASE = "https://id.twitch.tv/oauth2"
HELIX = "https://api.twitch.tv/helix"

SCOPES = [
    "user:write:chat", "user:read:chat", "chat:read", "chat:edit",
    "channel:manage:broadcast", "clips:edit",
    "channel:manage:polls", "channel:manage:predictions",
    "moderator:manage:chat_settings", "moderator:manage:banned_users",
    "channel:manage:raids", "channel:edit:commercial", "moderator:manage:shoutouts",
]


class TwitchError(Exception):
    pass


# رسائل أخطاء تويتش المعروفة بالعربي
_FRIENDLY = [
    ("not live", "البث مو شغال — هذا الأمر يحتاج تكون لايف"),
    ("offline", "البث مو شغال — هذا الأمر يحتاج تكون لايف"),
    ("partner or affiliate", "هذي الميزة لأصحاب الأفلييت أو البارتنر بس"),
    ("affiliate", "هذي الميزة لأصحاب الأفلييت أو البارتنر بس"),
    ("missing scope", "الصلاحيات ناقصة — سجّل خروج وادخل من جديد"),
    ("already", "فيه واحد شغال من قبل"),
    ("cooldown", "لازم تنتظر شوي قبل ما تعيد هذا الأمر"),
    ("cannot raid yourself", "ما تقدر تسوي رِيد على نفسك"),
]


def friendly(msg: str) -> str:
    low = (msg or "").lower()
    for key, ar in _FRIENDLY:
        if key in low:
            return f"{ar} ({msg})"
    return msg


def _http(method, url, headers=None, data=None, form=None, timeout=15):
    body = None
    headers = dict(headers or {})
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"message": raw.decode(errors="ignore")}
        return e.code, payload
    except urllib.error.URLError as e:
        raise TwitchError(f"ما قدرت أوصل لتويتش: {e.reason}")


class TwitchClient:
    def __init__(self, cfg):
        self.cfg = cfg
        self.tokens = load_tokens()
        self.user_id = self.tokens.get("user_id")
        self.login = self.tokens.get("login")
        self._lock = threading.Lock()
        self._game_cache = {}

    @property
    def client_id(self):
        return (self.cfg.get("client_id") or "").strip()

    @property
    def logged_in(self):
        return bool(self.tokens.get("access_token") and self.user_id)

    # ------------------------------------------------------------ auth
    def start_device_login(self):
        if not self.client_id:
            raise TwitchError("حط Client ID أول (من صفحة الحسابات)")
        status, data = _http("POST", f"{ID_BASE}/device",
                             form={"client_id": self.client_id, "scopes": " ".join(SCOPES)})
        if status != 200:
            raise TwitchError(data.get("message", f"خطأ {status}"))
        return data  # device_code, user_code, verification_uri, expires_in, interval

    def wait_device_login(self, device, stop_event=None):
        interval = max(2, int(device.get("interval", 5)))
        deadline = time.time() + int(device.get("expires_in", 1800))
        while time.time() < deadline:
            if stop_event and stop_event.is_set():
                raise TwitchError("تم إلغاء تسجيل الدخول")
            time.sleep(interval)
            status, data = _http("POST", f"{ID_BASE}/token", form={
                "client_id": self.client_id,
                "scopes": " ".join(SCOPES),
                "scope": " ".join(SCOPES),
                "device_code": device["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            })
            if status == 200 and data.get("access_token"):
                self.tokens = {"access_token": data["access_token"],
                               "refresh_token": data.get("refresh_token", "")}
                self._validate()
                return self.login
            msg = str(data.get("message", "")).lower()
            if "pending" in msg:
                continue
            if "slow" in msg:
                interval += 2
                continue
            raise TwitchError(data.get("message", "فشل تسجيل الدخول"))
        raise TwitchError("انتهى وقت الكود، جرّب مرة ثانية")

    def _validate(self):
        status, data = _http("GET", f"{ID_BASE}/validate",
                             headers={"Authorization": f"OAuth {self.tokens.get('access_token')}"})
        if status != 200:
            if not self._refresh():
                raise TwitchError("انتهت صلاحية الدخول، سجّل دخول من جديد")
            status, data = _http("GET", f"{ID_BASE}/validate",
                                 headers={"Authorization": f"OAuth {self.tokens.get('access_token')}"})
            if status != 200:
                raise TwitchError("انتهت صلاحية الدخول، سجّل دخول من جديد")
        self.user_id = data.get("user_id")
        self.login = data.get("login")
        self.tokens["user_id"] = self.user_id
        self.tokens["login"] = self.login
        save_tokens(self.tokens)
        return data

    def check(self):
        """Validate stored token at startup. Returns login or None."""
        if not self.tokens.get("access_token"):
            return None
        try:
            self._validate()
            return self.login
        except TwitchError:
            return None

    def _refresh(self):
        rt = self.tokens.get("refresh_token")
        if not rt or not self.client_id:
            return False
        status, data = _http("POST", f"{ID_BASE}/token", form={
            "client_id": self.client_id, "grant_type": "refresh_token", "refresh_token": rt})
        if status == 200 and data.get("access_token"):
            self.tokens["access_token"] = data["access_token"]
            self.tokens["refresh_token"] = data.get("refresh_token", rt)
            save_tokens(self.tokens)
            return True
        return False

    def logout(self):
        tok = self.tokens.get("access_token")
        if tok and self.client_id:
            try:
                _http("POST", f"{ID_BASE}/revoke", form={"client_id": self.client_id, "token": tok})
            except TwitchError:
                pass
        self.tokens, self.user_id, self.login = {}, None, None
        clear_tokens()

    # ------------------------------------------------------------ helix
    def api(self, method, path, params=None, body=None, _retry=True):
        if not self.logged_in:
            raise TwitchError("سجّل دخول بتويتش أول")
        url = f"{HELIX}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"Authorization": f"Bearer {self.tokens['access_token']}", "Client-Id": self.client_id}
        status, data = _http(method, url, headers=headers, data=body)
        if status == 401 and _retry:
            with self._lock:
                if self._refresh():
                    return self.api(method, path, params, body, _retry=False)
            raise TwitchError("انتهت صلاحية الدخول، سجّل دخول من جديد")
        if status >= 400:
            raise TwitchError(friendly(data.get("message") or f"خطأ {status}"))
        return data

    @property
    def me(self):
        return self.user_id

    def get_user(self, login):
        login = login.strip().lstrip("@").lower().replace(" ", "")
        data = self.api("GET", "/users", {"login": login}).get("data", [])
        if not data:
            raise TwitchError(f"ما لقيت حساب باسم {login}")
        return data[0]

    def send_chat(self, message):
        data = self.api("POST", "/chat/messages", body={
            "broadcaster_id": self.me, "sender_id": self.me, "message": message[:500]})
        d = (data.get("data") or [{}])[0]
        if d and not d.get("is_sent", True):
            reason = (d.get("drop_reason") or {}).get("message", "الرسالة ما انرسلت")
            raise TwitchError(reason)

    def set_title(self, title):
        self.api("PATCH", "/channels", {"broadcaster_id": self.me}, {"title": title[:140]})

    def find_game(self, name):
        key = name.strip().lower()
        if key in self._game_cache:
            return self._game_cache[key]
        data = self.api("GET", "/search/categories", {"query": name, "first": 5}).get("data", [])
        if not data:
            raise TwitchError(f"ما لقيت لعبة باسم {name}")
        exact = [g for g in data if g["name"].lower() == key]
        game = exact[0] if exact else data[0]
        self._game_cache[key] = game
        return game

    def set_category(self, name):
        game = self.find_game(name)
        self.api("PATCH", "/channels", {"broadcaster_id": self.me}, {"game_id": game["id"]})
        return game["name"]

    def create_clip(self):
        data = self.api("POST", "/clips", {"broadcaster_id": self.me}).get("data", [])
        return data[0].get("edit_url", "") if data else ""

    def create_marker(self, description=""):
        body = {"user_id": self.me}
        if description:
            body["description"] = description[:140]
        self.api("POST", "/streams/markers", body=body)

    def create_poll(self, title, choices, seconds):
        self.api("POST", "/polls", body={
            "broadcaster_id": self.me, "title": title[:60],
            "choices": [{"title": c[:25]} for c in choices[:5]],
            "duration": max(15, min(1800, int(seconds)))})

    def create_prediction(self, title, outcomes, seconds):
        self.api("POST", "/predictions", body={
            "broadcaster_id": self.me, "title": title[:45],
            "outcomes": [{"title": c[:25]} for c in outcomes[:10]],
            "prediction_window": max(30, min(1800, int(seconds)))})

    def chat_settings(self, **settings):
        self.api("PATCH", "/chat/settings", {"broadcaster_id": self.me, "moderator_id": self.me}, settings)

    def ban(self, user_id, seconds=None, reason="K7 COMMAND"):
        data = {"user_id": user_id, "reason": reason}
        if seconds:
            data["duration"] = int(seconds)
        self.api("POST", "/moderation/bans", {"broadcaster_id": self.me, "moderator_id": self.me}, {"data": data})

    def unban(self, user_id):
        self.api("DELETE", "/moderation/bans",
                 {"broadcaster_id": self.me, "moderator_id": self.me, "user_id": user_id})

    def raid(self, to_id):
        self.api("POST", "/raids", {"from_broadcaster_id": self.me, "to_broadcaster_id": to_id})

    def commercial(self, seconds):
        self.api("POST", "/channels/commercial", body={"broadcaster_id": self.me, "length": int(seconds)})

    def shoutout(self, to_id):
        self.api("POST", "/chat/shoutouts", {"from_broadcaster_id": self.me, "to_broadcaster_id": to_id,
                                             "moderator_id": self.me})


class ChatReader(threading.Thread):
    """Reads the streamer's own chat over Twitch IRC (read-only)."""

    def __init__(self, twitch: TwitchClient, on_message=None):
        super().__init__(daemon=True)
        self.twitch = twitch
        self.on_message = on_message
        self.messages = collections.deque(maxlen=200)
        self.chatters = collections.OrderedDict()  # login -> display name
        self._stop = threading.Event()
        self.connected = False

    def stop(self):
        self._stop.set()

    def run(self):
        backoff = 2
        while not self._stop.is_set():
            if not self.twitch.logged_in:
                time.sleep(3)
                continue
            try:
                self._session()
                backoff = 2
            except Exception:
                self.connected = False
                time.sleep(backoff)
                backoff = min(60, backoff * 2)

    def _session(self):
        ctx = ssl.create_default_context()
        raw = socket.create_connection(("irc.chat.twitch.tv", 6697), timeout=10)
        sock = ctx.wrap_socket(raw, server_hostname="irc.chat.twitch.tv")
        sock.settimeout(1.0)
        login = self.twitch.login
        token = self.twitch.tokens.get("access_token")

        def send(line):
            sock.sendall((line + "\r\n").encode("utf-8"))

        send("CAP REQ :twitch.tv/tags twitch.tv/commands")
        send(f"PASS oauth:{token}")
        send(f"NICK {login}")
        send(f"JOIN #{login}")
        self.connected = True
        buf = b""
        last_ping = time.time()
        try:
            while not self._stop.is_set():
                if self.twitch.login != login:
                    return  # تغيّر الحساب
                try:
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise ConnectionError("closed")
                    buf += chunk
                except socket.timeout:
                    if time.time() - last_ping > 240:
                        send("PING :tmi.twitch.tv")
                        last_ping = time.time()
                    continue
                while b"\r\n" in buf:
                    line, buf = buf.split(b"\r\n", 1)
                    self._handle(line.decode("utf-8", errors="ignore"), send)
        finally:
            self.connected = False
            try:
                sock.close()
            except Exception:
                pass

    def _handle(self, line, send):
        if line.startswith("PING"):
            send("PONG" + line[4:])
            return
        if "Login authentication failed" in line:
            raise ConnectionError("auth failed")
        if " PRIVMSG " not in line:
            return
        tags = {}
        rest = line
        if line.startswith("@"):
            tag_str, rest = line[1:].split(" ", 1)
            for kv in tag_str.split(";"):
                k, _, v = kv.partition("=")
                tags[k] = v.replace("\\s", " ")
        prefix, _, msg_part = rest.partition(" PRIVMSG ")
        login = prefix.lstrip(":").split("!")[0]
        text = msg_part.split(" :", 1)[1] if " :" in msg_part else ""
        display = tags.get("display-name") or login
        self.messages.append({"login": login, "name": display, "text": text, "time": time.time()})
        self.chatters.pop(login, None)
        self.chatters[login] = display
        while len(self.chatters) > 500:
            self.chatters.popitem(last=False)
        if self.on_message:
            try:
                self.on_message(display, text)
            except Exception:
                pass
