"""One-click MuMu -> Android ready -> targeted ADB -> watcher GUI."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import json
import logging
from logging.handlers import RotatingFileHandler
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
TITLE = "学习通自动观看器 (ADB版)"
START_TITLE = "学习通助手 — 正在准备"


def acquire_instance():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel.CreateMutexW(None, False, "Local\\CNXC_Xuexitong_ADB_Launcher")
    if not handle:
        raise OSError(ctypes.get_last_error(), "无法创建启动锁")
    if ctypes.get_last_error() == 183:
        user = ctypes.WinDLL("user32", use_last_error=True)
        user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user.FindWindowW.restype = wintypes.HWND
        user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user.SetForegroundWindow.argtypes = [wintypes.HWND]
        hwnd = user.FindWindowW(None, TITLE) or user.FindWindowW(None, START_TITLE)
        if hwnd:
            user.ShowWindow(hwnd, 9)
            user.SetForegroundWindow(hwnd)
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle(handle)
        return None
    return handle


def diagnose():
    from adb_runtime import prepare_device, load_image
    client = prepare_device()
    screen = client.screenshot()
    templates = {}
    for name in ("orange_button.png", "play_button.png", "play_button_2.png",
                 "play_button_3.png", "pdf.png", "retry.png"):
        img = load_image(HERE / name)
        templates[name] = {"readable": img is not None,
                           "size": [img.shape[1], img.shape[0]] if img is not None else None,
                           "fits_screen": bool(img is not None and img.shape[0] <= screen.shape[0]
                                               and img.shape[1] <= screen.shape[1])}
    result = {"adb": str(client.executable), "serial": client.serial,
              "android": client.command(["shell", "getprop", "ro.build.version.release"]),
              "screenshot": [screen.shape[1], screen.shape[0]], "templates": templates}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(t["readable"] and t["fits_screen"] for t in templates.values()) else 1


def main():
    if "--check" in sys.argv:
        try:
            return diagnose()
        except Exception as exc:
            print(f"启动诊断失败：{exc}", file=sys.stderr)
            return 1
    mutex = acquire_instance()
    if mutex is None:
        return 0
    log = logging.getLogger("launcher")
    log.setLevel(logging.INFO)
    log.propagate = False
    handler = RotatingFileHandler(HERE / "launcher.log", maxBytes=512_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    root = tk.Tk()
    root.title(START_TITLE)
    root.geometry("430x150")
    root.resizable(False, False)
    label = ttk.Label(root, text="正在准备 MuMu…", wraplength=390)
    label.pack(padx=20, pady=(25, 15))
    bar = ttk.Progressbar(root, mode="indeterminate", length=380)
    bar.pack(padx=20)
    bar.start()
    events = queue.Queue()
    result = {}

    def report(message):
        log.info(message)
        events.put(("progress", message))

    def prepare():
        try:
            from adb_runtime import prepare_device, run_process
            client = prepare_device(report)
            try:
                run_process([client.executable.with_name("MuMuManager.exe"),
                             "control", "-v", "0", "show_window"], timeout=10)
            except Exception:
                log.warning("MuMu 已连接，但显示模拟器窗口失败", exc_info=True)
            events.put(("ready", client.serial))
        except Exception as exc:
            log.exception("Startup failed")
            events.put(("error", str(exc)))

    def poll():
        try:
            while True:
                event, value = events.get_nowait()
                if event == "progress":
                    label.configure(text=value)
                else:
                    result[event] = value
                    root.destroy()
                    return
        except queue.Empty:
            pass
        root.after(100, poll)

    threading.Thread(target=prepare, daemon=True).start()
    root.after(100, poll)
    root.mainloop()
    if "error" in result:
        messagebox.showerror("学习通助手启动失败", result["error"] + "\n\n详细记录：" + str(HERE / "launcher.log"))
        return 1
    if "ready" not in result:  # User closed the progress window.
        return 0
    try:
        from xuexitong_auto_watcher_adb import AutoWatcherGUI
        app = AutoWatcherGUI()
        app.status.configure(text="状态：ADB 已连接 · 截图正常", fg="#16A34A")
        app.run()
    except Exception as exc:
        log.exception("GUI failed")
        messagebox.showerror("学习通助手出错", str(exc))
        return 1
    finally:
        # Keep the mutex alive for the entire GUI lifetime.
        kernel = ctypes.WinDLL("kernel32")
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
