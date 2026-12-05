# -*- coding: utf-8 -*-
"""原生 Windows 文件夹选择框（不依赖 pywebview，不会重复弹）"""
import ctypes
import ctypes.wintypes as wintypes


class BROWSEINFOW(ctypes.Structure):
    _fields_ = [
        ("hwndOwner", wintypes.HWND),
        ("pidlRoot", ctypes.c_void_p),
        ("pszDisplayName", wintypes.LPWSTR),
        ("lpszTitle", wintypes.LPCWSTR),
        ("ulFlags", wintypes.UINT),
        ("lpfn", ctypes.c_void_p),
        ("lParam", wintypes.LPARAM),
        ("iImage", ctypes.c_int),
    ]


def 选择文件夹(标题="选择文件夹", 初始路径=""):
    """
    弹出原生 Windows 文件夹选择对话框，返回选中路径或 None
    用 SHBrowseForFolderW + SHGetPathFromIDListW
    """
    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        user32 = ctypes.windll.user32

        # 初始化 COM
        ole32.CoInitialize(None)

        缓冲区 = ctypes.create_unicode_buffer(260)
        bi = BROWSEINFOW()
        bi.hwndOwner = user32.GetForegroundWindow()
        bi.pszDisplayName = ctypes.cast(缓冲区, wintypes.LPWSTR)
        bi.lpszTitle = 标题
        # BIF_RETURNONLYFSDIRS(1) | BIF_NEWDIALOGSTYLE(0x40) | BIF_EDITBOX(0x10)
        bi.ulFlags = 0x1 | 0x40 | 0x10

        pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
        if not pidl:
            ole32.CoUninitialize()
            return None

        路径缓冲 = ctypes.create_unicode_buffer(260)
        ok = shell32.SHGetPathFromIDListW(pidl, 路径缓冲)
        # 释放 pidl
        ole32.CoTaskMemFree(pidl)
        ole32.CoUninitialize()

        if ok:
            return 路径缓冲.value
        return None
    except Exception as e:
        return None


if __name__ == "__main__":
    print("测试：弹文件夹选择框")
    p = 选择文件夹("测试一下", "")
    print("结果:", p)
