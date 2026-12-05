# -*- coding: utf-8 -*-
"""
延时屏录器
- 前端: WebView2 + HTML/CSS/JS
- 后端: 复用 DXGI / BitBlt / Pillow / ffmpeg 业务
- 原则: 抓取方式由用户主动选择，绝不自动回退
"""
import os
import sys
import json
import time
import ctypes
import base64
import shutil
import threading
import traceback
import atexit
from io import BytesIO
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def _data_dir():
    override = os.environ.get("TIMELAPSE_DATA_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        local = os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "TimelapseRecorder")


DATA_DIR = _data_dir()
os.makedirs(DATA_DIR, exist_ok=True)
CONFIG_PATH = os.environ.get("TIMELAPSE_CONFIG_PATH") or os.path.join(DATA_DIR, "config.json")
STARTUP_LOG_PATH = os.environ.get("TIMELAPSE_STARTUP_LOG") or os.path.join(DATA_DIR, "startup.log")
ERROR_LOG_PATH = os.environ.get("TIMELAPSE_ERROR_LOG") or os.path.join(DATA_DIR, "startup_error.log")
PID_PATH = os.environ.get("TIMELAPSE_PID_PATH") or os.path.join(DATA_DIR, "app.pid")


def _append_log(path, text):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
            if not text.endswith("\n"):
                f.write("\n")
    except Exception:
        pass


def _show_error(title, message):
    if os.environ.get("TIMELAPSE_NO_GUI_ERROR") == "1":
        try:
            sys.stderr.write("[%s] %s\n" % (title, message))
            sys.stderr.flush()
        except Exception:
            pass
        return
    try:
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x10 | 0x00040000)
    except Exception:
        try:
            sys.stderr.write("[%s] %s\n" % (title, message))
            sys.stderr.flush()
        except Exception:
            pass


def _write_unhandled(kind, exc_type, exc_value, exc_tb, show=True):
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    detail = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    text = "=" * 72 + "\n[%s] %s\n%s" % (now, kind, detail)
    _append_log(ERROR_LOG_PATH, text)
    if show:
        message = "%s\n\n请查看日志:\n%s" % (exc_value, ERROR_LOG_PATH)
        _show_error("延时屏录器 - 启动失败", message)


def _install_exception_hooks():
    def system_hook(exc_type, exc_value, exc_tb):
        _write_unhandled("未处理异常", exc_type, exc_value, exc_tb, show=True)

    def thread_hook(args):
        _write_unhandled(
            "后台线程异常", args.exc_type, args.exc_value, args.exc_traceback, show=False
        )

    sys.excepthook = system_hook
    threading.excepthook = thread_hook


def _remove_pid_file():
    try:
        if not os.path.isfile(PID_PATH):
            return
        with open(PID_PATH, "r", encoding="utf-8") as f:
            info = json.load(f)
        if int(info.get("pid", -1)) == os.getpid():
            os.remove(PID_PATH)
    except Exception:
        pass


def _write_pid_file():
    try:
        payload = {
            "pid": os.getpid(),
            "started": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "executable": sys.executable,
        }
        tmp = PID_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, PID_PATH)
        atexit.register(_remove_pid_file)
    except Exception as exc:
        _append_log(ERROR_LOG_PATH, "PID 文件写入失败: %s\n" % exc)


try:
    import preflight as _preflight

    _env_report = _preflight.inspect_environment()
    _preflight.write_startup_log(STARTUP_LOG_PATH, _env_report, "startup")

    if not _env_report.get("ok"):
        _message = _preflight.format_failure_message(_env_report, ERROR_LOG_PATH)
        _append_log(
            ERROR_LOG_PATH,
            "\n[%s] 启动预检失败\n%s\n"
            % (datetime.now().astimezone().isoformat(timespec="seconds"), _preflight.format_report(_env_report)),
        )
        _show_error("延时屏录器 - 启动失败", _message)
        sys.exit(1)

    import webview
    from PIL import Image
    from monitors import 取显示器
    import dxcamgrab as _dxgi
    import fastgrab as _fg
    import make_video as mv
except SystemExit:
    raise
except Exception as exc:
    _write_unhandled("启动检查或依赖导入失败", type(exc), exc, exc.__traceback__, show=True)
    sys.exit(1)

_install_exception_hooks()

try:
    from native_dialog import 选择文件夹 as _选择文件夹
except Exception:
    _选择文件夹 = None

NORMAL_DEFAULT_SIZE = (1120, 1100)
DEFAULT_OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "Videos", "延时屏录器")
COMPACT_SIZE = (156, 28)
COMPACT_EXPAND_CENTER = (141, 14)
DEFAULT_CONFIG = {
    "interval": 2.0,
    "quality": 85,
    "resolution": "1080p",
    "save_format": "jpg",
    "capture": "dxgi",
    "screens": [1, 2, 3],
    "output_dir": DEFAULT_OUTPUT_DIR,
    "session_root": "",
    "theme": "aurora",
    "theme_mode": "aurora",
    "background_mode": "theme",
    "background_path": "",
    "background_blur": 0,
    "background_dim": 5,
    "glass_blur": 10,
    "record_cursor": True,
    "web_window": {"width": NORMAL_DEFAULT_SIZE[0], "height": NORMAL_DEFAULT_SIZE[1]},
}


def 读取配置():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update(data)
    except Exception:
        pass
    return cfg


def 保存配置(cfg):
    config_dir = os.path.dirname(CONFIG_PATH)
    if config_dir:
        os.makedirs(config_dir, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def 获取显示器列表():
    """按 x 坐标排序，保持左屏 / 主屏 / 右屏编号与旧版一致。"""
    try:
        return sorted(
            取显示器(),
            key=lambda m: (
                int(m.get("x", 0)), int(m.get("y", 0)),
                str(m.get("name", "")).lower(),
            ),
        )
    except Exception:
        return 取显示器()


def 磁盘信息(路径):
    try:
        if not 路径:
            return None
        drive = os.path.splitdrive(os.path.abspath(路径))[0] + "\\"
        if not os.path.exists(drive):
            return None
        u = shutil.disk_usage(drive)
        return {"total": u.total, "used": u.used, "free": u.free}
    except Exception:
        return None


def 图片转数据地址(路径, 最大宽=1920, 最大高=1200):
    if not 路径 or not os.path.isfile(路径):
        return ""
    try:
        with Image.open(路径) as im:
            im = im.convert("RGB")
            im.thumbnail((最大宽, 最大高), Image.LANCZOS)
            buf = BytesIO()
            im.save(buf, "JPEG", quality=84, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""

class GrabBackend:
    """按用户选择抓取；任何异常都不会自动切换后端。"""

    def __init__(self, mode="dxgi", overlay_cursor=True):
        self.mode = mode
        self.actual = mode
        self.grabber = None
        self.error = ""
        self.overlay_cursor = bool(overlay_cursor)

    def init(self):
        if self.mode == "dxgi":
            self.actual = "dxgi"
            try:
                _dxgi.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            except Exception:
                pass
            g = _dxgi.DXGIGrabber(overlay_cursor=self.overlay_cursor)
            if g.init():
                self.grabber = g
                self.error = ""
                return True
            self.error = g.error or "DXGI 初始化失败"
            return False

        if self.mode == "bitblt":
            self.actual = "bitblt"
            self.error = ""
            return True

        if self.mode == "pillow":
            self.actual = "pillow"
            self.error = ""
            return True

        self.error = "未知抓取方式: %s" % self.mode
        return False

    def grab(self, bbox):
        b = tuple(int(v) for v in bbox[:4])
        if self.actual == "dxgi":
            if self.grabber is None:
                raise OSError("DXGI 未初始化")
            last = None
            for attempt in range(3):
                try:
                    return self.grabber.grab_bbox(b)
                except Exception as e:
                    last = e
                    try:
                        self.grabber.invalidate()
                    except Exception:
                        pass
                    if attempt < 2:
                        time.sleep(0.10)
            raise OSError("DXGI 抓取失败: %s" % last)

        if self.actual == "bitblt":
            return _fg.grab_bbox(b)

        if self.actual == "pillow":
            from PIL import ImageGrab
            return ImageGrab.grab(bbox=b, all_screens=True)

        raise OSError("未知抓取方式: %s" % self.actual)

class 录制任务:
    def __init__(self, cfg, screens, selected):
        self._lock = threading.RLock()
        self._cfg = dict(cfg)
        self.screens = list(screens)
        self.selected = set(int(x) for x in selected)
        self._recording = False
        self.paused = False
        self.stop_flag = False
        self.frame_no = 0
        self.session_dir = ""
        self.session_bytes = 0
        self.started_at = 0.0
        self.finished_at = 0.0
        self.paused_total = 0.0
        self.pause_start = 0.0
        self.error = ""
        self.backend = None
        self.targets = []
        self.worker = None
        self.ready_event = threading.Event()
        self.init_ok = False

    def start(self):
        with self._lock:
            if self._recording:
                return True, ""
        outdir = str(self._cfg.get("output_dir", "")).strip()
        if not outdir:
            return False, "保存路径为空"
        now = datetime.now()
        session = now.strftime("%Y%m%d_%H%M%S_") + ("%03d" % (now.microsecond // 1000))
        self.session_dir = os.path.join(outdir, session)
        targets = []
        for idx, m in enumerate(self.screens):
            if idx not in self.selected:
                continue
            d = os.path.join(self.session_dir, "screen%d" % (idx + 1))
            os.makedirs(d, exist_ok=True)
            targets.append((m, d))

        if not targets:
            return False, "没有选择任何显示器"
        self.targets = targets
        with self._lock:
            self.frame_no = 0
            self.session_bytes = 0
            self.started_at = time.time()
            self.finished_at = 0.0
            self.paused_total = 0.0
            self.pause_start = 0.0
            self.paused = False
            self.stop_flag = False
            self.error = ""
            self._recording = True
        self.ready_event.clear()
        self.init_ok = False
        self.worker = threading.Thread(target=self._loop, daemon=True)
        self.worker.start()
        if not self.ready_event.wait(7.0):
            self.stop_flag = True
            return False, "抓取后端初始化超时"
        if not self.init_ok:
            return False, self.error or "抓取后端初始化失败"
        return True, ""

    def _loop(self):
        import queue
        cap = str(self._cfg.get("capture", "dxgi")).lower()
        self.backend = GrabBackend(cap, overlay_cursor=bool(self._cfg.get("record_cursor", True)))
        if not self.backend.init():
            with self._lock:
                self.error = "「%s」初始化失败：%s" % (cap, self.backend.error or "未知原因")
                self._recording = False
                self.finished_at = time.time()
            self.ready_event.set()
            return
        self.init_ok = True
        self.ready_event.set()
        ext = "png" if str(self._cfg.get("save_format", "jpg")).lower() == "png" else "jpg"
        quality = max(1, min(100, int(self._cfg.get("quality", 85))))
        interval = max(0.05, float(self._cfg.get("interval", 2.0)))
        target = time.time()
        q = queue.Queue(maxsize=8)
        stop_encoder = threading.Event()

        def encoder():
            while not stop_encoder.is_set():
                try:
                    item = q.get(timeout=0.2)
                except queue.Empty:
                    continue
                if item is None:
                    break
                img, fp, fmt = item
                try:
                    if fmt == "png":
                        img.save(fp, "PNG")
                    else:
                        img.convert("RGB").save(fp, "JPEG", quality=quality)
                    try:
                        with self._lock:
                            self.session_bytes += os.path.getsize(fp)
                    except OSError:
                        pass
                except Exception:
                    traceback.print_exc()
                finally:
                    try:
                        img.close()
                    except Exception:
                        pass

        enc_thread = threading.Thread(target=encoder, daemon=True)
        enc_thread.start()

        # DXGI 首帧在多屏/旋转屏上可能返回黑帧；丢弃两轮。
        try:
            for _ in range(2):
                for m, _d in self.targets:
                    try:
                        im = self.backend.grab(self._bbox(m))
                        im.close()
                    except Exception:
                        pass
                time.sleep(0.08)
        except Exception:
            pass

        try:
            while not self.stop_flag:
                with self._lock:
                    paused = self.paused
                if paused:
                    time.sleep(0.15)
                    target = time.time()
                    continue

                with self._lock:
                    self.frame_no += 1
                    frame_no = self.frame_no
                fn = "%06d.%s" % (frame_no, ext)
                for m, d in self.targets:
                    try:
                        im = self.backend.grab(self._bbox(m))
                        im = self._resize(im)
                        fp = os.path.join(d, fn)
                        while not self.stop_flag:
                            try:
                                q.put((im, fp, ext), timeout=0.2)
                                break
                            except queue.Full:
                                continue
                        if self.stop_flag:
                            try:
                                im.close()
                            except Exception:
                                pass
                    except Exception as e:
                        with self._lock:
                            self.error = str(e)

                target += interval
                sleep = target - time.time()
                if sleep > 0:
                    while sleep > 0 and not self.stop_flag:
                        s = min(0.15, sleep)
                        time.sleep(s)
                        sleep -= s
                else:
                    target = time.time()
        except Exception:
            with self._lock:
                self.error = traceback.format_exc()[-500:]
        finally:
            try:
                q.put(None, timeout=5)
            except Exception:
                pass
            enc_thread.join(timeout=20)
            stop_encoder.set()
            try:
                if self.backend and self.backend.grabber is not None:
                    self.backend.grabber.close()
            except Exception:
                pass
            with self._lock:
                self._recording = False
                self.paused = False
                self.finished_at = time.time()

    @staticmethod
    def _bbox(m):
        return (int(m["x"]), int(m["y"]), int(m["x"] + m["w"]), int(m["y"] + m["h"]))

    def _resize(self, im):
        key = str(self._cfg.get("resolution", "native"))
        limit = {"1080p": (1920, 1080), "720p": (1280, 720), "480p": (854, 480)}.get(key)
        if not limit:
            return im
        mw, mh = limit
        scale = min(1.0, mw / float(im.width) if im.width > mw else 1.0,
                    mh / float(im.height) if im.height > mh else 1.0)
        if scale >= 1.0:
            return im
        out = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
        im.close()
        return out

    def toggle_pause(self):
        with self._lock:
            if not self._recording:
                return False
            self.paused = not self.paused
            if self.paused:
                self.pause_start = time.time()
            else:
                self.paused_total += time.time() - self.pause_start
            return self.paused

    def stop(self):
        with self._lock:
            self.stop_flag = True

    def status(self):
        with self._lock:
            now = self.finished_at or time.time()
            elapsed = max(0.0, now - self.started_at - self.paused_total) if self.started_at else 0.0
            return {
                "recording": self._recording,
                "paused": self.paused,
                "frame": self.frame_no,
                "screens": len(self.targets),
                "elapsed": elapsed,
                "bytes": self.session_bytes,
                "session_dir": self.session_dir,
                "error": self.error,
            }


class Api:
    def __init__(self):
        self._window = None
        self._lock = threading.RLock()
        self._compact_transition_lock = threading.RLock()
        self._cfg = 读取配置()
        self._record = None
        self._compose_lock = threading.RLock()
        self._compose_running = False
        self._compose_logs = []
        self._compose_last_dir = ""
        self._window_state = "normal"
        self._window_size = None
        self._normal_window_size = None
        self._normal_window_pos = None
        self._normal_window_rect = None
        self._compact_rect = None
        self._compact_watchdog_stop = True
        self._window_save_timer = None
        self._compact_mode = False
        self._ignore_resize_until = 0.0
        self._normal_window_style = None
        self._normal_window_exstyle = None
        self._window_title = "延时屏录器"
        self._drag_origin = None

    def _save_window_size_locked(self):
        size = self._normal_window_size if self._compact_mode else self._window_size
        if size:
            width, height = size
            self._cfg["web_window"] = {"width": int(width), "height": int(height)}
            保存配置(self._cfg)

    def _set_compact_frame(self, compact):
        try:
            import win32con
            import win32gui
            hwnd = win32gui.FindWindow(None, self._window_title)
            if not hwnd:
                return
            style = int(win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE))
            exstyle = int(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE))
            if compact:
                if self._normal_window_style is None:
                    self._normal_window_style = style
                    self._normal_window_exstyle = exstyle
                style &= ~(win32con.WS_CAPTION | win32con.WS_THICKFRAME |
                           win32con.WS_SYSMENU | win32con.WS_MINIMIZEBOX |
                           win32con.WS_MAXIMIZEBOX)
                style |= win32con.WS_POPUP
                exstyle &= ~win32con.WS_EX_APPWINDOW
                exstyle |= win32con.WS_EX_TOOLWINDOW
            else:
                if self._normal_window_style is None:
                    return
                style = self._normal_window_style
                exstyle = self._normal_window_exstyle
            win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, style)
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, exstyle)
            win32gui.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER |
                win32con.SWP_NOACTIVATE | win32con.SWP_FRAMECHANGED,
            )
        except Exception:
            pass

    def _dpi_for_point(self, x, y):
        try:
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            point = wintypes.POINT(int(x), int(y))
            monitor = user32.MonitorFromPoint(point, 2)
            dx = ctypes.c_uint(96)
            dy = ctypes.c_uint(96)
            if monitor and ctypes.windll.shcore.GetDpiForMonitor(
                monitor, 0, ctypes.byref(dx), ctypes.byref(dy)
            ) == 0:
                return int(dx.value)
        except Exception:
            pass
        try:
            import win32gui
            hwnd = win32gui.FindWindow(None, self._window_title)
            return int(ctypes.windll.user32.GetDpiForWindow(hwnd) or 96)
        except Exception:
            return 96

    def _compact_physical_size(self, x, y):
        dpi = self._dpi_for_point(x, y)
        scale = max(0.5, dpi / 96.0)
        return max(1, round(COMPACT_SIZE[0] * scale)), max(1, round(COMPACT_SIZE[1] * scale))

    def _enforce_compact_geometry(self):
        try:
            import win32con
            import win32gui
            hwnd = win32gui.FindWindow(None, self._window_title)
            if not hwnd:
                return False
            rect = win32gui.GetWindowRect(hwnd)
            x, y = int(rect[0]), int(rect[1])
            width, height = self._compact_physical_size(x + max(1, rect[2] - rect[0]) // 2, y + max(1, rect[3] - rect[1]) // 2)
            win32gui.SetWindowPos(
                hwnd, -1, x, y, width, height,
                win32con.SWP_NOACTIVATE,
            )
            return True
        except Exception:
            return False

    def begin_window_drag(self):
        """记录迷你窗物理矩形和鼠标起点。"""
        if not self._compact_mode or self._window is None:
            return False
        try:
            import win32gui
            from ctypes import wintypes
            hwnd = win32gui.FindWindow(None, self._window_title)
            rect = win32gui.GetWindowRect(hwnd)
            point = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            self._drag_origin = (
                int(rect[0]), int(rect[1]), int(rect[2] - rect[0]), int(rect[3] - rect[1])
            )
            self._drag_cursor = (int(point.x), int(point.y))
            return True
        except Exception:
            self._drag_origin = None
            self._drag_cursor = None
            return False

    def move_window_drag(self, dx, dy):
        """按物理鼠标位移拖动，并按目标显示器 DPI 保持逻辑尺寸。"""
        if not self._compact_mode or self._window is None or self._drag_origin is None:
            return False
        try:
            import win32con
            import win32gui
            from ctypes import wintypes
            hwnd = win32gui.FindWindow(None, self._window_title)
            point = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            start_x, start_y = self._drag_cursor
            x = int(self._drag_origin[0] + int(point.x) - start_x)
            y = int(self._drag_origin[1] + int(point.y) - start_y)
            width, height = self._compact_physical_size(x + self._drag_origin[2] // 2, y + self._drag_origin[3] // 2)
            win32gui.SetWindowPos(
                hwnd, -1, x, y, width, height,
                win32con.SWP_NOACTIVATE,
            )
            return True
        except Exception:
            return False

    def end_window_drag(self):
        self._drag_origin = None
        return True
    def _set_compact_region(self, compact):
        try:
            import win32gui
            hwnd = win32gui.FindWindow(None, self._window_title)
            if hwnd:
                ctypes.windll.user32.SetWindowRgn(hwnd, 0, True)
        except Exception:
            pass

    def _set_topmost(self, top):
        try:
            import win32con
            import win32gui
            hwnd = win32gui.FindWindow(None, self._window_title)
            if not hwnd:
                return
            win32gui.SetWindowPos(
                hwnd, -1 if top else -2, 0, 0, 0, 0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
            )
        except Exception:
            pass

    def _monitor_work_area(self, x, y):
        try:
            from ctypes import wintypes
            class RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]
            user32 = ctypes.windll.user32
            monitor = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                r = info.rcWork
                return int(r.left), int(r.top), int(r.right), int(r.bottom)
        except Exception:
            pass
        return None

    def _set_compact_geometry_from_client(self, client_x, client_y):
        try:
            import win32con
            import win32gui
            from ctypes import wintypes
            hwnd = win32gui.FindWindow(None, self._window_title)
            if not hwnd:
                return False
            window_dpi = int(ctypes.windll.user32.GetDpiForWindow(hwnd) or 96)
            point = wintypes.POINT(round(float(client_x) * window_dpi / 96.0), round(float(client_y) * window_dpi / 96.0))
            ctypes.windll.user32.ClientToScreen(hwnd, ctypes.byref(point))
            target_dpi = self._dpi_for_point(point.x, point.y)
            scale = max(0.5, target_dpi / 96.0)
            width = max(1, round(COMPACT_SIZE[0] * scale))
            height = max(1, round(COMPACT_SIZE[1] * scale))
            x = int(point.x - round(COMPACT_EXPAND_CENTER[0] * scale))
            y = int(point.y - round(COMPACT_EXPAND_CENTER[1] * scale))
            work = self._monitor_work_area(point.x, point.y)
            if work:
                left, top, right, bottom = work
                x = max(left + 4, min(x, right - width - 4))
                y = max(top + 4, min(y, bottom - height - 4))
            rect = (x, y, width, height)
            self._compact_rect = rect
            win32gui.SetWindowPos(hwnd, -1, x, y, width, height, win32con.SWP_NOACTIVATE)
            return True
        except Exception:
            return False

    def _compact_target(self, anchor_x, anchor_y):
        if anchor_x is None or anchor_y is None:
            return None
        try:
            return (
                int(round(float(anchor_x) - COMPACT_EXPAND_CENTER[0])),
                int(round(float(anchor_y) - COMPACT_EXPAND_CENTER[1])),
            )
        except Exception:
            return None

    def _compact_geometry_ok(self):
        try:
            import win32gui
            hwnd = win32gui.FindWindow(None, self._window_title)
            if not hwnd or not ctypes.windll.user32.IsWindowVisible(hwnd):
                return False
            rect = win32gui.GetWindowRect(hwnd)
            width, height = int(rect[2] - rect[0]), int(rect[3] - rect[1])
            expected_w, expected_h = self._compact_physical_size(
                int(rect[0]) + width // 2, int(rect[1]) + height // 2
            )
            return abs(width - expected_w) <= 3 and abs(height - expected_h) <= 3
        except Exception:
            return False

    def _start_compact_watchdog(self):
        self._compact_watchdog_stop = False

        def watch():
            failures = 0
            while not self._compact_watchdog_stop:
                time.sleep(0.6)
                if self._compact_watchdog_stop or not self._compact_mode:
                    return
                if self._compact_geometry_ok():
                    failures = 0
                    continue
                failures += 1
                if not self._enforce_compact_geometry():
                    failures += 1
                if failures >= 3:
                    self.exit_compact()
                    return

        thread = threading.Thread(target=watch, daemon=True)
        thread.start()

    def enter_compact(self, anchor_x=None, anchor_y=None):
        with self._compact_transition_lock:
            with self._lock:
                if self._compact_mode or self._window is None:
                    return bool(self._compact_mode)
                if self._window_size:
                    self._normal_window_size = self._window_size
                else:
                    saved = self._cfg.get("web_window") or {}
                    self._normal_window_size = (
                        int(saved.get("width", NORMAL_DEFAULT_SIZE[0])),
                        int(saved.get("height", NORMAL_DEFAULT_SIZE[1])),
                    )
                try:
                    import win32gui
                    hwnd = win32gui.FindWindow(None, self._window_title)
                    rect = win32gui.GetWindowRect(hwnd)
                    self._normal_window_rect = (int(rect[0]), int(rect[1]), int(rect[2] - rect[0]), int(rect[3] - rect[1]))
                    self._normal_window_pos = (int(self._window.x), int(self._window.y))
                except Exception:
                    self._normal_window_rect = None
                    self._normal_window_pos = None
                self._compact_mode = True
                self._ignore_resize_until = time.time() + 1.2
            try:
                self._window.evaluate_js("document.body.classList.add('compact')")
            except Exception:
                pass
            geometry_ok = False
            if anchor_x is not None and anchor_y is not None:
                geometry_ok = self._set_compact_geometry_from_client(anchor_x, anchor_y)
            self._set_compact_frame(True)
            if not geometry_ok:
                self._set_topmost(True)
                try:
                    rect = self._normal_window_rect or (0, 0, *self._normal_window_size)
                    dpi = self._dpi_for_point(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
                    scale = max(0.5, dpi / 96.0)
                    width = max(1, round(COMPACT_SIZE[0] * scale))
                    height = max(1, round(COMPACT_SIZE[1] * scale))
                    self._compact_rect = (int(rect[0]), int(rect[1]), width, height)
                    self._window.resize(*COMPACT_SIZE)
                    self._window.move(int(rect[0]), int(rect[1]))
                    self._enforce_compact_geometry()
                except Exception:
                    return False
            time.sleep(0.08)
            self._set_compact_region(True)
            self._start_compact_watchdog()
            return True

    def exit_compact(self):
        self._compact_watchdog_stop = True
        with self._compact_transition_lock:
            with self._lock:
                if not self._compact_mode or self._window is None:
                    return False
                normal = self._normal_window_size or NORMAL_DEFAULT_SIZE
                self._ignore_resize_until = time.time() + 1.5
            try:
                self._window.evaluate_js("document.body.classList.remove('compact')")
            except Exception:
                pass
            self._set_compact_region(False)
            self._set_compact_frame(False)
            try:
                if self._normal_window_rect is not None:
                    import win32con
                    import win32gui
                    hwnd = win32gui.FindWindow(None, self._window_title)
                    x, y, width, height = self._normal_window_rect
                    win32gui.SetWindowPos(hwnd, -2, int(x), int(y), int(width), int(height), win32con.SWP_NOACTIVATE)
                else:
                    self._window.resize(int(normal[0]), int(normal[1]))
                    if self._normal_window_pos is not None:
                        self._window.move(*self._normal_window_pos)
            finally:
                self._set_topmost(False)
                with self._lock:
                    self._compact_mode = False
                    self._window_size = (int(normal[0]), int(normal[1]))
                    self._compact_rect = None
            return True

    def _persist_window_size(self):
        with self._lock:
            self._window_save_timer = None
            self._save_window_size_locked()

    def on_window_resized(self, window, width, height):
        if self._compact_mode or time.time() < self._ignore_resize_until:
            return
        if self._window_state != "normal":
            return
        width = int(getattr(window, "width", width) or width)
        height = int(getattr(window, "height", height) or height)
        self._window_size = (width, height)
        if self._window_save_timer:
            self._window_save_timer.cancel()
        self._window_save_timer = threading.Timer(0.8, self._persist_window_size)
        self._window_save_timer.daemon = True
        self._window_save_timer.start()

    def on_window_maximized(self):
        self._window_state = "maximized"

    def on_window_minimized(self):
        self._window_state = "minimized"

    def on_window_restored(self):
        self._window_state = "normal"

    def on_window_closing(self, window=None):
        self._compact_watchdog_stop = True
        if self._window_save_timer:
            self._window_save_timer.cancel()
            self._window_save_timer = None
        with self._lock:
            self._save_window_size_locked()
        return None

    def _log(self, text):
        line = "%s  %s" % (datetime.now().strftime("%H:%M:%S"), text)
        with self._compose_lock:
            self._compose_logs.append(line)
            self._compose_logs = self._compose_logs[-200:]

    def bootstrap(self):
        bg = 图片转数据地址(self._cfg.get("background_path", ""))
        first_run = not os.path.isfile(CONFIG_PATH)
        return {
            "config": dict(self._cfg),
            "screens": [] if first_run else 获取显示器列表(),
            "disk": None if first_run else 磁盘信息(self._cfg.get("output_dir", "")),
            "ffmpeg": mv.find_ffmpeg(),
            "background_data": bg,
            "clean_start": first_run,
        }

    def get_screens(self):
        return 获取显示器列表()

    def save_config(self, cfg):
        if not isinstance(cfg, dict):
            return False
        with self._lock:
            self._cfg.update(cfg)
            保存配置(self._cfg)
        return True

    def disk_info(self, path):
        return 磁盘信息(path)

    def pick_folder(self, current=""):
        if self._window is not None:
            try:
                fd = getattr(webview, "FileDialog", None)
                dialog_type = fd.FOLDER if fd else webview.FOLDER_DIALOG
                result = self._window.create_file_dialog(dialog_type, directory=current or "")
                if not result:
                    return ""
                return str(result[0] if isinstance(result, (list, tuple)) else result)
            except Exception:
                pass
        if _选择文件夹 is None:
            return ""
        return _选择文件夹("选择文件夹", current or "") or ""

    def open_folder(self, path):
        try:
            if not path:
                return False
            os.makedirs(path, exist_ok=True)
            os.startfile(path)
            return True
        except Exception:
            return False

    def choose_background(self):
        fd = getattr(webview, "FileDialog", None)
        dialog_type = fd.OPEN if fd else webview.OPEN_DIALOG
        try:
            result = self._window.create_file_dialog(
                dialog_type,
                file_types=("图片 (*.png;*.jpg;*.jpeg;*.webp;*.bmp)", "所有文件 (*.*)"),
            )
        except Exception as e:
            return {"ok": False, "error": str(e)}
        if not result:
            return {"ok": False, "cancelled": True}
        path = result[0]
        data = 图片转数据地址(path)
        with self._lock:
            self._cfg["background_path"] = path
            self._cfg["background_mode"] = "custom"
            保存配置(self._cfg)
        return {"ok": True, "path": path, "data": data}

    def start_recording(self, options):
        if self._record is not None and self._record.status().get("recording"):
            return {"ok": False, "error": "已经在录制中"}
        screens = 获取显示器列表()
        selected = options.get("screens", list(range(len(screens))))
        cfg = dict(self._cfg)
        cfg.update({k: v for k, v in options.items() if k != "screens"})
        with self._lock:
            self._cfg.update(cfg)
            self._cfg["screens"] = [int(x) + 1 for x in selected]
            保存配置(self._cfg)
        self._record = 录制任务(cfg, screens, selected)
        ok, err = self._record.start()
        if not ok:
            return {"ok": False, "error": err}
        return {"ok": True, "session": self._record.session_dir}

    def pause_recording(self):
        if self._record is None:
            return False
        return self._record.toggle_pause()

    def stop_recording(self):
        if self._record is None:
            return False
        self._record.stop()
        return True

    def get_status(self):
        if self._record is None:
            return {"recording": False, "paused": False, "frame": 0, "screens": 0,
                    "elapsed": 0, "bytes": 0, "session_dir": "", "error": ""}
        return self._record.status()

    def list_sessions(self, root):
        out = []
        for mt, path, subs, n in mv.list_sessions(root):
            out.append({
                "name": os.path.basename(path), "path": path,
                "mtime": mt, "screens": subs, "frames": n,
            })
        return out

    def start_compose(self, options):
        with self._compose_lock:
            if self._compose_running:
                return {"ok": False, "error": "正在合成中"}
            self._compose_running = True
            self._compose_logs = []
        threading.Thread(target=self._compose_worker, args=(dict(options),), daemon=True).start()
        return {"ok": True}

    def _compose_worker(self, options):
        ok_count = 0
        total = 0
        try:
            ff = mv.find_ffmpeg()
            if not ff:
                self._log("找不到 ffmpeg")
                return
            session = options.get("session", "")
            fps = max(1, int(options.get("fps", 30)))
            crf = max(0, min(51, int(options.get("crf", 20))))
            screen_n = int(options.get("screen", 0))
            if not os.path.isdir(session):
                self._log("会话目录不存在: %s" % session)
                return
            subs = sorted([d for d in os.listdir(session)
                           if d.lower().startswith("screen") and os.path.isdir(os.path.join(session, d))])
            if screen_n > 0:
                subs = [s for s in subs if s == "screen%d" % screen_n]
            outdir = os.path.join(session, "_video")
            os.makedirs(outdir, exist_ok=True)
            total = len(subs)
            self._log("会话: %s" % os.path.basename(session))
            self._log("输出: %s  帧率: %s" % (outdir, fps))
            for s in subs:
                self._log("[%s] 合成中…" % s)
                ok, n = mv.make_video_for_screen(ff, os.path.join(session, s),
                                                 os.path.join(outdir, mv.build_output_name(session, s)), fps, crf)
                if ok:
                    ok_count += 1
                    self._log("[%s] 完成，%d 帧" % (s, n))
                else:
                    self._log("[%s] 失败" % s)
            self._compose_last_dir = outdir
            self._log("完成: %d/%d" % (ok_count, total))
        except Exception:
            self._log(traceback.format_exc()[-500:])
        finally:
            with self._compose_lock:
                self._compose_running = False

    def get_compose_status(self):
        with self._compose_lock:
            return {
                "running": self._compose_running,
                "logs": list(self._compose_logs),
                "output_dir": self._compose_last_dir,
            }

    def open_last_output(self):
        return self.open_folder(self._compose_last_dir)


_icon_handles = []


def 设置窗口图标(标题):
    try:
        import win32con
        import win32gui
        icon_path = os.path.join(BASE, "icon_screenrecorder.ico")
        if not os.path.isfile(icon_path):
            return
        icon = win32gui.LoadImage(
            None, icon_path, win32con.IMAGE_ICON, 0, 0,
            win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE,
        )
        if not icon:
            return
        _icon_handles.append(icon)
        hwnd = 0
        # WebView2 may replace the form icon shortly after page load.
        # Re-apply it for a few seconds until both small and large icons stick.
        stable = 0
        for _ in range(60):
            if not hwnd:
                hwnd = win32gui.FindWindow(None, 标题)
            if hwnd:
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, 0, icon)
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, 1, icon)
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, 2, icon)
                small = win32gui.SendMessage(hwnd, 0x007F, 0, 0)
                large = win32gui.SendMessage(hwnd, 0x007F, 1, 0)
                stable = stable + 1 if small and large else 0
                if stable >= 5:
                    break
            time.sleep(0.1)
    except Exception:
        pass

def main():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Daisy.Timelapse.ScreenRecorder")
    except Exception:
        pass

    api = Api()
    cfg = api._cfg
    win = cfg.get("web_window") if isinstance(cfg.get("web_window"), dict) else {}
    width = int(win.get("width", NORMAL_DEFAULT_SIZE[0]))
    height = int(win.get("height", NORMAL_DEFAULT_SIZE[1]))
    html = os.path.join(BASE, "webui_v3", "index.html")
    title = "延时屏录器"
    api._window_title = title
    window = webview.create_window(
        title,
        html,
        js_api=api,
        width=width,
        height=height,
        min_size=(1, 1),
        background_color="#080b12",
    )
    api._window = window
    window.events.resized += api.on_window_resized
    window.events.maximized += api.on_window_maximized
    window.events.minimized += api.on_window_minimized
    window.events.restored += api.on_window_restored
    window.events.closing += api.on_window_closing
    webview.start(lambda: 设置窗口图标(title))


if __name__ == "__main__":
    _write_pid_file()
    main()





