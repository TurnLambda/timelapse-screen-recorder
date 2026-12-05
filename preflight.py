# -*- coding: utf-8 -*-
"""启动前环境检查。

此模块只使用 Python 标准库，确保在第三方依赖缺失时仍能运行。
"""
import importlib.metadata
import importlib.util
import os
import shutil
import sys
from datetime import datetime


DEPENDENCIES = (
    {"module": "webview", "package": "pywebview", "display": "pywebview"},
    {"module": "PIL", "package": "Pillow", "display": "Pillow"},
    {"module": "numpy", "package": "numpy", "display": "numpy"},
    {"module": "win32api", "package": "pywin32", "display": "pywin32"},
    {"module": "dxcam", "package": "dxcam", "display": "dxcam"},
    {"module": "cv2", "package": "opencv-python", "display": "opencv-python"},
)


def _find_spec(module_name):
    try:
        return importlib.util.find_spec(module_name)
    except Exception:
        return None


def _package_version(distribution_name):
    try:
        return importlib.metadata.version(distribution_name)
    except Exception:
        return ""


def _read_configured_ffmpeg():
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    cfg = os.path.join(local, "TimelapseRecorder", "ffmpeg.txt")
    try:
        with open(cfg, "r", encoding="utf-8-sig") as f:
            value = f.readline().strip().strip('"')
        return value if value and os.path.isfile(value) else ""
    except Exception:
        return ""


def find_ffmpeg():
    candidates = [
        os.environ.get("FFMPEG", ""),
        _read_configured_ffmpeg(),
        shutil.which("ffmpeg") or "",
    ]
    try:
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg.exe"))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "ffmpeg", "bin", "ffmpeg.exe"))
    except Exception:
        pass
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def check_webview2():
    """返回 WebView2 Runtime 状态，不修改系统设置。"""
    if _find_spec("webview") is None:
        return {"ok": False, "version": "", "error": "pywebview 未安装，无法检查 WebView2"}
    try:
        # 导入 pywebview 的平台模块会加载 WebView2 .NET 互操作程序集。
        import webview.platforms.edgechromium  # noqa: F401
        from Microsoft.Web.WebView2.Core import CoreWebView2Environment

        version = CoreWebView2Environment.GetAvailableBrowserVersionString()
        version = str(version or "").strip()
        if not version:
            raise RuntimeError("系统未提供 WebView2 Runtime 版本")
        return {"ok": True, "version": version, "error": ""}
    except Exception as exc:
        return {"ok": False, "version": "", "error": "%s: %s" % (type(exc).__name__, exc)}


def inspect_environment():
    dependencies = []
    missing = []
    for item in DEPENDENCIES:
        available = _find_spec(item["module"]) is not None
        version = _package_version(item["package"]) if available else ""
        state = {
            "display": item["display"],
            "module": item["module"],
            "package": item["package"],
            "ok": available,
            "version": version,
        }
        dependencies.append(state)
        if not available:
            missing.append(item["display"])

    webview2 = check_webview2()
    return {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ok": not missing and bool(webview2.get("ok")),
        "missing": missing,
        "dependencies": dependencies,
        "webview2": webview2,
        "python_executable": sys.executable,
        "python_version": sys.version.replace("\n", " "),
        "ffmpeg": find_ffmpeg(),
    }


def format_report(report):
    lines = []
    lines.append("Python: %s" % report.get("python_executable", ""))
    lines.append("Python 版本: %s" % report.get("python_version", ""))
    lines.append("依赖检查:")
    for item in report.get("dependencies", []):
        mark = "OK" if item.get("ok") else "缺失"
        version = (" (%s)" % item.get("version")) if item.get("version") else ""
        lines.append("  - %s: %s%s" % (item.get("display", "?"), mark, version))
    webview2 = report.get("webview2", {})
    if webview2.get("ok"):
        lines.append("WebView2: OK (%s)" % webview2.get("version", ""))
    else:
        lines.append("WebView2: 不可用 (%s)" % webview2.get("error", "未知错误"))
    lines.append("ffmpeg: %s" % (report.get("ffmpeg") or "未找到（合成视频前需要配置）"))
    lines.append("总状态: %s" % ("通过" if report.get("ok") else "未通过"))
    return "\n".join(lines)


def format_failure_message(report, log_path=""):
    missing = list(report.get("missing") or [])
    webview2 = report.get("webview2", {})
    lines = ["依赖环境不完整，程序无法启动。", ""]
    if missing:
        lines.append("缺少以下 Python 包:")
        for name in missing:
            lines.append("  - %s" % name)
        lines.append("")
    if not webview2.get("ok"):
        lines.append("WebView2 不可用: %s" % webview2.get("error", "未知错误"))
        lines.append("请安装 Microsoft Edge WebView2 Runtime (Evergreen)。")
        lines.append("")
    lines.append("修复方法:")
    lines.append("1. 安装 64 位 Python 3.12，并确保 python.exe 可用。")
    lines.append("2. 双击程序目录中的“安装环境.bat”。")
    lines.append("3. 安装完成后重新启动“延时屏录器.exe”。")
    if log_path:
        lines.extend(["", "详细日志:", log_path])
    return "\n".join(lines)


def write_startup_log(log_path, report, event="startup"):
    """追加一条启动日志，失败时也不要影响主流程。"""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("=" * 72 + "\n")
            f.write("[%s] %s\n" % (report.get("time") or datetime.now().isoformat(timespec="seconds"), event))
            f.write(format_report(report) + "\n")
    except Exception:
        pass


def main():
    report = inspect_environment()
    text = format_report(report)
    try:
        print(text)
    except Exception:
        sys.stdout.buffer.write(text.encode("utf-8", "replace"))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
