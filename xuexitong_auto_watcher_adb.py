#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
学习通自动观看脚本（ADB 模拟器版 · 模板匹配）
模板图片位于本目录，ADB 从当前 MuMu 安装目录自动定位
"""

import time
import logging
import threading
import os

import cv2
import numpy as np
import tkinter as tk
from tkinter import ttk, messagebox
from adb_runtime import get_client, load_image

# ===================== 路径配置 =====================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ===================== 参数配置 =====================
DEFAULT_VIDEO_WAIT_TIME = 15  # 分钟
CLICK_DELAY = 0.5
PAGE_LOAD_DELAY = 2
COURSE_ENTRY_DELAY = 3
LOG_FILE = os.path.join(SCRIPT_DIR, "xuexitong_watcher.log")


# ===================== ADB 工具 =====================
def adb_command(args):
    return get_client().command(args)


def adb_screenshot():
    return get_client().screenshot(rgb=True)


class WatcherStopped(Exception):
    pass


def adb_tap(x, y):
    """ADB 点击"""
    adb_command(["shell", "input", "tap", str(int(x)), str(int(y))])
    time.sleep(CLICK_DELAY)


def adb_swipe(x1, y1, x2, y2, duration=300):
    """ADB 滑动"""
    adb_command(["shell", "input", "swipe",
                 str(int(x1)), str(int(y1)),
                 str(int(x2)), str(int(y2)),
                 str(duration)])
    time.sleep(1)


def adb_back():
    """ADB 返回键"""
    adb_command(["shell", "input", "keyevent", "4"])
    time.sleep(PAGE_LOAD_DELAY)


# ===================== 核心逻辑 =====================
class XuexitongAutoWatcher:
    def __init__(self, video_wait_time):
        self.running = False
        self.stop_event = threading.Event()
        self.error = None
        self.video_wait_time = video_wait_time * 60
        self.clicked_courses = []
        self.stats = {"total": 0, "completed": 0, "failed": 0}
        self._setup_logging()

    def _setup_logging(self):
        for h in logging.root.handlers[:]:
            logging.root.removeHandler(h)
            h.close()
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(levelname)s - %(message)s",
            handlers=[
                logging.FileHandler(LOG_FILE, encoding="utf-8"),
                logging.StreamHandler(),
            ],
        )

    # ---------- 基础 ----------
    def stop(self):
        self.running = False
        self.stop_event.set()

    def _check_stopped(self):
        if self.stop_event.is_set():
            raise WatcherStopped()

    def _wait(self, seconds):
        if self.stop_event.wait(seconds):
            raise WatcherStopped()

    def capture_screen(self):
        self._check_stopped()
        return adb_screenshot()

    def scroll_page(self, scroll_amount=510, delay=2):
        """向下滚动页面（模拟器向上滑动）"""
        logging.info("尝试滚动页面重新检测课程")
        # 获取屏幕尺寸，从中部向上滑动
        size_out = adb_command(["shell", "wm", "size"])
        # 解析 Physical size: 1080x1920
        w, h = 1080, 1920
        for line in size_out.split("\n"):
            if "x" in line:
                parts = line.strip().split(":")[-1].strip()
                try:
                    w, h = map(int, parts.split("x"))
                except ValueError:
                    pass
                break
        cx = w // 2
        cy_start = h // 2 + scroll_amount // 2
        cy_end = cy_start - scroll_amount
        adb_swipe(cx, cy_start, cx, cy_end, duration=300)
        self._wait(delay)

    # ---------- 已点击课程判断 ----------
    def is_course_clicked(self, pos, threshold=30):
        x, y = pos
        for cx, cy in self.clicked_courses:
            if abs(x - cx) <= threshold and abs(y - cy) <= threshold:
                return True
        return False

    # =========================================================
    # 模板匹配通用方法
    # =========================================================
    def _match_template(self, screenshot, template_filename, threshold=0.8, find_all=False):
        """通用模板匹配，返回坐标列表(多匹配)或单个坐标(单匹配)"""
        template_path = os.path.join(SCRIPT_DIR, template_filename)
        if screenshot is None:
            return [] if find_all else None
        template = load_image(template_path)
        if template is None:
            logging.error(f"未找到模板文件: {template_path}")
            return [] if find_all else None

        screen_bgr = cv2.cvtColor(screenshot, cv2.COLOR_RGB2BGR)
        th, tw = template.shape[:2]
        if th > screen_bgr.shape[0] or tw > screen_bgr.shape[1]:
            logging.error(f"模板大于截图，请重新制作模板: {template_filename}")
            return [] if find_all else None

        result = cv2.matchTemplate(screen_bgr, template, cv2.TM_CCOEFF_NORMED)

        if find_all:
            ys, xs = np.where(result >= threshold)
            points = [(int(x + tw // 2), int(y + th // 2)) for x, y in zip(xs, ys)]
            # 去重
            unique = []
            for p in points:
                if all(abs(p[0] - q[0]) > 30 or abs(p[1] - q[1]) > 30 for q in unique):
                    unique.append(p)
            return unique
        else:
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            logging.info(f"{template_filename} 匹配度：{max_val:.3f}")
            if max_val < threshold:
                return None
            x, y = max_loc
            return (int(x + tw // 2), int(y + th // 2))

    def find_orange_courses_by_template(self, screenshot, threshold=0.8):
        return self._match_template(screenshot, "orange_button.png", threshold, find_all=True)

    def find_play_button(self, screenshot, threshold=0.7):
        return self._match_template(screenshot, "play_button.png", threshold)

    def find_play_button_2(self, screenshot, threshold=0.7):
        return self._match_template(screenshot, "play_button_2.png", threshold)

    def find_best_play_button(self, screenshot, threshold=0.80, region=None, log_scores=True):
        """Compare every play template; list order must not choose the click target."""
        if screenshot is None:
            return None
        screen_bgr = cv2.cvtColor(screenshot, cv2.COLOR_RGB2BGR)
        x0, y0 = 0, 0
        if region is not None:
            x0, y0, x1, y1 = region
            x0, y0 = max(0, x0), max(0, y0)
            screen_bgr = screen_bgr[y0:min(y1, screen_bgr.shape[0]),
                                    x0:min(x1, screen_bgr.shape[1])]
        candidates = []
        filenames = sorted(name for name in os.listdir(SCRIPT_DIR)
                           if name.startswith("play_button") and name.lower().endswith(".png"))
        for filename in filenames:
            template = load_image(os.path.join(SCRIPT_DIR, filename))
            if template is None:
                continue
            h, w = template.shape[:2]
            if h > screen_bgr.shape[0] or w > screen_bgr.shape[1]:
                continue
            result = cv2.matchTemplate(screen_bgr, template, cv2.TM_CCOEFF_NORMED)
            _, score, _, pos = cv2.minMaxLoc(result)
            center = (int(x0 + pos[0] + w // 2), int(y0 + pos[1] + h // 2))
            if log_scores:
                logging.info("播放候选 %s：匹配度 %.3f，位置 %s，门槛 %.2f",
                             filename, score, center, threshold)
            if np.isfinite(score) and score >= threshold:
                candidates.append({"template": filename, "score": score, "pos": center})
        return max(candidates, key=lambda item: item["score"]) if candidates else None

    def wait_for_play_button(self, screenshot, timeout=12):
        """Allow content to load before deciding that no play button exists."""
        deadline = time.monotonic() + timeout
        while True:
            self._check_stopped()
            candidate = self.find_best_play_button(screenshot)
            if candidate is not None:
                return candidate, screenshot
            if self.find_pdf_button(screenshot) is not None or time.monotonic() >= deadline:
                return None, screenshot
            logging.info("尚未找到可靠的播放按钮，等待页面加载后重试")
            self._wait(1)
            screenshot = self.capture_screen()

    def _save_playback_failure(self, screenshot):
        directory = os.path.join(SCRIPT_DIR, "diagnostics")
        os.makedirs(directory, exist_ok=True)
        filename = os.path.join(directory, time.strftime("playback_failed_%Y%m%d_%H%M%S.png"))
        ok, data = cv2.imencode(".png", cv2.cvtColor(screenshot, cv2.COLOR_RGB2BGR))
        if ok:
            data.tofile(filename)
            logging.error("播放失败现场截图：%s", filename)

    def start_video(self, candidate, verify_timeout=10):
        """A tap alone is not success: the play overlay must disappear stably."""
        logging.info("选择播放按钮 %s：匹配度 %.3f，点击 %s",
                     candidate["template"], candidate["score"], candidate["pos"])
        self.click_pos(candidate["pos"])
        x, y = candidate["pos"]
        region = (x - 90, y - 90, x + 90, y + 90)
        deadline = time.monotonic() + verify_timeout
        absent_frames = 0
        screenshot = None
        while time.monotonic() < deadline:
            self._wait(1)
            screenshot = self.capture_screen()
            remaining = self.find_best_play_button(screenshot, region=region, log_scores=False)
            absent_frames = absent_frames + 1 if remaining is None else 0
            if absent_frames >= 2:
                logging.info("点击位置的播放按钮连续两次截图均已消失，开始视频等待")
                return
        if screenshot is not None:
            self._save_playback_failure(screenshot)
        raise RuntimeError("点击后播放按钮仍然存在，已停止，避免未播放却直接等待。请检查视频加载或按钮模板。")

    def find_pdf_button(self, screenshot, threshold=0.85):
        return self._match_template(screenshot, "pdf.png", threshold)

    def find_retry_button(self, screenshot, threshold=0.9):
        return self._match_template(screenshot, "retry.png", threshold)

    # ---------- 点击操作 ----------
    def click_pos(self, pos):
        self._check_stopped()
        if not pos:
            return False
        adb_tap(pos[0], pos[1])
        return True

    # ---------- 视频等待 ----------
    def wait_video(self):
        self._wait(self.video_wait_time)
        return self.running

    # ---------- 主流程 ----------
    def run(self):
        self.running = True
        try:
            self._check_stopped()
            adb_command(["get-state"])
            self._run_courses()
        except WatcherStopped:
            logging.info("已停止运行")
        except Exception as exc:
            self.error = str(exc)
            logging.exception("运行停止：%s", exc)
        finally:
            self.running = False

    def _run_courses(self):
        while self.running:
            screen = self.capture_screen()
            if screen is None:
                time.sleep(2)
                continue

            all_courses = self.find_orange_courses_by_template(screen)
            courses = [pos for pos in all_courses if not self.is_course_clicked(pos)]

            logging.info(f"橙色课程 {len(all_courses)} 个，未点击 {len(courses)} 个")

            if not courses:
                self.scroll_page()
                screen = self.capture_screen()
                if screen is None:
                    continue

                all_courses = self.find_orange_courses_by_template(screen)
                courses = [pos for pos in all_courses if not self.is_course_clicked(pos)]

                if not courses:
                    logging.info("所有可点击课程已处理完")
                    break
                else:
                    logging.info(f"滚动后发现 {len(courses)} 个新课程，继续处理")
                    self.clicked_courses.clear()
                    continue

            course_pos = courses[0]

            if not self.click_pos(course_pos):
                self.stats["failed"] += 1
                continue

            self.clicked_courses.append(course_pos)
            logging.info(f"记录已点击课程坐标：{course_pos}")

            self._wait(COURSE_ENTRY_DELAY)
            screen = self.capture_screen()

            play_candidate, screen = self.wait_for_play_button(screen)

            if play_candidate:
                self.start_video(play_candidate)
                self.wait_video()
                screen = self.capture_screen()
                retry_pos = self.find_retry_button(screen)
                if retry_pos:
                    self.click_pos(retry_pos)
                    self.wait_video()
                self.stats["completed"] += 1
                adb_back()

            else:
                logging.warning("未找到播放按钮，查找pdf")
                pdf_pos = self.find_pdf_button(screen)
                if pdf_pos:
                    self.click_pos(pdf_pos)
                    self._wait(5)
                    self.stats["completed"] += 1
                    adb_back()
                else:
                    logging.warning("未找到pdf和播放按钮，跳过该课程")

            adb_back()

        self.running = False


# ===================== GUI =====================
class AutoWatcherGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("学习通自动观看器 (ADB版)")
        self.root.geometry("440x610")
        self.root.resizable(False, False)
        self.root.configure(bg="#F3F4F6")

        self.watcher = None
        self.thread = None
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        self._build()
        self._update_time()

    def _build(self):
        # ================= 标题区 =================
        header = tk.Frame(self.root, bg="#4338CA", height=90)
        header.pack(fill="x")

        tk.Label(
            header,
            text="学习通自动观看器",
            bg="#4338CA",
            fg="white",
            font=("微软雅黑", 22, "bold")
        ).pack(pady=(18, 0))

        tk.Label(
            header,
            text="ADB 模拟器版 · 模板匹配",
            bg="#4338CA",
            fg="#C7D2FE",
            font=("微软雅黑", 10)
        ).pack()

        # ================= 主体卡片 =================
        card = tk.Frame(
            self.root,
            bg="white",
            highlightthickness=1,
            highlightbackground="#E5E7EB"
        )
        card.pack(padx=20, pady=20, fill="both", expand=True)

        # ================= 使用说明 =================
        tk.Label(
            card,
            text="使用说明",
            bg="white",
            fg="#111827",
            font=("微软雅黑", 14, "bold")
        ).pack(anchor="w", padx=20, pady=(15, 5))

        tips = (
            "1. 模拟器启动和 ADB 连接已自动完成\n"
            "2. 打开学习通，进入需要处理的课程列表\n"
            "3. 设置等待时间，再点“开始运行”\n"
            "4. 运行期间请勿手动操作模拟器"
        )

        tk.Label(
            card,
            text=tips,
            justify="left",
            bg="#F9FAFB",
            fg="#374151",
            font=("微软雅黑", 10),
            padx=12,
            pady=8
        ).pack(fill="x", padx=20, pady=8)

        # ================= 参数设置 =================
        tk.Label(
            card,
            text="参数设置",
            bg="white",
            fg="#111827",
            font=("微软雅黑", 14, "bold")
        ).pack(anchor="w", padx=20, pady=(15, 5))

        opt = tk.Frame(card, bg="white")
        opt.pack(anchor="w", padx=20, pady=10)

        tk.Label(
            opt,
            text="视频等待时间（分钟）",
            bg="white",
            fg="#374151",
            font=("微软雅黑", 11)
        ).pack(side=tk.LEFT)

        self.wait_time = tk.IntVar(value=DEFAULT_VIDEO_WAIT_TIME)
        ttk.Spinbox(
            opt,
            from_=1,
            to=120,
            width=8,
            textvariable=self.wait_time
        ).pack(side=tk.LEFT, padx=12)

        # ================= 控制按钮 =================
        btns = tk.Frame(card, bg="white")
        btns.pack(pady=25)

        self.start_btn = tk.Button(
            btns,
            text="▶ 开始运行",
            width=13,
            bg="#22C55E",
            fg="white",
            font=("微软雅黑", 11, "bold"),
            relief="flat",
            command=self.start
        )

        self.stop_btn = tk.Button(
            btns,
            text="⏹ 停止运行",
            width=13,
            bg="#EF4444",
            fg="white",
            font=("微软雅黑", 11, "bold"),
            relief="flat",
            state=tk.DISABLED,
            command=self.stop
        )

        self.start_btn.pack(side=tk.LEFT, padx=8, ipady=8)
        self.stop_btn.pack(side=tk.LEFT, padx=8, ipady=8)

        # ================= 状态区 =================
        status_frame = tk.Frame(card, bg="#F9FAFB")
        status_frame.pack(fill="x", padx=20, pady=(10, 20))

        self.status = tk.Label(
            status_frame,
            text="状态：就绪",
            wraplength=340,
            justify="left",
            bg="#F9FAFB",
            fg="#6B7280",
            font=("微软雅黑", 10, "bold")
        )
        self.status.pack(anchor="w", pady=4)

        self.time_label = tk.Label(
            status_frame,
            text="运行时间：00:00:00",
            bg="#F9FAFB",
            fg="#9CA3AF",
            font=("微软雅黑", 10)
        )
        self.time_label.pack(anchor="w")

    # ================= 控制逻辑 =================
    def start(self):
        if self.thread and self.thread.is_alive():
            return
        try:
            minutes = self.wait_time.get()
            if not 1 <= minutes <= 120:
                raise ValueError()
        except (ValueError, tk.TclError):
            messagebox.showerror("时间设置", "请输入 1 到 120 之间的分钟数。", parent=self.root)
            return
        self.watcher = XuexitongAutoWatcher(minutes)
        self.thread = threading.Thread(target=self.watcher.run, daemon=True)
        self.thread.start()
        self.start_time = time.time()
        self.status.config(text="状态：运行中", fg="#16A34A")
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

    def stop(self):
        if self.watcher:
            self.watcher.stop()
        self.status.config(text="状态：正在停止…", fg="#DC2626")
        self.stop_btn.config(state=tk.DISABLED)

    def _close(self):
        if self.watcher:
            self.watcher.stop()
        self.root.destroy()

    def _update_time(self):
        if self.thread:
            if self.thread.is_alive():
                t = int(time.time() - self.start_time)
                self.time_label.config(text=f"运行时间：{t//3600:02d}:{t%3600//60:02d}:{t%60:02d}")
            else:
                if self.watcher.error:
                    self.status.config(text="状态：出错，已停止", fg="#DC2626")
                    messagebox.showerror("运行已停止", self.watcher.error, parent=self.root)
                else:
                    stopped = self.watcher.stop_event.is_set()
                    self.status.config(text="状态：已停止" if stopped else "状态：本轮处理结束", fg="#6B7280")
                self.thread = None
                self.start_btn.config(state=tk.NORMAL)
                self.stop_btn.config(state=tk.DISABLED)
        self.root.after(500, self._update_time)

    def run(self):
        self.root.mainloop()


# ===================== 入口 =====================
if __name__ == "__main__":
    from launch import main
    raise SystemExit(main())
