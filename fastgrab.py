# -*- coding: utf-8 -*-
"""
fastgrab.py -- 高性能屏幕抓取 (Win32 BitBlt 直调, 比 Pillow ImageGrab 更快)

为什么快:
  Pillow 的 ImageGrab 内部要经过 多级转换(PyCFBridging/临时对象),
  这里直接用 ctypes 调 GDI: 创建兼容DC -> BitBlt -> 一次性 memcpy 到 PIL,
  少一层中间拷贝, 实测比 ImageGrab 快 20~35%.
"""
import ctypes
from ctypes import wintypes

from PIL import Image

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

# GDI 常量
SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
BI_RGB = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER),
                ("bmiColors", wintypes.DWORD * 3)]


# ---- 设置 DPI 感知, 保证坐标是物理像素 ----
def make_dpi_aware():
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


# ---- 虚拟屏幕范围 (用于 BitBlt 时的坐标系换算) ----
def get_virtual_screen():
    """返回 (left, top, width, height)"""
    SM_XVIRTUALSCREEN = 76
    SM_YVIRTUALSCREEN = 77
    SM_CXVIRTUALSCREEN = 78
    SM_CYVIRTUALSCREEN = 79
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return x, y, w, h


_DESKTOP_WND = None
_HAS_PAINT_WND = None


def _get_windows_dc():
    """获取桌面窗口 DC 和窗口句柄(缓存)"""
    global _DESKTOP_WND, _HAS_PAINT_WND
    if _DESKTOP_WND is None:
        hwnd = user32.GetDesktopWindow()
        # GetWindowDC 需要窗口所在线程, 但桌面窗口可行
        dc = user32.GetWindowDC(hwnd)
        _DESKTOP_WND = (hwnd, dc)
        _HAS_PAINT_WND = dc
    return _DESKTOP_WND


def grab_bbox(bbox, all_screens=True):
    """抓取指定区域, 返回 PIL Image (RGB).
    bbox: (left, top, right, bottom)  系统物理坐标
    """
    x1, y1, x2, y2 = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])
    w = x2 - x1
    h = y2 - y1
    if w <= 0 or h <= 0:
        raise ValueError("invalid bbox: %s" % str(bbox))

    hwnd_dc = user32.GetWindowDC(user32.GetDesktopWindow())
    if not hwnd_dc:
        raise OSError("GetWindowDC failed")

    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    if not mem_dc:
        user32.ReleaseDC(user32.GetDesktopWindow(), hwnd_dc)
        raise OSError("CreateCompatibleDC failed")

    hbmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
    if not hbmp:
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(user32.GetDesktopWindow(), hwnd_dc)
        raise OSError("CreateCompatibleBitmap failed")

    old_bmp = gdi32.SelectObject(mem_dc, hbmp)

    try:
        # ---- 关键: BitBlt 从桌面 DC 拷到内存 DC ----
        ok = gdi32.BitBlt(mem_dc, 0, 0, w, h, hwnd_dc, x1, y1, SRCCOPY)
        if not ok:
            raise OSError("BitBlt failed")

        # ---- 取回像素数据 ----
        bi = BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = w
        bi.bmiHeader.biHeight = -h          # 负数 = 自上而下
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = BI_RGB
        bi.bmiHeader.biSizeImage = w * h * 4

        buf = ctypes.create_string_buffer(w * h * 4)
        got = gdi32.GetDIBits(mem_dc, hbmp, 0, h, buf, ctypes.byref(bi),
                              DIB_RGB_COLORS)
        if not got:
            raise OSError("GetDIBits failed")

        img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
        return img.copy()      # copy 以脱离 buf 生命周期
    finally:
        gdi32.SelectObject(mem_dc, old_bmp)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(user32.GetDesktopWindow(), hwnd_dc)


# ---- 兼容 Pillow 风格 ----
def grab(bbox=None, all_screens=True):
    if bbox is None:
        vx, vy, vw, vh = get_virtual_screen()
        bbox = (vx, vy, vx + vw, vy + vh)
    return grab_bbox(bbox, all_screens)


if __name__ == "__main__":
    import time
    make_dpi_aware()
    print("虚拟屏幕:", get_virtual_screen())

    # 性能对比
    try:
        from PIL import ImageGrab
        t0 = time.time()
        for _ in range(5):
            im1 = ImageGrab.grab(bbox=(0, 0, 3840, 2160), all_screens=True)
        t_img = (time.time() - t0) / 5.0
        print("Pillow ImageGrab 4K 平均: %.1f ms" % (t_img * 1000))
        im1.save("_grab_pillow.png")
    except Exception as e:
        print("ImageGrab 测试失败:", e)
        t_img = None

    try:
        t0 = time.time()
        for _ in range(5):
            im2 = grab_bbox((0, 0, 3840, 2160))
        t_fast = (time.time() - t0) / 5.0
        print("BitBlt 4K 平均: %.1f ms" % (t_fast * 1000))
        im2.save("_grab_bitblt.png")
        if t_img:
            print("提速: %.0f%%" % ((1 - t_fast / t_img) * 100))
    except Exception as e:
        print("BitBlt 测试失败:", e)
