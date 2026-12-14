<#
.SYNOPSIS
  AlphaBooth Windows 一键离线环境安装脚本（适用于 i5 / 8GB RAM / 256GB SSD 触控一体机）
.DESCRIPTION
  1. 检查 Python 3.12+ 与 Node.js 20+
  2. 创建 backend/.venv 并安装 Python 依赖
  3. 安装 frontend 依赖并执行生产构建（输出至 frontend/dist 由后端单端口托管）
  4. 可选放行 Windows 专用网络防火墙 TCP 8000 端口供局域网 iPad / 手机访问
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"

Write-Host "=== AlphaBooth Windows 安装开始 ===" -ForegroundColor Cyan
Write-Host "仓库目录: $RepoRoot"

# 1. Check Python & Node
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "未检测到 python，请先安装 Python 3.12+ 并勾选 Add to PATH。"
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "未检测到 npm，请先安装 Node.js 20+ LTS。"
}

# 2. Setup Python virtual environment
Write-Host "`n[1/3] 初始化后端 Python 虚拟环境并安装依赖..." -ForegroundColor Yellow
Push-Location $BackendDir
try {
    if (-not (Test-Path ".venv")) {
        python -m venv .venv
    }
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\pip.exe install -r requirements.txt
} finally {
    Pop-Location
}

# 3. Build frontend static bundle
Write-Host "`n[2/3] 安装前端依赖并构建离线静态包 (frontend/dist)..." -ForegroundColor Yellow
Push-Location $FrontendDir
try {
    npm install
    npm run build
} finally {
    Pop-Location
}

# 4. Optional Windows Firewall rule for LAN port 8000
Write-Host "`n[3/3] 检查 Windows 防火墙 TCP 8000 端口规则..." -ForegroundColor Yellow
try {
    $ruleName = "AlphaBooth Local Server (TCP 8000)"
    $existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    if (-not $existing) {
        New-NetFirewallRule `
            -DisplayName $ruleName `
            -Direction Inbound `
            -Protocol TCP `
            -LocalPort 8000 `
            -Action Allow `
            -Profile Private | Out-Null
        Write-Host "已放行专用网络 TCP 8000 端口。" -ForegroundColor Green
    } else {
        Write-Host "防火墙规则已存在，跳过。" -ForegroundColor Green
    }
} catch {
    Write-Warning "未能自动创建防火墙规则（需要管理员权限）。请以管理员身份运行或手动放行 TCP 8000。"
}

Write-Host "`n=== AlphaBooth 安装完成！可运行 scripts\start_alphabooth.ps1 启动现场模式 ===" -ForegroundColor Green
