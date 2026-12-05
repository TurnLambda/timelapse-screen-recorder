$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$root = $PSScriptRoot
$dataDir = $env:TIMELAPSE_DATA_DIR
if (-not $dataDir) { $dataDir = Join-Path $env:LOCALAPPDATA "TimelapseRecorder" }
$app = Join-Path $root "app_web_v3.py"
$cfg = Join-Path $dataDir "launcher.txt"

function Wait-IfNeeded {
    if ($env:TIMELAPSE_NO_PAUSE -ne "1") {
        Read-Host "按回车键退出" | Out-Null
    }
}

$launcher = ""
if (Test-Path -LiteralPath $cfg) {
    $launcher = (Get-Content -LiteralPath $cfg -Raw -Encoding UTF8).Trim().Trim('"')
}
if (-not $launcher -or -not (Test-Path -LiteralPath $launcher)) {
    $launcher = Join-Path $dataDir "runtime\Scripts\pythonw.exe"
}
if (-not (Test-Path -LiteralPath $launcher)) {
    $launcher = Join-Path $root ".venv\Scripts\pythonw.exe"
}
if (-not (Test-Path -LiteralPath $launcher)) {
    $pythonw = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($pythonw) { $launcher = $pythonw.Source }
}
if (-not (Test-Path -LiteralPath $launcher)) {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python) { $launcher = $python.Source }
}
if (-not $launcher -or -not (Test-Path -LiteralPath $launcher)) {
    Write-Host "缺少 Python 运行环境。" -ForegroundColor Red
    Write-Host "请先安装 64 位 Python 3.12，然后双击“安装环境.bat”。"
    Write-Host "https://www.python.org/downloads/windows/"
    Wait-IfNeeded
    exit 1
}

$pythonExe = Join-Path (Split-Path -Parent $launcher) "python.exe"
if (Test-Path -LiteralPath $pythonExe) {
    & $pythonExe (Join-Path $root "preflight.py")
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "启动预检失败，请先双击“安装环境.bat”。" -ForegroundColor Red
        Wait-IfNeeded
        exit 1
    }
}

$env:TIMELAPSE_CONFIG_PATH = Join-Path $dataDir "config.json"
$env:TIMELAPSE_DIALOG_MODE = "pywebview"
$appArg = '"' + $app.Replace('"', '\"') + '"'
Start-Process -FilePath $launcher -ArgumentList $appArg -WorkingDirectory $root
exit 0
