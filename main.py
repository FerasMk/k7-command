"""K7 COMMAND — voice control for Twitch streamers."""
import sys
import traceback
import encodings.idna  # noqa: F401 — لازم يتحمّل من البداية؛ لو تحمّل من خيط ثاني يطلع «unknown encoding: idna»


def close_previous_instance():
    """Only one K7 COMMAND at a time: closes the copy that is already running."""
    import os
    import subprocess
    try:
        from k7.config import data_dir
        pid_file = os.path.join(data_dir(), "k7.pid")
        if os.path.exists(pid_file):
            with open(pid_file) as f:
                old = int(f.read().strip() or 0)
            if old and old != os.getpid() and sys.platform == "win32":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                out = subprocess.run(["tasklist", "/fi", f"PID eq {old}", "/fo", "csv", "/nh"],
                                     capture_output=True, text=True, creationflags=flags).stdout.lower()
                if "python" in out or "k7 command" in out:
                    subprocess.run(["taskkill", "/pid", str(old), "/f"], capture_output=True, creationflags=flags)
        if sys.platform == "win32":
            # نسخ قديمة شغالة بدون ملف PID (من قبل هذا التحديث)
            me = os.getpid()
            ps = ("Get-CimInstance Win32_Process -Filter \"name='pythonw.exe'\" | Where-Object { "
                  "$_.ProcessId -ne " + str(me) + " -and $_.ProcessId -ne " + str(os.getppid()) +
                  " -and $_.CommandLine -match 'main\\.py\"?\\s*(--minimized)?\\s*$' } | "
                  "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           timeout=20)
        with open(pid_file, "w") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass


def main():
    try:
        from k7.ui import run
    except ImportError as e:
        msg = (f"فيه مكتبة ناقصة: {e}\n\nشغّل البرنامج من ملف «START.bat» عشان يثبت المكتبات تلقائياً.")
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "K7 COMMAND", 0x10)
        except Exception:
            print(msg)
        return 1
    close_previous_instance()
    try:
        return run(sys.argv)
    except Exception:
        err = traceback.format_exc()
        try:
            from k7.config import data_dir
            import os
            with open(os.path.join(data_dir(), "crash.log"), "w", encoding="utf-8") as f:
                f.write(err)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    sys.exit(main())
