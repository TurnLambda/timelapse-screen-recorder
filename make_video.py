# -*- coding: utf-8 -*-
"""
make_video.py -- 把延时截图序列合成为视频

用法:
    python make_video.py <会话目录> [选项]
    python make_video.py "%USERPROFILE%\\Videos\\延时屏录器\\20260919_201530" --fps 30

参数:
    --fps N       帧率 (默认 30)
    --screen N    只合成第 N 块屏 (默认全部, 每块屏各出一个视频)
    --crf N       画质 (0-51, 越小越好, 默认 20)
    --out DIR     输出目录 (默认写到会话目录下)
    --ffmpeg PATH 手动指定 ffmpeg

如不传目录, 会列出最近的会话让你选.
"""
import os
import sys
import glob
import argparse
import json
import subprocess
import shutil
import re


def find_ffmpeg(user_path=None):
    """找一个可用的 ffmpeg (优先完整版)"""
    candidates = []
    if user_path:
        candidates.append(user_path)
    config_root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    ffmpeg_config = os.path.join(config_root, "TimelapseRecorder", "ffmpeg.txt")
    configured = ""
    try:
        with open(ffmpeg_config, "r", encoding="utf-8-sig") as f:
            configured = f.readline().strip().strip('"')
    except Exception:
        pass
    candidates += [
        os.environ.get("FFMPEG", ""),
        configured,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg.exe"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "ffmpeg", "bin", "ffmpeg.exe"),
    ]
    w = shutil.which("ffmpeg")
    if w:
        candidates.append(w)

    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def default_session_root():
    """读取本机配置中的会话根目录，找不到时返回用户视频目录。"""
    cfg_path = os.environ.get("TIMELAPSE_CONFIG_PATH")
    if not cfg_path:
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        cfg_path = os.path.join(local, "TimelapseRecorder", "config.json")
    candidates = []
    try:
        with open(cfg_path, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
        if isinstance(cfg, dict):
            candidates.extend([cfg.get("session_root", ""), cfg.get("output_dir", "")])
    except Exception:
        pass
    candidates.append(os.path.join(os.path.expanduser("~"), "Videos", "延时屏录器"))
    for value in candidates:
        if value and os.path.isdir(value):
            return value
    return candidates[-1]


def supports_option(ffmpeg, opt):
    """检测 ffmpeg 是否支持某参数(例如 -crf / -pix_fmt)"""
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-h", "full"],
                           capture_output=True, timeout=20)
        txt = (r.stdout or b"").decode("utf-8", "ignore") + \
              (r.stderr or b"").decode("utf-8", "ignore")
        return opt in txt
    except Exception:
        return False


def list_sessions(root):
    """列出包含 screenN 子目录的会话目录, 按时间倒序"""
    out = []
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        p = os.path.join(root, name)
        if not os.path.isdir(p):
            continue
        subs = [d for d in os.listdir(p)
                if d.lower().startswith("screen") and os.path.isdir(os.path.join(p, d))]
        if subs:
            # 统计帧数
            total = 0
            for s in subs:
                total += len(glob.glob(os.path.join(p, s, "*.jpg"))) + \
                         len(glob.glob(os.path.join(p, s, "*.png")))
            out.append((os.path.getmtime(p), p, sorted(subs), total))
    out.sort(reverse=True)
    return out


def pick_session(root):
    """交互式选择会话(无参数时)"""
    sessions = list_sessions(root)
    if not sessions:
        print("在 %s 下没找到任何会话目录(需要包含 screenN 子目录)" % root)
        return None
    print("找到 %d 个会话:" % len(sessions))
    for i, (mt, p, subs, n) in enumerate(sessions[:15]):
        import datetime
        t = datetime.datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M")
        print("  [%d] %s   %s   屏幕:%s  共 %d 帧" % (
            i, os.path.basename(p), t, ",".join(subs), n))
    try:
        idx = input("选择编号 (回车=0): ").strip() or "0"
        return sessions[int(idx)][1]
    except Exception:
        return sessions[0][1]


def build_output_name(session_dir, screen_dir):
    """生成包含会话时间和屏幕编号的唯一视频文件名。"""
    session_name = os.path.basename(os.path.normpath(session_dir)) or "session"
    session_name = re.sub(r'[<>:"/\\|?*]+', "_", session_name).strip(" .")
    return "延时屏录器_%s_%s.mp4" % (session_name, screen_dir)


def make_video_for_screen(ffmpeg, frames_dir, out_path, fps, crf):
    """把某块屏的图片序列合成 mp4"""
    frames = sorted(glob.glob(os.path.join(frames_dir, "*.jpg"))) + \
             sorted(glob.glob(os.path.join(frames_dir, "*.png")))
    if not frames:
        print("  [跳过] %s 没有图片" % frames_dir)
        return False, 0

    n = len(frames)
    ext = os.path.splitext(frames[0])[1].lower()

    # 用 concat demuxer (最稳, 不受 glob 支持影响)
    listfile = os.path.join(frames_dir, "_frames.txt")
    with open(listfile, "w", encoding="utf-8") as f:
        for fp in frames:
            # ffmpeg concat 需要 file 'path' 形式, 路径分隔符用 /
            p = fp.replace("\\", "/").replace("'", r"'\''")
            f.write("file '%s'\n" % p)

    # 尝试不同的编码参数组合(兼容精简版 ffmpeg)
    attempts = [
        (["-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
          "-pix_fmt", "yuv420p"], "标准 H.264"),
        (["-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p"], "无preset"),
        (["-c:v", "libx264", "-qscale:v", "3"], "qscale"),
        (["-c:v", "mpeg4", "-qscale:v", "3"], "MPEG4 兜底"),
    ]

    for extra, desc in attempts:
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
               "-f", "concat", "-safe", "0", "-r", str(fps), "-i", listfile] + extra + [out_path]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=3600)
            if r.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                try:
                    os.remove(listfile)
                except Exception:
                    pass
                print("  [完成] %s  (%d 帧, %s)" % (
                    os.path.basename(out_path), n, desc))
                return True, n
        except Exception as e:
            print("  尝试 %s 失败: %s" % (desc, e))

    try:
        os.remove(listfile)
    except Exception:
        pass
    err = (r.stderr or b"").decode("utf-8", "ignore")[-500:] if 'r' in dir() else ""
    print("  [失败] %s" % err)
    return False, 0


def main():
    ap = argparse.ArgumentParser(description="延时截图 -> 视频")
    ap.add_argument("session", nargs="?", help="会话目录(含 screenN)")
    ap.add_argument("--fps", type=int, default=30, help="帧率, 默认30")
    ap.add_argument("--screen", type=int, default=0, help="只合成第N块屏(0=全部)")
    ap.add_argument("--crf", type=int, default=20, help="画质, 越小越好, 默认20")
    ap.add_argument("--out", default="", help="输出目录")
    ap.add_argument("--ffmpeg", default="", help="手动指定 ffmpeg 路径")
    ap.add_argument("--root", default=default_session_root(), help="会话根目录(交互选择用)")
    args = ap.parse_args()

    ffmpeg = find_ffmpeg(args.ffmpeg)
    if not ffmpeg:
        print("找不到 ffmpeg!")
        print("  可设置 FFMPEG 环境变量、写入 ffmpeg.txt，或用 --ffmpeg 指定路径。")
        return 1
    print("使用 ffmpeg: %s" % ffmpeg)

    session = args.session
    if not session:
        session = pick_session(args.root)
        if not session:
            return 1

    if not os.path.isdir(session):
        print("目录不存在: %s" % session)
        return 1

    # 找屏目录
    subs = sorted([d for d in os.listdir(session)
                   if d.lower().startswith("screen") and
                   os.path.isdir(os.path.join(session, d))])
    if not subs:
        print("%s 下没有 screenN 子目录" % session)
        return 1

    if args.screen > 0:
        want = "screen%d" % args.screen
        subs = [s for s in subs if s == want]
        if not subs:
            print("找不到 %s" % want)
            return 1

    outdir = args.out or os.path.join(session, "_video")
    os.makedirs(outdir, exist_ok=True)

    print("=" * 50)
    print("会话: %s" % session)
    print("输出: %s  帧率: %d" % (outdir, args.fps))
    print("=" * 50)

    ok_cnt = 0
    for s in subs:
        fd = os.path.join(session, s)
        outp = os.path.join(outdir, build_output_name(session, s))
        print("[%s]" % s)
        ok, n = make_video_for_screen(ffmpeg, fd, outp, args.fps, args.crf)
        if ok:
            ok_cnt += 1

    print("")
    print("完成: %d/%d 个视频" % (ok_cnt, len(subs)))
    print("输出目录: %s" % outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
