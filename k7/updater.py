"""Checks GitHub Releases for a newer K7 COMMAND and installs it."""
import json
import os
import re
import sys
import tempfile
import urllib.request

from .config import APP_VERSION, UPDATE_REPO


def _ver(tag):
    nums = [int(x) for x in re.findall(r"\d+", tag or "")[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def check_latest(repo=None):
    """Returns {'version','url','page','notes'} if a newer release exists, else None."""
    repo = repo or UPDATE_REPO
    if not repo:
        return None
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"User-Agent": "K7-COMMAND", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.loads(r.read())
    tag = data.get("tag_name", "")
    if _ver(tag) <= _ver(APP_VERSION):
        return None
    asset = next((a for a in data.get("assets", []) if a["name"].lower().endswith("setup.exe")), None) or \
        next((a for a in data.get("assets", []) if a["name"].lower().endswith(".exe")), None)
    return {"version": tag.lstrip("v"), "url": asset["browser_download_url"] if asset else None,
            "page": data.get("html_url"), "notes": (data.get("body") or "")[:600]}


def download(url, progress=None, cancelled=None):
    path = os.path.join(tempfile.gettempdir(), "K7-COMMAND-Setup.exe")
    req = urllib.request.Request(url, headers={"User-Agent": "K7-COMMAND"})
    with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            if cancelled and cancelled():
                raise RuntimeError("انلغى التحميل")
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done * 100 // total)
    return path


def is_installed_build():
    return bool(getattr(sys, "frozen", False))
