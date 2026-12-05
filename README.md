# 延时屏录器

Windows 多屏延时截图与录屏工具。主界面使用 WebView2 + HTML/CSS/JS，后端使用 Python、Win32、DXGI/BitBlt/Pillow 和 ffmpeg。

## 效果图

### 录制主界面

![录制主界面](docs/images/main-recording.png)

### 合成视频

![合成视频](docs/images/compose-video.png)

### 迷你悬浮窗

<p align="center">
  <img src="docs/images/mini-window.png" alt="迷你悬浮窗" width="506">
</p>

## 主要功能

- DXGI 或 CPU 抓取，由用户手动选择，失败时绝不自动回退。
- 多显示器拓扑校验与屏幕选择。
- 可选择叠加鼠标位置示意。
- 正常窗口与 `156×28` 直角迷你窗。
- 九套主题、独立背景图、背景压暗和可调模糊。
- 帧率预设步进器：12、15、24、30、60，也可手动输入。
- 将截图序列分别合成为每块屏幕的 MP4。

## 运行环境

- Windows 10/11 x64。
- 64 位 Python 3.10 或更高版本，推荐 Python 3.12 x64。
- Microsoft Edge WebView2 Runtime。
- ffmpeg 可加入 `PATH`，也可在 `%LOCALAPPDATA%\TimelapseRecorder\ffmpeg.txt` 写入 `ffmpeg.exe` 的完整路径。

**交接包不包含 Python 运行环境，也不包含 `.venv`、`runtime` 或 ffmpeg。** 运行环境会安装在：

```text
%LOCALAPPDATA%\TimelapseRecorder\runtime
```

## 首次安装

1. 安装 64 位 Python 3.12，并确保 `python.exe` 或 `py.exe` 可用。
2. 双击程序目录中的 `安装环境.bat`。脚本会创建包外虚拟环境，并安装 `requirements.txt`。
3. 根据脚本末尾的环境预检结果处理缺失项。
4. 双击 `延时屏录器.exe`。

DXGI 依赖必须使用带 OpenCV 的扩展安装，因此 `requirements.txt` 中明确写为：

```text
dxcam[cv2]>=0.3.0
```

手动安装时也应使用：

```powershell
python -m pip install -r requirements.txt
```

不要只安装 `dxcam`，否则 DXGI 初始化或抓取时会缺少 `cv2`。

## 启动方式

双击 `延时屏录器.exe`。启动器查找顺序为：

1. `%LOCALAPPDATA%\TimelapseRecorder\launcher.txt`
2. `%LOCALAPPDATA%\TimelapseRecorder\runtime\Scripts\pythonw.exe`
3. 程序目录 `.venv`（仅兼容旧包）
4. 系统 `PATH` 中的 `pythonw.exe` / `python.exe`

`启动延时屏录器.bat` 保留作为命令行备用入口。若缺少 Python 或依赖，应用入口会写出中文错误日志和弹窗，不会静默退出。

## 配置与日志

- 配置文件：`%LOCALAPPDATA%\TimelapseRecorder\config.json`
- 启动日志：`%LOCALAPPDATA%\TimelapseRecorder\startup.log`
- 启动错误：`%LOCALAPPDATA%\TimelapseRecorder\startup_error.log`
- 运行 PID：`%LOCALAPPDATA%\TimelapseRecorder\app.pid`

即使直接运行 `python app_web_v3.py`，配置也不会写入程序目录。需要恢复首次运行状态时，双击 `重置开发包配置.bat`。

## 常见问题

- 双击无反应：确认 WebView2 已安装，并查看 `startup_error.log`。
- DXGI 初始化失败：程序只会重试 DXGI，不会自动改用 CPU 抓取。
- 多屏拓扑变化：重新打开程序或刷新显示器列表后再开始录制。
- 合成失败：确认 ffmpeg 可在 `PATH` 中找到，或配置 `ffmpeg.txt`。
- 关闭脚本：`关闭延时屏录器.bat` 按 `app.pid` 结束对应进程树，不再按命令行关键字误杀其他副本。

## 许可证

本项目使用 MIT License，详见 [LICENSE](LICENSE)。
