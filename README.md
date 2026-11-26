# 学习通自动观看器 V2

在 Windows 上用 MuMu 模拟器播放学习通课程视频。打开课程任务列表，设好每段视频的等待时间，观看器就会识别橙色任务点、点击播放按钮，并在等待结束后返回列表。它通过 ADB 读取模拟器画面、发送触摸操作，电脑鼠标可以继续用于其他窗口。

早期版本见 [xuexitong-auto-watcher](https://github.com/cnxc519/xuexitong-auto-watcher)。

## 安装

准备 64 位 Windows、带 Tkinter 的 Python 3.13 和 MuMu 模拟器。将 Python 加入 PATH，在 MuMu 的 **0 号实例**安装学习通并登录。将本仓库下载并解压，或克隆到本机，在项目目录打开 PowerShell 并运行以下两行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 启动与观看

1. 双击 `0启动.bat`。启动器会按需打开 MuMu，等待安卓就绪，连接 ADB 并检查截图。
2. 在模拟器中打开学习通，进入能看到**橙色任务点**的列表。
3. 在观看器窗口设置每段视频的等待时间（默认 15 分钟，可选 1 到 120 分钟），点击 **开始运行**。程序点击播放后，会连续检查两帧画面，确认原位置的播放图标已消失，再开始计时。请按课程视频长度设置等待时间。
4. 点击 **停止运行** 可以中断等待。运行时请把模拟器留在课程页面，程序也会识别 PDF 入口和视频重试按钮。

### 用 F9+A 打开

安装 AutoHotkey v1.1.33 或更高的 **v1.1** 版本，双击项目里的 `hotkey.ahk`。按住 **F9**，再按 **A**，即可打开观看器。已经打开时会唤回原窗口。如果已有脚本注册这个组合键，继续使用原绑定即可。

## 连接和图像诊断

- **模拟器连接失败**　双击 `1诊断.bat` 查看设备、安卓版本、截图尺寸和六张按钮模板的读取结果。启动器会自动查找 MuMu。如果用了自定义安装位置，可将环境变量 `MUMU_HOME` 设为安装目录或其中的 `nx_main` 目录。
- **课程或播放按钮识别不到**　按钮大小会随模拟器分辨率和学习通界面变化。将模拟器停在目标画面，运行 `.\.venv\Scripts\python.exe check_match.py` 查看匹配度和坐标。需要更新模板时，运行 `.\.venv\Scripts\python.exe adb_screenshot.py` 保存当前画面，再裁出对应的按钮替换同名 PNG。
- **查看运行记录**　启动记录在 `launcher.log`，观看记录在 `xuexitong_watcher.log`。播放按钮点击后仍然可见时，程序会停止，并在 `diagnostics/` 保存当时的截图。
