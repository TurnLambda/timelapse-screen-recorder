# -*- coding: utf-8 -*-
"""
生成"延时屏录器"桌面快捷方式(带自绘图标)
"""
import os
import sys
import shutil
import ctypes
from ctypes import wintypes

try:
    from PIL import Image, ImageDraw
except ImportError:
    raise SystemExit("需要 Pillow")

DESKTOP = os.path.join(os.path.expanduser("~"), "OneDrive", "桌面")
if not os.path.isdir(DESKTOP):
    DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")

TOOLDIR = os.path.dirname(os.path.abspath(__file__))
ICODIR = os.path.join(TOOLDIR, "icons")
os.makedirs(ICODIR, exist_ok=True)


def make_icon(path, kind="camera"):
    """画一个简洁图标: 相机/播放/齿轮"""
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if kind == "camera":
        # 圆角方块底
        d.rounded_rectangle([16, 40, 240, 216], radius=32, fill=(74, 144, 226, 255))
        # 镜头
        d.ellipse([76, 76, 180, 180], outline=(255, 255, 255, 255), width=14)
        d.ellipse([104, 104, 152, 152], fill=(255, 255, 255, 255))
        # 顶部凸起
        d.rounded_rectangle([96, 24, 160, 56], radius=10, fill=(74, 144, 226, 255))
        # 闪光灯
        d.ellipse([196, 60, 220, 84], fill=(255, 214, 102, 255))

    elif kind == "play":
        d.rounded_rectangle([16, 16, 240, 240], radius=40, fill=(52, 168, 83, 255))
        d.polygon([(100, 76), (100, 180), (184, 128)], fill=(255, 255, 255, 255))

    elif kind == "film":
        d.rounded_rectangle([16, 48, 240, 208], radius=24, fill=(155, 89, 182, 255))
        # 胶片孔
        for i in range(4):
            x = 36 + i * 52
            d.rectangle([x, 64, x + 26, 82], fill=(255, 255, 255, 220))
            d.rectangle([x, 174, x + 26, 192], fill=(255, 255, 255, 220))

    ico = path + ".ico"
    img.save(ico, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return ico


def make_shortcut(lnk_path, target, args="", workdir="", icon="", desc=""):
    """创建 .lnk 快捷方式"""

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                    ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    class CLSID_(ctypes.Structure):
        _fields_ = [("clsid", GUID)]

    # 用 WScript.Shell COM 创建(更简单可靠)
    ps = (
        '$ws = New-Object -ComObject WScript.Shell; '
        '$s = $ws.CreateShortcut("%s"); '
        '$s.TargetPath = "%s"; '
        '$s.Arguments = "%s"; '
        '$s.WorkingDirectory = "%s"; '
        '$s.IconLocation = "%s"; '
        '$s.Description = "%s"; '
        '$s.Save()'
    ) % (lnk_path, target, args, workdir, icon, desc)

    import subprocess
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                       capture_output=True)
    return r.returncode == 0


def main():
    print("桌面目录: %s" % DESKTOP)
    pyw = os.environ.get("TIMELAPSE_PYTHONW", "")
    if not pyw or not os.path.isfile(pyw):
        local_pyw = os.path.join(TOOLDIR, ".venv", "Scripts", "pythonw.exe")
        pyw = local_pyw if os.path.isfile(local_pyw) else (shutil.which("pythonw.exe") or sys.executable)
    launcher = pyw
    if os.path.isfile(pyw):
        launcher = os.path.join(os.path.dirname(os.path.abspath(pyw)), "TimelapseRecorder.exe")
        if not os.path.isfile(launcher):
            shutil.copy2(pyw, launcher)

    local_cfg_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TimelapseRecorder")
    os.makedirs(local_cfg_dir, exist_ok=True)
    with open(os.path.join(local_cfg_dir, "launcher.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(os.path.abspath(launcher))

    # 1) 延时屏录器主程序
    ico1 = os.path.join(TOOLDIR, "icon_screenrecorder_v14.ico")
    lnk1 = os.path.join(DESKTOP, "延时屏录器.lnk")
    ok1 = make_shortcut(lnk1, launcher, r'''"%s\app_web_v3.py"''' % TOOLDIR,
                        TOOLDIR, ico1, "屏幕延时记录与截屏工具")
    print("  %s %s" % ("[OK]" if ok1 else "[FAIL]", os.path.basename(lnk1)))

    # 2) 合成视频 工具
    ico2 = make_icon(os.path.join(ICODIR, "video"), "play")
    lnk2 = os.path.join(DESKTOP, "延时-合成视频.lnk")
    bat = os.path.join(TOOLDIR, "3-合成视频.bat")
    ok2 = make_shortcut(lnk2, bat, "", TOOLDIR, ico2, "把截图序列合成为延时视频")
    print("  %s %s" % ("[OK]" if ok2 else "[FAIL]", os.path.basename(lnk2)))

    return 0 if (ok1 and ok2) else 1


if __name__ == "__main__":
    raise SystemExit(main())




