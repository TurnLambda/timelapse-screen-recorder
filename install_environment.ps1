$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$root = $PSScriptRoot
$dataDir = $env:TIMELAPSE_DATA_DIR
if (-not $dataDir) { $dataDir = Join-Path $env:LOCALAPPDATA "TimelapseRecorder" }
$runtime = Join-Path $dataDir "runtime"
$venvPy = Join-Path $runtime "Scripts\python.exe"
$requirements = Join-Path $root "requirements.txt"
$preflight = Join-Path $root "preflight.py"

function Wait-IfNeeded {
    if ($env:TIMELAPSE_NO_PAUSE -ne "1") {
        Read-Host "按回车键退出" | Out-Null
    }
}

function Stop-Install([string]$message) {
    Write-Host ""
    Write-Host $message -ForegroundColor Red
    Wait-IfNeeded
    exit 1
}

Write-Host "============================================================"
Write-Host "延时屏录器 - 安装包外运行环境"
Write-Host "目标目录: $runtime"
Write-Host "============================================================"
Write-Host ""

$pythonExe = $null
$pythonArgs = @()

$py = Get-Command py.exe -ErrorAction SilentlyContinue
if ($py) {
    & $py.Source -3.12 -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $pythonExe = $py.Source
        $pythonArgs = @("-3.12")
    }
}

if (-not $pythonExe) {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python) {
        & $python.Source -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $pythonExe = $python.Source
            $pythonArgs = @()
        }
    }
}

if (-not $pythonExe) {
    Stop-Install @"
[错误] 未找到可用的 Python。
请先安装 64 位 Python 3.10 或更高版本（推荐 3.12 x64）。
下载地址: https://www.python.org/downloads/windows/
安装时请勾选 Add python.exe to PATH。
"@
}

& $pythonExe @pythonArgs -c "import sys, struct; raise SystemExit(0 if sys.version_info >= (3, 10) and struct.calcsize('P') == 8 else 1)" 2>$null
if ($LASTEXITCODE -ne 0) {
    Stop-Install "[错误] Python 必须是 64 位 3.10 或更高版本。"
}

$baseVersion = & $pythonExe @pythonArgs -c "import sys; print(sys.version.split()[0])"
Write-Host "使用 Python: $pythonExe ($baseVersion)"
Write-Host ""

if (-not (Test-Path -LiteralPath $venvPy)) {
    Write-Host "[1/3] 创建虚拟环境..."
    & $pythonExe @pythonArgs -m venv $runtime
    if ($LASTEXITCODE -ne 0) { Stop-Install "[错误] 虚拟环境创建失败。" }
} else {
    Write-Host "[1/3] 复用现有虚拟环境..."
}

if (-not (Test-Path -LiteralPath $venvPy)) {
    Stop-Install "[错误] 虚拟环境不完整：找不到 $venvPy"
}

$env:PYTHONUTF8 = "1"
Write-Host "[2/3] 升级 pip..."
& $venvPy -m pip install --disable-pip-version-check --upgrade pip
if ($LASTEXITCODE -ne 0) { Stop-Install "[错误] pip 升级失败。" }

Write-Host "[3/3] 安装 requirements.txt..."
& $venvPy -m pip install --disable-pip-version-check -r $requirements
if ($LASTEXITCODE -ne 0) { Stop-Install "[错误] 依赖安装失败，请检查网络和磁盘空间。" }

Write-Host ""
Write-Host "运行启动预检..."
& $venvPy $preflight
if ($LASTEXITCODE -ne 0) {
    Stop-Install "[错误] 依赖已安装，但启动预检未通过。请根据上面的缺失项处理 WebView2 或依赖。"
}

New-Item -ItemType Directory -Path $dataDir -Force | Out-Null
Set-Content -LiteralPath (Join-Path $dataDir "launcher.txt") -Value (Join-Path $runtime "Scripts\pythonw.exe") -Encoding UTF8

Write-Host ""
Write-Host "安装完成。启动器已写入:"
Write-Host (Join-Path $dataDir "launcher.txt")
Write-Host "现在可以双击“延时屏录器.exe”启动。"
Write-Host ""
Wait-IfNeeded
exit 0
