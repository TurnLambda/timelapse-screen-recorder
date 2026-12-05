using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("延时屏录器")]
[assembly: AssemblyProduct("延时屏录器")]
[assembly: AssemblyDescription("Windows 多屏延时截图与录屏工具")]
[assembly: AssemblyCompany("延时屏录器")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        string dir = Path.GetDirectoryName(Application.ExecutablePath);
        string app = Path.Combine(dir, "app_web_v3.py");
        if (!File.Exists(app))
        {
            Fail("找不到 app_web_v3.py，请确认启动器与程序文件在同一目录。");
            return;
        }

        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string cfgDir = Path.Combine(local, "TimelapseRecorder");
        Directory.CreateDirectory(cfgDir);
        string launcherCfg = Path.Combine(cfgDir, "launcher.txt");
        string launcher = ReadLauncher(launcherCfg);

        // 包外运行时优先，避免解压新版交接包时把旧 .venv 一起删除。
        if (string.IsNullOrEmpty(launcher) || !File.Exists(launcher))
        {
            launcher = Path.Combine(cfgDir, "runtime", "Scripts", "pythonw.exe");
        }
        if (!File.Exists(launcher))
        {
            launcher = Path.Combine(dir, ".venv", "Scripts", "pythonw.exe");
        }
        if (!File.Exists(launcher))
        {
            launcher = FindOnPath("pythonw.exe");
        }
        if (string.IsNullOrEmpty(launcher))
        {
            launcher = FindOnPath("python.exe");
        }
        if (string.IsNullOrEmpty(launcher))
        {
            Fail(
                "缺少 Python 运行环境。\r\n\r\n" +
                "请先安装 64 位 Python 3.12，然后双击程序目录中的“安装环境.bat”。\r\n\r\n" +
                "安装环境目录：\r\n" + Path.Combine(cfgDir, "runtime") + "\r\n\r\n" +
                "启动器配置：\r\n" + launcherCfg
            );
            return;
        }

        try
        {
            ProcessStartInfo info = new ProcessStartInfo();
            info.FileName = launcher;
            info.Arguments = Quote(app);
            info.WorkingDirectory = dir;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.EnvironmentVariables["TIMELAPSE_CONFIG_PATH"] = Path.Combine(cfgDir, "config.json");
            info.EnvironmentVariables["TIMELAPSE_DIALOG_MODE"] = "pywebview";

            using (Process child = Process.Start(info))
            {
                if (child == null)
                {
                    Fail("启动失败：未能创建 Python 子进程。");
                    return;
                }

                // 主窗口通常会在 3 秒内保持运行；若已退出，则必须把失败原因展示给用户。
                if (!child.WaitForExit(3000))
                {
                    return;
                }

                int exitCode = child.ExitCode;
                string logPath = Path.Combine(cfgDir, "startup_error.log");
                string reason = exitCode == 0
                    ? "程序在启动后立即退出。"
                    : "依赖环境不完整或程序启动失败（退出码 " + exitCode + "）。";
                Fail(
                    reason + "\r\n\r\n" +
                    "请先双击程序目录中的“安装环境.bat”安装或修复依赖环境。\r\n\r\n" +
                    "详细日志：\r\n" + logPath
                );
            }
        }
        catch (Exception ex)
        {
            Fail("启动失败：\r\n" + ex.Message + "\r\n\r\n启动器：\r\n" + launcher);
        }
    }

    private static string ReadLauncher(string path)
    {
        try
        {
            if (File.Exists(path))
            {
                return File.ReadAllText(path).Trim().Trim('"');
            }
        }
        catch
        {
        }
        return "";
    }

    private static string FindOnPath(string fileName)
    {
        string path = Environment.GetEnvironmentVariable("PATH") ?? "";
        string[] parts = path.Split(';');
        foreach (string part in parts)
        {
            try
            {
                if (string.IsNullOrWhiteSpace(part))
                {
                    continue;
                }
                string candidate = Path.Combine(part.Trim().Trim('"'), fileName);
                if (File.Exists(candidate))
                {
                    return candidate;
                }
            }
            catch
            {
            }
        }
        return "";
    }

    private static string Quote(string value)
    {
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }

    private static void Fail(string message)
    {
        Environment.ExitCode = 1;
        MessageBox.Show(message, "延时屏录器", MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
