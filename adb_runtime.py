"""Shared MuMu discovery, explicit device selection and binary screenshots."""
from pathlib import Path
import json
import logging
import os
import shutil
import subprocess
import threading
import time
import winreg

import cv2
import numpy as np

ADB_SERVER_PORT = 5041


def server_command(executable):
    # Keep this assistant separate from Android SDK tools on 5037/5038.
    return [executable, "-P", str(ADB_SERVER_PORT)]


def transport_failure(error):
    message = str(error).lower()
    return ("device" in message and "not found" in message) or any(part in message for part in (
        "device offline", "no devices", "device disconnected",
        "cannot connect to daemon", "cannot connect to adb", "protocol fault",
        "connection reset", "connection refused", "closed", "transport error"))


class AdbError(RuntimeError):
    pass


def run_process(argv, timeout=15):
    try:
        result = subprocess.run([str(a) for a in argv], capture_output=True,
                                timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AdbError(f"命令无法执行或超时：{Path(argv[0]).name}：{exc}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).decode("utf-8", errors="replace").strip()
        raise AdbError(f"{Path(argv[0]).name} 执行失败：{detail or result.returncode}")
    return result.stdout


def find_manager():
    configured = os.environ.get("MUMU_HOME")
    roots = [Path(configured)] if configured else []
    # Prefer the configured or registered installation over a stale PATH entry.
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for branch in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                       r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            try:
                with winreg.OpenKey(hive, branch) as key:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                                name = winreg.QueryValueEx(sub, "DisplayName")[0]
                                if "mumu" in name.lower():
                                    roots.append(Path(winreg.QueryValueEx(sub, "InstallLocation")[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    on_path = shutil.which("MuMuManager.exe")
    if on_path:
        roots.append(Path(on_path).parent)
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        folder = os.environ.get(variable)
        if folder:
            roots.append(Path(folder) / "Netease" / "MuMu")
    for root in roots:
        for directory in (root / "nx_main", root):
            manager = directory / "MuMuManager.exe"
            if manager.is_file() and (directory / "adb.exe").is_file():
                return manager
    raise AdbError("未找到 MuMuManager.exe 和 adb.exe。请把环境变量 MUMU_HOME 设为 MuMu 安装目录后重试。")


def instance_info(manager, index="0"):
    raw = run_process([manager, "info", "-v", "all"], timeout=10)
    try:
        instances = json.loads(raw.decode("utf-8-sig"))
        info = instances.get(str(index))
    except (ValueError, AttributeError) as exc:
        raise AdbError("无法读取 MuMu 实例信息。") from exc
    if not isinstance(info, dict):
        raise AdbError(f"MuMu 中没有编号为 {index} 的安卓设备。")
    return info


class AdbClient:
    def __init__(self, executable, serial):
        self.executable = Path(executable)
        self.serial = serial
        self._reconnect_lock = threading.Lock()

    def reconnect(self):
        with self._reconnect_lock:
            logging.warning("ADB 连接丢失，正在重新读取 MuMu 端口并恢复连接：%s", self.serial)
            last_error = None
            for attempt in range(3):
                try:
                    manager = self.executable.with_name("MuMuManager.exe")
                    info = instance_info(manager)
                    if not info.get("is_process_started") or not info.get("is_android_started"):
                        raise AdbError("MuMu 安卓设备尚未就绪")
                    serial = f"{info.get('adb_host_ip') or '127.0.0.1'}:{int(info['adb_port'])}"
                    run_process(server_command(self.executable) + ["connect", serial], timeout=5)
                    state = run_process(server_command(self.executable) + ["-s", serial, "get-state"], timeout=5)
                    if state.strip() != b"device":
                        raise AdbError("ADB 设备尚未在线")
                    self.serial = serial
                    logging.info("ADB 已自动重连：%s，服务端口 %s", serial, ADB_SERVER_PORT)
                    return
                except (AdbError, KeyError, ValueError) as exc:
                    last_error = exc
                    if attempt < 2:
                        time.sleep(1)
            raise AdbError(f"ADB 自动重连失败（已尝试 3 次）：{last_error}")

    def _invoke(self, args, timeout):
        try:
            return run_process(server_command(self.executable) + ["-s", self.serial, *args], timeout)
        except AdbError as exc:
            # Retry only an explicit transport failure. Never replay an input
            # after a timeout, when it is unknown whether the device acted on it.
            if not transport_failure(exc):
                raise
            self.reconnect()
            return run_process(server_command(self.executable) + ["-s", self.serial, *args], timeout)

    def command(self, args, timeout=15):
        return self._invoke(args, timeout).decode(
            "utf-8", errors="replace").strip()

    def screenshot_png(self):
        data = self._invoke(["exec-out", "screencap", "-p"], timeout=20)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AdbError("ADB 截图没有返回有效 PNG；请确认模拟器已启动完成。")
        if cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR) is None:
            raise AdbError("ADB 返回的截图不完整，无法解码。")
        return data

    def screenshot(self, rgb=False):
        bgr = cv2.imdecode(np.frombuffer(self.screenshot_png(), dtype=np.uint8), cv2.IMREAD_COLOR)
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB) if rgb else bgr


_client = None


def prepare_device(progress=lambda message: None, timeout=180):
    global _client
    progress("正在查找 MuMu 和 ADB…")
    manager = find_manager()
    adb = manager.with_name("adb.exe")
    info = instance_info(manager)
    if not info.get("is_process_started"):
        progress("正在启动 MuMu 安卓设备…")
        run_process([manager, "control", "-v", "0", "launch"], timeout=30)
    deadline = time.monotonic() + timeout
    last_error = "安卓系统尚未启动完成"
    while time.monotonic() < deadline:
        progress("正在等待安卓启动并连接 ADB…")
        try:
            info = instance_info(manager)
            if not info.get("is_android_started") or not info.get("adb_port"):
                time.sleep(2)
                continue
            serial = f"{info.get('adb_host_ip') or '127.0.0.1'}:{int(info['adb_port'])}"
            run_process(server_command(adb) + ["connect", serial], timeout=10)
            candidate = AdbClient(adb, serial)
            if candidate.command(["get-state"]) != "device":
                raise AdbError("ADB 设备尚未在线。")
            if candidate.command(["shell", "getprop", "sys.boot_completed"]) != "1":
                raise AdbError("安卓系统尚未完成启动。")
            candidate.screenshot_png()
            _client = candidate
            progress(f"已连接 {serial}，截图正常")
            return candidate
        except AdbError as exc:
            last_error = str(exc)
        time.sleep(2)
    raise AdbError(f"等待 MuMu 超时（{timeout} 秒）：{last_error}")


def get_client():
    return _client if _client is not None else prepare_device()


def load_image(path):
    """OpenCV imread on Windows is unreliable for non-ASCII filenames."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    except (OSError, cv2.error):
        return None
