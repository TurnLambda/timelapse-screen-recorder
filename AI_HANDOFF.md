# 延时屏录器 - AI 开发交接说明

稳定基线日期：2026-09-20  
产品名称：延时屏录器  
主入口：`app_web_v3.py`  
主界面：`webui_v3/index.html`、`webui_v3/style.css`、`webui_v3/app.js`

## 1. 不可破坏的产品约束

1. 抓取方式由用户手动选择，DXGI 失败只能重试 DXGI，绝不自动切换 BitBlt/Pillow。
2. 多屏录制必须保留屏幕编号、物理坐标和拓扑校验逻辑。
3. 迷你窗尺寸固定为 `156×28`，直角方块风格，不使用圆角。
4. 普通窗口默认尺寸为 `1120×1100`，原生最小尺寸为无限制；窗口尺寸会被记忆。
5. 迷你窗展开按钮使用四角向外图标。进入迷你模式时播放一次短促亮边/扫光提示。
6. 进入迷你窗时，迷你窗“展开”按钮中心对齐主窗口“迷你”按钮的屏幕中心，不读取鼠标坐标。
8. 退出迷你窗时，普通窗口恢复到进入前的位置和尺寸。
9. 空闲状态不得保留持续动画、全屏噪点或零值模糊滤镜。

## 2. 文件职责

- `app_web_v3.py`：pywebview 后端、窗口管理、录制任务、配置和前端 API。
- `webui_v3/index.html`：完整主界面和迷你窗 DOM。
- `webui_v3/style.css`：九套主题、布局、迷你窗、性能和动画规则。
- `webui_v3/app.js`：前端状态、配置、录制控制、迷你窗切换、拖拽和合成 UI。
- `monitors.py`：Win32 显示器枚举、DPI 和拓扑比较。
- `dxcamgrab.py`：DXGI 桌面复制抓取。
- `fastgrab.py`：BitBlt/Pillow CPU 抓取路径。
- `make_video.py`：ffmpeg 查找、会话枚举和视频合成。查找顺序包含 `FFMPEG` 环境变量、`%LOCALAPPDATA%\TimelapseRecorder\ffmpeg.txt`、程序目录和系统 `PATH`。输出文件名包含会话时间戳和 screenN，避免跨会话重名。
- `native_dialog.py`：Win32 文件夹选择对话框。
- `延时屏录器.exe`：开发包中的正式图形启动入口，带程序图标与产品元数据。
- `launcher.cs`、`build_launcher.ps1`：启动器源码与重新编译脚本。
- `启动延时屏录器.bat`：命令行备用启动入口。
- `make_shortcuts.py`：创建桌面快捷方式，并保护正式启动器名称资源。
- `icon_screenrecorder.ico`：程序运行图标。
- `icon_screenrecorder_v14.ico`：桌面快捷方式图标。

## 3. 前端与后端通信

JavaScript 通过：

```js
backend("method_name", ...args)
```

调用 pywebview 暴露的 `Api` 实例方法。主要接口包括：

- `bootstrap`
- `save_config`
- `get_screens`
- `start_recording`、`pause_recording`、`stop_recording`、`get_status`
- `enter_compact`、`exit_compact`
- `begin_window_drag`、`move_window_drag`、`end_window_drag`
- `list_sessions`、`start_compose`、`get_compose_status`
- `choose_background`、`disk_info`、`pick_folder`、`open_folder`

## 4. 录制架构

`GrabBackend` 根据配置创建 DXGI、BitBlt 或 Pillow 抓取器。`录制任务` 在后台线程按间隔抓取每块屏幕并保存为 JPG/PNG。

关键点：

- `monitors.取显示器()` 返回逻辑坐标，抓取前转换为物理坐标。
- 每块屏幕写入 `screenN` 子目录。
- `stop_flag` 和 `paused` 受锁保护。
- 暂停时间从最终录制时长中扣除。
- `record_cursor` 只叠加位置示意，不复制系统全部鼠标形态。

## 5. 迷你窗实现和关键坑

迷你窗使用同一个 pywebview 窗口，通过 CSS `body.compact`、原生窗口样式和 `window.resize()` 切换。

需要严格遵守：

1. 禁止反复设置 pywebview 的 `window.on_top`。重复切换会在若干轮后卡死。
   - 当前实现使用 `_set_topmost()`，通过 Win32 `SetWindowPos` 设置 `HWND_TOPMOST/HWND_NOTOPMOST`。
2. 禁止在 pywebview API 线程直接修改 WinForms 的 `FormBorderStyle`、`MinimumSize`、`BackColor` 等属性。
3. `enter_compact()` 和 `exit_compact()` 必须由 `_compact_transition_lock` 串行化，避免快速点击导致重叠切换。
4. 进入前保存普通窗口的位置和尺寸；退出后恢复。
5. `EnumDisplayMonitors` 回调中的 HMONITOR 是 64 位句柄。调用 `GetMonitorInfoW` 前必须设置 `argtypes=[c_void_p, POINTER(MONITORINFOEXW)]`，否则会被默认截断成 c_int，导致部分显示器漏枚举。
6. 多显示器与 DPI：迷你窗定位、跨屏拖动和普通窗恢复必须使用 Win32 物理坐标。JS 只发送迷你按钮的客户区中心，后端通过 ClientToScreen、目标显示器 DPI 和 MonitorFromPoint 工作区计算最终矩形。禁止直接混用 window.screenX/screenY 与 pywebview 逻辑坐标。
7. 迷你窗定位：
   - JS 通过 `miniModeBtn.getBoundingClientRect()` 获取按钮客户区中心。
   - 后端通过 `COMPACT_EXPAND_CENTER=(141,14)` 反推窗口左上角。
   - 任何布局变化都必须同步更新该常量。
8. 迷你窗尺寸常量：
   - `COMPACT_SIZE=(156,28)`
   - CSS 中迷你按钮为 `22×22` 直角按钮。
9. 迷你窗进入提示动画只播放一次，禁止改成无限动画。
回归测试必须包含：

- 进入 → 退出，连续至少 20 轮。
- 每轮检查窗口仍为 `156×28`、按钮可点、拖动正常。
- 快速连续点击进入/退出不应重叠执行。

## 6. UI 性能

正常窗口静态显示不得产生持续 GPU 占用尖峰。当前性能规则：

- 已移除全屏 `feTurbulence` 噪点。
- 已移除状态圆环的无限旋转动画。
- 背景模糊为 0 时，`--bg-filter` 必须为 `none`。
- 毛玻璃模糊为 0 时，`--glass-filter` 必须为 `none`。
- 外观抽屉和 toast 只在可见时启用毛玻璃。
- `renderStatus()` 使用 `renderKey` 去重，空闲时不重复写 DOM。

修改主题或样式后，应观察任务管理器中的 CPU、GPU 和 WebView2 GPU 进程。

## 8. 主题和背景

`applyBackground()` 负责：

- 设置 `body.dataset.mode`。
- 设置 `--bg-image`。
- 设置背景模糊、压暗和毛玻璃参数。
- 同步外观面板控件。
- 调用 `setPerformanceFilters()`。

主题预览卡必须在“未选中”状态也显示正确颜色。不要只把正确颜色写在 `body[data-mode=...] .bg-xxx` 规则中。

樱花主题曾出现该问题：基础 `.bg-sakura` 必须与选中态一样是浅粉渐变。

## 9. 合成视频

- `startCompose()` 发送会话目录、FPS、CRF 和目标屏幕。
- `_compose_worker()` 按 `screenN` 子目录逐块合成 MP4。
- FPS 输入是自定义步进器，预设为 `[12,15,24,30,60]`。
- 手动输入任意 FPS 时，上下按钮跳到相邻预设挡位。
- CRF 是恒定质量参数：
  - 越小：质量越高、文件越大。
  - 越大：质量越低、文件越小。
  - 默认 20，常用 18～23。

## 9. 配置

`config.json` 由后端读写。前端修改后通过 `save_config` 持久化。

重要字段：

- `interval`
- `quality`
- `resolution`
- `save_format`
- `capture`
- `screens`
- `output_dir`、`session_root`
- `theme_mode`
- `background_mode`、`background_path`
- `background_blur`、`glass_blur`、`background_dim`
- `record_cursor`
- `web_window`

默认性能配置应为：

- `background_blur: 0`
- `glass_blur: 10`
- `background_dim: 5`（最亮档）

启动行为：

- 首次运行且没有配置文件时，输出目录和合成录制目录保持空。
- 已有配置文件时，输出目录恢复上次保存值；选择目录后必须立即持久化。
- 首次运行且没有配置文件时，显示器列表和会话列表为空。
- 已有配置文件时，恢复显示器列表、屏幕选择和合成视频会话列表。
- 用户刷新后仍需可手动重新加载。

## 10. 进程名与启动器

仅把 Python 启动器重命名为“延时屏录器.exe”不够。任务管理器读取 EXE 的版本资源。

正式做法：

1. 复制 `pythonw.exe` 为 `Scripts\TimelapseRecorder.exe`。
2. 写入：
   - `FileDescription = 延时屏录器`
   - `ProductName = 延时屏录器`
   - `InternalName = 延时屏录器`
   - `OriginalFilename = TimelapseRecorder.exe`
3. 将桌面快捷方式指向该启动器。

`make_shortcuts.py` 不会覆盖已存在的同名正式启动器，并把本机使用的启动器路径写到：

`%LOCALAPPDATA%\TimelapseRecorder\launcher.txt`

该文件不属于源码包，避免把个人安装路径写进 ZIP。交接包不包含 `.venv`、`runtime`、`tools` 或 ffmpeg。

启动器查找顺序：

1. `%LOCALAPPDATA%\TimelapseRecorder\launcher.txt`
2. `%LOCALAPPDATA%\TimelapseRecorder\runtime\Scripts\pythonw.exe`
3. 程序目录 `.venv`（仅兼容旧包）
4. 系统 `PATH`

新机器先安装 64 位 Python 3.12，再双击 `安装环境.bat`。该脚本在包外创建虚拟环境并安装 `requirements.txt`；DXGI 依赖必须写成 `dxcam[cv2]>=0.3.0`。

开发包批处理会设置：

`TIMELAPSE_CONFIG_PATH=%LOCALAPPDATA%\TimelapseRecorder\config.json`

桌面版和开发包统一优先使用 pywebview 文件夹对话框；旧式 Win32 浏览框仅作为兜底。`TIMELAPSE_DIALOG_MODE` 仅为兼容旧行为保留。

因此开发包运行时不会在源码目录生成 `config.json`，也不会与桌面快捷方式共享参数。

## 11. 修改后的最低验证

```powershell
python -m py_compile app_web_v3.py preflight.py monitors.py dxcamgrab.py fastgrab.py make_video.py native_dialog.py make_shortcuts.py
node --check webui_v3\app.js
```

功能验证：

- 正常窗口与最小缩放。
- 九套主题和樱花未选中预览。
- 背景图、压暗和模糊。
- DXGI 手动选择失败后不自动回退。
- 多屏选择与拓扑图。
- 开始、暂停、继续、停止。
- 迷你窗连续切换至少 20 轮。
- 迷你窗拖动。
- 视频合成 FPS 手动输入与五档步进。
