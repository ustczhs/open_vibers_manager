#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(python3 -c "import re; print(re.search(r'version = \"([^\"]+)\"', open('pyproject.toml').read()).group(1))")"
OUT_NAME="open-vibers-manager-${VERSION}-linux-x86_64"

echo "==> Installing build dependencies"
python3 -m pip install --user -q pyinstaller
python3 -m pip install --user -q .

echo "==> Running PyInstaller"
# 避免 ROS / Jupyter 等污染打包环境
env PYTHONPATH="" python3 -m PyInstaller --noconfirm --clean open-vibers.spec

echo "==> Packaging release archive"
rm -rf "dist/${OUT_NAME}" "dist/${OUT_NAME}.tar.gz"
mkdir -p "dist/${OUT_NAME}"
cp -a dist/open-vibers/. "dist/${OUT_NAME}/"
cp config.example.yaml "dist/${OUT_NAME}/"
cat > "dist/${OUT_NAME}/README-release.txt" <<EOF
Open Vibers Manager ${VERSION} (Linux x86_64)

运行:
  ./open-vibers serve

浏览器访问:
  http://127.0.0.1:8765

首次使用:
  1. 复制 config.example.yaml 为 config.yaml（与可执行文件同目录，或 ~/.config/open-vibers-manager/）
  2. 按需修改扫描目录、终端命令等
  3. LLM 在看板「设置」页配置

依赖:
  - 本机需已安装 git（用于 Git 状态）
  - 可选 zenity（设置页「选择目录」）

其他命令:
  ./open-vibers scan
  ./open-vibers refresh
EOF

tar -czf "dist/${OUT_NAME}.tar.gz" -C dist "${OUT_NAME}"

echo "==> Done: dist/${OUT_NAME}.tar.gz"
ls -lh "dist/${OUT_NAME}.tar.gz"
