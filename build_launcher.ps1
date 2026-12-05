$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe /codepage:65001 /out:"$root\延时屏录器.exe" /win32icon:"$root\icon_screenrecorder_v14.ico" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "$root\launcher.cs"
