#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== AlphaBooth macOS / Linux 一键安装与启动 ==="

# Prefer Python 3.12/3.13 if available, otherwise fall back to default python3 (3.14+ supported)
PYTHON_BIN="python3"
for candidate in python3.12 python3.13 python3.11; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$candidate"
    break
  fi
done
echo "使用 Python: $($PYTHON_BIN --version)"

if [ ! -x "backend/.venv/bin/uvicorn" ]; then
  echo "[1/3] 创建 Python 虚拟环境并安装后端依赖..."
  rm -rf backend/.venv
  "$PYTHON_BIN" -m venv backend/.venv
  backend/.venv/bin/pip install --upgrade pip
  backend/.venv/bin/pip install -r backend/requirements.txt
else
  echo "[1/3] 检测到后端虚拟环境已就绪，跳过安装。"
fi

if [ ! -d "frontend/dist" ]; then
  echo "[2/3] 安装前端依赖并构建生产包..."
  (cd frontend && npm install && npm run build)
else
  echo "[2/3] 检测到前端构建产物 frontend/dist，跳过构建。"
fi

echo "[3/3] 启动 AlphaBooth 本地离线服务 (http://127.0.0.1:8000)..."
(sleep 2 && open "http://127.0.0.1:8000/launcher" 2>/dev/null || true) &
cd backend
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
