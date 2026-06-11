# Open Vibers Manager

个人多工程 Vibe Coding 看板：扫描本地工程，聚合 Kiro / Cursor / Codex / OpenCode 会话进展，LLM 增量摘要，Git 状态与提交/推送提醒。

## 功能

- **工程发现**：配置扫描根目录，递归发现 Git 仓库；同时从四源会话文件反查有 AI 对话但未必已入库的工程
- **分级管理**：白 / 灰 / 黑名单；生命周期（开发中 / 暂停 / 完成 / 放弃）、需关注标记、项目备注
- **会话聚合**：四源适配器增量读取对话（游标去重）；watchdog 监听会话文件，白名单工程显示活跃状态
- **LLM 摘要**（OpenAI 兼容 / Ollama）：最近进展、进行中、阻塞项；结合代码变更提示与 Git 未提交文件；支持增量更新与窗口重摘要
- **Git 快照**：分支、最近提交、未提交文件；活跃后待提交提醒、领先上游待推送提醒
- **快捷操作**：打开工程目录、启动终端（命令可配）
- **定时刷新**：默认定时 20:00 刷新全部白名单工程；看板支持手动扫描 / 单卡 / 全部刷新

## 安装

```bash
cd open_vibers_manager
pip install -e ".[dev]"
cp config.example.yaml config.yaml   # 可选
```

## 使用

```bash
open-vibers serve      # 启动看板，默认 http://127.0.0.1:8765
open-vibers scan       # 扫描工程（需先在设置页添加扫描目录）
open-vibers refresh    # 刷新全部白名单工程
```

首次使用：

1. 浏览器打开看板 →「设置」添加扫描目录，配置 LLM 并测试连接
2.「扫描工程」，在灰名单中将工程调至白名单
3. 点「全部刷新」或单卡「刷新」生成摘要

## 配置

| 位置 | 内容 |
|------|------|
| `config.yaml` 或 `~/.config/open-vibers-manager/config.yaml` | 服务端口、`session_sources` 四源路径、扫描深度、活跃窗口、默认定时任务、终端命令 |
| `~/.local/share/open-vibers-manager/open_vibers.db` | 扫描目录、LLM、定时任务等运行设置（看板「设置」页修改，无需重启） |

## Linux 可执行文件

```bash
./scripts/build-linux.sh
# 产物：dist/open-vibers-manager-<version>-linux-x86_64.tar.gz
```

解压后 `./open-vibers serve` 即可运行。

## 开发

```bash
pytest
```

- 后端：`src/open_vibers/`（FastAPI + SQLite）
- 前端：`src/open_vibers/web/`（开发时可同步 `web/`）
