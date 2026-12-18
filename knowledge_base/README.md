# 物业小程序增量项目知识库

本目录提供一个零额外 Python 依赖的本地知识库，把仓库中的产品文档、源码、OpenAPI、测试、Harness 验收凭证和 Git 历史构建为可检索的 SQLite 派生索引。

## 设计原则

- Git 中的代码、文档、契约和验收凭证是唯一事实源。
- `catalog/features.json` 显式记录已完成、部分完成、未开发、阻塞和后续阶段功能。
- SQLite 数据库只保存在本地，可删除、可备份、可从 Git 重建，不提交到仓库。
- 文件按 SHA-256 内容哈希增量更新；删除的文件和关系会标记过期。
- 版本化状态报告以内容 manifest 校验新鲜度；HEAD 只用于追溯，不参与自引用判断。
- 产品实现发生变化时必须同步更新功能目录，或用结构化 review 说明没有语义变化。
- 每个已完成功能可以追溯 completion commit、分支、变更文件、测试和验收凭证。

## 快速开始

```bash
./knowledge_base/update.sh
./knowledge_base/start.sh
```

浏览器打开 [http://127.0.0.1:4190/](http://127.0.0.1:4190/)。

常用命令：

```bash
python3 -m knowledge_base.cli status
python3 -m knowledge_base.cli search '微信登录'
python3 -m knowledge_base.cli features --status planned
python3 -m knowledge_base.cli feature AUTH-SCOPE-LIFECYCLE
python3 -m knowledge_base.cli commit 7262db6
python3 -m knowledge_base.cli history
python3 -m knowledge_base.cli freshness
```

完整操作和维护规则见 [知识库使用维护手册](./KNOWLEDGE_BASE_MANUAL.md)。如果需要在其他仓库从零复刻，阅读 [Git 驱动的增量项目知识库技术实现手册](./TECHNICAL_IMPLEMENTATION_GUIDE.md)。

## 目录

- `catalog/features.json`：人工评审的功能状态目录。
- `catalog/review.json`：产品改动不影响功能状态时的结构化评审结论。
- `catalog/quality-baseline.json`：存量追溯缺口基线，只允许减少、不允许新增。
- `store.py`：增量同步、全文索引、Git 版本和关系图引擎。
- `cli.py`：同步、查询、检查和服务命令。
- `server.py`、`web/`：标准库 HTTP API 和本地 Web UI。
- `tests/`：可重复的增量、关系和检索测试。
- `TECHNICAL_IMPLEMENTATION_GUIDE.md`：面向其他项目的架构、实现和迁移手册。
- `reports/CURRENT_STATUS.md`：每次同步生成的可阅读状态快照。
- `artifacts/`：本地 SQLite 数据库，不进入 Git。
- `backups/`：更新前备份，默认保留最近 10 份，不进入 Git。

## 验证

```bash
./knowledge_base/verify.sh --quick
./knowledge_base/verify.sh --full
```

验证命令不会改写工作区，并会拒绝陈旧的版本化报告、缺少 catalog 评审的产品变更和新增追溯缺口。`start.sh` 使用临时报表刷新本地 SQLite；只有 `update.sh` 会更新受版本控制的 `reports/CURRENT_STATUS.md`。
