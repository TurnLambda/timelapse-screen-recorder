$ErrorActionPreference = "SilentlyContinue"
$dataDir = $env:TIMELAPSE_DATA_DIR
if (-not $dataDir) { $dataDir = Join-Path $env:LOCALAPPDATA "TimelapseRecorder" }
$pidFile = Join-Path $dataDir "app.pid"

if (-not (Test-Path -LiteralPath $pidFile)) {
    Write-Host "未找到运行中的延时屏录器（PID 文件不存在）。"
    exit 0
}

try {
    $info = Get-Content -LiteralPath $pidFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $targetPid = [int]$info.pid
    $started = [DateTime]::Parse([string]$info.started).ToUniversalTime()
} catch {
    Remove-Item -LiteralPath $pidFile -Force
    Write-Host "PID 文件无效，已清理。"
    exit 1
}

$process = Get-Process -Id $targetPid
if ($null -eq $process) {
    Remove-Item -LiteralPath $pidFile -Force
    Write-Host "程序已经退出，已清理旧 PID 文件。"
    exit 0
}

$actualStarted = $process.StartTime.ToUniversalTime()
if ([Math]::Abs(($actualStarted - $started).TotalSeconds) -gt 5) {
    Write-Host "PID 已被其他进程复用，为安全起见未结束任何进程；请手工重启电脑后再试。"
    exit 1
}

Write-Host "正在结束延时屏录器（PID $targetPid）..."
& taskkill.exe /PID $targetPid /T /F | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "结束进程失败，错误码: $LASTEXITCODE"
    exit $LASTEXITCODE
}

Remove-Item -LiteralPath $pidFile -Force
Write-Host "延时屏录器及其子进程已结束。"
exit 0
