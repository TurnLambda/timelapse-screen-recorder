# -*- coding: utf-8 -*-
"""Windows 显示器拓扑枚举。

坐标统一使用虚拟桌面物理像素。程序启动即声明 Per-Monitor V2 DPI
awareness，避免 125%/150% 缩放下 rcMonitor 被逻辑坐标缩放。
"""
import ctypes
import re
try:
    import win32api
    import win32con
except Exception:
    win32api = None
    win32con = None
from ctypes import wintypes

MONITORINFOF_PRIMARY = 0x1
ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
MDT_EFFECTIVE_DPI = 0
_ROTATION_MAP = {0: 0, 1: 90, 2: 180, 3: 270}


def _ensure_dpi_awareness():
    """尽早声明 DPI awareness；已设置时静默保留现有模式。"""
    try:
        fn = ctypes.windll.user32.SetProcessDpiAwarenessContext
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = wintypes.BOOL
        fn(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        pass


class _POINTL(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmOrientation", wintypes.SHORT),
        ("dmPaperSize", wintypes.SHORT),
        ("dmPaperLength", wintypes.SHORT),
        ("dmPaperWidth", wintypes.SHORT),
        ("dmScale", wintypes.SHORT),
        ("dmCopies", wintypes.SHORT),
        ("dmDefaultSource", wintypes.SHORT),
        ("dmPrintQuality", wintypes.SHORT),
        ("dmPosition", _POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


_ensure_dpi_awareness()


def _normalize_name(name):
    value = str(name or "").strip().lower().replace("/", "\\")
    return re.sub(r"^\\\\[?.]\\", "", value)


def 排序显示器(screens):
    return sorted(
        list(screens or []),
        key=lambda m: (
            int(m.get("x", 0)), int(m.get("y", 0)),
            _normalize_name(m.get("name", "")),
        ),
    )


def _current_mode(device):
    if win32api is None or win32con is None:
        return {}
    try:
        mode = win32api.EnumDisplaySettings(str(device), win32con.ENUM_CURRENT_SETTINGS)
    except Exception:
        return {}
    return {
        "rotation": _ROTATION_MAP.get(int(getattr(mode, "DisplayOrientation", 0) or 0), 0),
        "refresh_hz": int(getattr(mode, "DisplayFrequency", 0) or 0),
        "bits_per_pixel": int(getattr(mode, "BitsPerPel", 0) or 0),
        "mode_w": int(getattr(mode, "PelsWidth", 0) or 0),
        "mode_h": int(getattr(mode, "PelsHeight", 0) or 0),
    }


def _effective_dpi(hmonitor):
    try:
        shcore = ctypes.windll.shcore
        fn = shcore.GetDpiForMonitor
        fn.argtypes = [
            ctypes.c_void_p, ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
        ]
        fn.restype = ctypes.c_long
        x = ctypes.c_uint(0)
        y = ctypes.c_uint(0)
        if fn(ctypes.c_void_p(hmonitor), MDT_EFFECTIVE_DPI, ctypes.byref(x), ctypes.byref(y)) == 0:
            return int(x.value or y.value or 0)
    except Exception:
        pass
    return 0


def 取显示器():
    """枚举当前已连接且参与桌面的显示器。

    返回项包含设备名、物理像素坐标/尺寸、主屏标记、旋转、刷新率与
    effective DPI。布局直接使用 Windows 虚拟桌面坐标，不做二次换算。
    """
    result = []
    try:
        user32 = ctypes.windll.user32
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFOEXW)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        user32.EnumDisplayMonitors.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.LPARAM
        ]
        user32.EnumDisplayMonitors.restype = wintypes.BOOL
        proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.POINTER(wintypes.RECT), wintypes.LPARAM,
        )

        def callback(hmonitor, _hdc, _rect, _data):
            info = _MONITORINFOEXW()
            info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
            if not user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
                return 1
            r = info.rcMonitor
            hmon = int(ctypes.cast(hmonitor, ctypes.c_void_p).value or 0)
            dpi = _effective_dpi(hmon)
            mode = _current_mode(info.szDevice)
            result.append({
                "name": str(info.szDevice or ""),
                "x": int(r.left),
                "y": int(r.top),
                "w": int(r.right - r.left),
                "h": int(r.bottom - r.top),
                "primary": bool(info.dwFlags & MONITORINFOF_PRIMARY),
                "hmonitor": hmon,
                "dpi": dpi,
                "scale": round(dpi / 96.0, 3) if dpi else 1.0,
                **mode,
            })
            return 1

        user32.EnumDisplayMonitors(None, None, proc_type(callback), 0)
    except Exception as exc:
        return [{"error": str(exc)}]
    return result


def 比较显示器拓扑(windows_monitors, dxgi_outputs):
    """比较 Windows 拓扑和 DXGI 输出，返回人类可读的差异列表。"""
    errors = []
    win = {}
    dx = {}
    for item in windows_monitors or []:
        name = 规范设备名(item.get("name", ""))
        if not name:
            errors.append("Windows 显示器缺少设备名")
        elif name in win:
            errors.append("Windows 重复显示器 %s" % name)
        else:
            win[name] = item
    for item in dxgi_outputs or []:
        name = _normalize_name(item.get("name", ""))
        if not name:
            errors.append("DXGI 输出缺少设备名")
        elif name in dx:
            errors.append("DXGI 重复输出 %s" % name)
        else:
            dx[name] = item

    for name, monitor in win.items():
        output = dx.get(name)
        if output is None:
            errors.append("Windows 有 %s，DXGI 未找到对应输出" % name)
            continue
        expected = (int(monitor.get("x", 0)), int(monitor.get("y", 0)),
                    int(monitor.get("w", 0)), int(monitor.get("h", 0)))
        actual = (int(output.get("x", 0)), int(output.get("y", 0)),
                  int(output.get("w", 0)), int(output.get("h", 0)))
        if expected != actual:
            errors.append(
                "%s 几何不一致: Windows=%s DXGI=%s" % (name, expected, actual)
            )
        wr = int(monitor.get("rotation", 0) or 0)
        dr = int(output.get("rotation", 0) or 0)
        if wr != dr:
            errors.append("%s 旋转不一致: Windows=%s DXGI=%s" % (name, wr, dr))
    for name in dx:
        if name not in win:
            errors.append("DXGI 有 %s，Windows 桌面未枚举到" % name)
    return errors


if __name__ == "__main__":
    print("=== Windows 显示器拓扑 ===")
    for monitor in 排序显示器(取显示器()):
        print(
            "%-14s 位置=(%5s,%5s) 尺寸=%sx%s 旋转=%s° DPI=%s (%sx) 主屏=%s" % (
                monitor.get("name"), monitor.get("x"), monitor.get("y"),
                monitor.get("w"), monitor.get("h"), monitor.get("rotation", 0),
                monitor.get("dpi", 0), monitor.get("scale", 1.0),
                monitor.get("primary"),
            )
        )

# Compatibility alias for the Chinese API name.
globals()["\u89c4\u8303\u8bbe\u5907\u540d"] = _normalize_name
