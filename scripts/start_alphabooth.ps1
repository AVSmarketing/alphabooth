<#
.SYNOPSIS
  AlphaBooth 现场防故障启动与崩溃自启守护脚本（Windows Edge Kiosk）
.DESCRIPTION
  1. 加载根目录 .env（如存在，可用于配置 PIN、Sony/DNP Provider 或 SMTP 补发参数）
  2. 在后台守护循环中启动 FastAPI 本地服务（0.0.0.0:8000），若意外崩溃 2 秒内自动重启并记录日志
  3. 等待 /api/health 就绪后以 Microsoft Edge Kiosk 全屏无边框模式打开 /booth
#>

param(
    [switch]$NoKiosk
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$DataDir = Join-Path $RepoRoot "data"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$EnvFile = Join-Path $RepoRoot ".env"

if (-not (Test-Path $UvicornExe)) {
    throw "未找到 $UvicornExe，请先运行 scripts\install_windows.ps1。"
}

New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
$WatchdogLog = Join-Path $DataDir "watchdog.log"

# Load optional .env key=value pairs
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            [System.Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
}

$Port = if ($env:ALPHABOOTH_PORT) { $env:ALPHABOOTH_PORT } else { "8000" }
$HealthUrl = "http://127.0.0.1:$Port/api/health"
$BoothUrl = "http://127.0.0.1:$Port/booth"

# Launch resilient backend watchdog in a minimized PowerShell job window
$WatchdogScript = @"
Set-Location '$BackendDir'
while (`$true) {
    `$ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -Path '$WatchdogLog' -Value "[`$ts] Starting AlphaBooth backend on port $Port..."
    & '$UvicornExe' app.main:app --host 0.0.0.0 --port $Port
    `$code = `$LASTEXITCODE
    `$tsEnd = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -Path '$WatchdogLog' -Value "[`$tsEnd] Backend exited with code `$code. Restarting in 2s..."
    Start-Sleep -Seconds 2
}
"@

Start-Process -FilePath "powershell.exe" `
    -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $WatchdogScript) `
    -WindowStyle Minimized

Write-Host "正在等待 AlphaBooth 后端就绪 ($HealthUrl)..." -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        if ($resp.offline_mode) {
            $ready = $true
            break
        }
    } catch {
        Start-Sleep -Milliseconds 500
    }
}

if (-not $ready) {
    Write-Warning "后端启动超时，请检查 $WatchdogLog"
    exit 1
}

Write-Host "AlphaBooth 后端已就绪！" -ForegroundColor Green

if (-not $NoKiosk) {
    $EdgeCandidates = @(
        "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
    )
    $EdgeExe = $EdgeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($EdgeExe) {
        Write-Host "正在启动 Microsoft Edge Kiosk 全屏触控拍摄端..." -ForegroundColor Cyan
        Start-Process -FilePath $EdgeExe -ArgumentList @(
            "--kiosk", $BoothUrl,
            "--edge-kiosk-type=fullscreen",
            "--no-first-run",
            "--disable-pinch",
            "--overscroll-history-navigation=0"
        )
    } else {
        Write-Warning "未找到 Microsoft Edge，请手动用浏览器打开 $BoothUrl"
    }
}
