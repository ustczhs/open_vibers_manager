# Open Vibers Manager

个人多工程 Vibe Coding 状态看板：从 Kiro / Cursor / Codex / OpenCode 本地会话整理进展，Git 校验与提交提醒。

## 功能（P0）

- 手动配置扫描目录，发现 Git 工程
- 白 / 灰 / 黑名单分级，看板集中管理
- 白名单工程：会话活跃指示、LLM 增量摘要、Git 状态与提醒
- 一键打开工程目录 / 终端
- 每日 20:00 自动刷新（可配置），支持手动刷新

## 安装

```bash
cd open_vibers_manager
pip install -e ".[dev]"
cp config.example.yaml config.yaml   # 可选，编辑服务端口与会话路径等
```

## 使用

```bash
# 启动看板（默认 http://127.0.0.1:8765）
open-vibers serve

# 仅扫描工程（需先在设置页添加扫描目录）
open-vibers scan

# 刷新所有白名单工程
open-vibers refresh
```

首次使用：

1. 打开浏览器访问看板
2. 进入「设置」，添加扫描根目录，配置 LLM 并点击「测试 LLM 连接」
3. 点击「扫描工程」，在灰名单中将工程调至白名单
4. 点击「全部刷新」或单卡片「刷新」生成摘要

## 配置

`config.yaml` 或 `~/.config/open-vibers-manager/config.yaml`：

- `session_sources`：四源会话路径
- `scheduler`：默认定时 20:00
- `actions.terminal_command`：终端启动命令，`{path}` 为工程路径

**LLM 仅通过看板「设置」页配置**，保存在 `~/.local/share/open-vibers-manager/open_vibers.db`，不在 `config.yaml` 中。

## Linux 可执行文件发布

在 Ubuntu 上打包：

```bash
./scripts/build-linux.sh
```

产物：`dist/open-vibers-manager-<version>-linux-x86_64.tar.gz`

解压后运行：

```bash
tar -xzf open-vibers-manager-0.1.0-linux-x86_64.tar.gz
cd open-vibers-manager-0.1.0-linux-x86_64
./open-vibers serve
```

## 开发

```bash
pytest
```

## 架构

- Python 核心：`src/open_vibers/`
- Web 看板：`web/`
- 数据：SQLite（默认 `~/.local/share/open-vibers-manager/open_vibers.db`）
