# 物业小程序知识库使用维护手册

## 1. 这套知识库解决什么问题

团队可以用它回答四类问题：

1. 某个功能已经完成、部分完成，还是尚未开发？
2. 已完成功能在哪个 Git commit 和分支交付？
3. 该功能修改了哪些源码，由哪些测试和验收凭证证明？
4. 某个需求、接口、数据表、页面或关键词与哪些项目资产相关？

知识库不会替代 Git，也不会把检索结果反向写回业务代码。它是可重建的本地派生索引。

## 2. 数据来源与关系

同步器读取 `git ls-files` 返回的受版本控制文本文件，并额外读取 Git 全分支提交历史和 `knowledge_base/catalog/features.json`。

主要关系包括：

| 关系 | 含义 |
|---|---|
| `feature → implemented_in → commit` | 功能在哪个提交完成 |
| `commit → changes → source` | 提交修改哪些当前仍存在的文件 |
| `feature → governed_by → requirement` | 功能受哪些需求或验收项约束 |
| `requirement → tested_by → test` | 需求由哪些测试覆盖 |
| `feature → accepted_by → evidence` | 功能对应哪个 Harness 验收凭证 |
| `client_api → calls_api → api_endpoint` | 前端请求与 OpenAPI 接口的对应关系 |
| `feature → depends_on → feature` | 功能之间的依赖关系 |

## 3. 首次启动

在仓库根目录执行：

```bash
./knowledge_base/update.sh
./knowledge_base/start.sh
```

看到 `Property Knowledge Base: http://127.0.0.1:4190/` 后，打开 [http://127.0.0.1:4190/](http://127.0.0.1:4190/)。服务默认只监听本机，不向局域网或公网暴露。

如 4190 端口已占用：

```bash
KB_PORT=4290 ./knowledge_base/start.sh
```

## 4. 页面如何使用

### 功能进度

状态筛选含义：

- `done`：已有实现、完成 commit，通常有测试和验收凭证。
- `partial`：已存在设计或部分实现，但尚未达到完整验收标准。
- `planned`：需求已经进入知识库，但尚未实现。
- `blocked`：存在明确阻塞条件。
- `deferred`：已决定放入后续阶段。

点击功能卡可以查看完成 commit、分支、实现文件、测试、凭证、依赖和一跳关系图。关系图左侧是指向当前功能的入边，右侧是当前功能指向其他节点的出边；点击邻居节点可查看关系明细。

### 全文检索

可搜索中文关键词、需求编号、接口、表名、文件内容或功能摘要，例如：

```text
微信登录
FR-AUTH-004
/api/v1/auth/session/scopes
tenant_members
幂等
```

每条文本结果会显示来源文件及其最近变更 commit；结构化结果可以继续查看关系。

### 版本历史

按 SHA 或提交说明筛选。点击提交可查看：

- 完整 commit SHA 和提交时间。
- 当前指向该提交的本地/远端分支。
- 在该提交中标记完成的功能。
- 该提交修改的文件和变更类型。

历史提交中的文件名按提交发生时的名称保存，因此后续重命名不会篡改历史。

### 同步记录

显示每次增量同步的 HEAD、分支、成功状态和 added/changed/deleted 数量。没有内容变化时，图节点和关系不会重复写入 change event。

## 5. 每次开发后如何更新

提交前先按任务范围暂存新增文件；同步器只读取 Git 已跟踪或已暂存的文本文件，不索引未跟踪临时文件。业务源码、OpenAPI、编号需求、测试或验收凭证变化时，先评审 `catalog/features.json`：

- 功能状态、摘要、路径、测试、凭证或风险发生变化：直接更新对应功能条目。
- 只是内部重构且功能语义和路径不变：运行 `python -m knowledge_base.cli review --reason "<原因>"`，记录受影响路径和原因。

然后执行：

```bash
./knowledge_base/update.sh
```

脚本会：

1. 备份现有 SQLite 数据库。
2. 按文件哈希增量同步源码和文档。
3. 同步所有可见 Git 分支和 commit 变更文件。
4. 重建当前关系视图并保留增量事件。
5. 运行完整性检查。
6. 更新 `knowledge_base/reports/CURRENT_STATUS.md`。
7. 校验报告内容 manifest、catalog 评审和追溯缺口基线。

再次暂存 catalog/review 和状态报告后运行 `./scripts/verify.sh --quick`，通过后再提交。Quick 与 Full 都不会替代正式刷新：它们会拒绝陈旧报告，但不会改写工作区。

## 6. 新功能如何进入知识库

编辑 `knowledge_base/catalog/features.json`，为功能提供稳定 ID。不要复用或修改已经公开使用的 ID。

未开发时至少填写：

```json
{
  "id": "BUILDING-ROOMS",
  "title": "楼栋、单元、户号批量生成纵向切片",
  "area": "楼栋户号",
  "status": "planned",
  "priority": "P0",
  "summary": "实现楼栋创建、单元与户号批量生成。",
  "target_phase": "阶段 1",
  "completion_commit": null,
  "completion_branch": null,
  "requirements": ["FR-BLD-001"],
  "source_paths": ["01-产品需求文档.md"],
  "test_paths": [],
  "evidence_paths": [],
  "depends_on": ["WORKSPACE-PERSISTENCE-API"],
  "risks": []
}
```

完成后将状态改为 `done`，并填写准确的 40 位 `completion_commit`、分支、实现文件、测试和验收凭证。若实现与 catalog 将在同一个尚未产生 SHA 的提交中交付，先保持 `partial`；下一次治理提交用已经存在的实现 SHA 改为 `done`，不得伪造或猜测当前提交 SHA。`quality-baseline.json` 只豁免已有历史缺口，新功能不得新增缺 commit、测试或凭证。

## 7. 推荐的团队维护流程

1. 需求进入版本计划时，新增或更新 planned 功能。
2. 开发工作树中同步代码、OpenAPI、测试、编号文档和对应 catalog 条目；无语义变化时生成结构化 review。
3. 验收完成后生成 Harness 凭证，并将新增文件按任务范围暂存。
4. 提交前执行 `./knowledge_base/update.sh`，重新暂存状态报告，再执行 `./scripts/verify.sh --quick`。
5. 新功能先以 `partial` 与实现同批交付；后续用已存在的实现 SHA 更新为 `done`。
6. CI/MR 再执行完整门禁；任何陈旧报告、缺失评审或新增追溯缺口都会失败。

## 8. CLI 参考

```bash
# 当前规模和状态
python3 -m knowledge_base.cli status

# 全文和结构化联合搜索
python3 -m knowledge_base.cli search '微信登录'

# 只看未开发项
python3 -m knowledge_base.cli features --status planned

# 查看功能及一跳关系
python3 -m knowledge_base.cli feature AUTH-SCOPE-LIFECYCLE

# 查看提交、文件和关联功能
python3 -m knowledge_base.cli commit 7262db6

# 查看任意图节点
python3 -m knowledge_base.cli node 'requirement:FR-AUTH-004'

# 查看同步历史
python3 -m knowledge_base.cli history

# 数据完整性检查
python3 -m knowledge_base.cli check

# 检查版本化报告和 catalog 是否覆盖当前变更
python3 -m knowledge_base.cli freshness

# 仅在产品变更确认不影响功能语义和路径时使用
python3 -m knowledge_base.cli review --reason '内部重构，不改变功能状态和追溯路径'
```

## 9. 备份、重建和回滚

SQLite 位于 `knowledge_base/artifacts/knowledge.db`，不提交 Git。`update.sh` 默认在 `knowledge_base/backups/` 保留最近 10 份更新前备份。

彻底重建：

```bash
rm knowledge_base/artifacts/knowledge.db
./knowledge_base/update.sh
```

回滚知识库目录的代码或 catalog 时，使用普通 Git revert/新提交完成；不要改写共享历史。然后删除本地数据库并重建。

## 10. 故障排查

- 页面打不开：确认终端中的服务仍在运行，执行 `curl http://127.0.0.1:4190/api/health`。
- 中文乱码：必须使用 `knowledge_base/start.sh`；服务明确返回 `charset=utf-8`。
- 搜不到刚新增的文件：索引只读取 Git 已跟踪或已暂存文件。先按任务范围 `git add <file>`，再执行 `update.sh`。
- `status report manifest is stale`：工作树的可索引内容晚于版本化报告，执行 `update.sh` 并重新暂存报告。
- `product changes are missing catalog review`：更新 `features.json`；若确认无语义变化，使用 `cli review --reason` 留下结构化结论后重新同步。
- `catalog traceability quality regressed`：新 done 功能缺 completion commit、测试或凭证；补齐缺口，不得扩大 `quality-baseline.json` 来绕过门禁。
- 功能没有 commit：检查 catalog 中 `completion_commit` 是否为准确完整 SHA。
- 关系为空：检查 catalog 的 source/test/evidence 路径是否与仓库相对路径完全一致。
- 检查失败：运行 `python3 -m knowledge_base.cli check` 查看 orphan 或缺失核心关系。

## 11. 安全边界

- `.env`、密钥、私钥和数据库密码不会进入索引。
- 不在 catalog、报告、截图或测试数据中写入真实个人信息。
- Web 默认只绑定 `127.0.0.1`；如需团队共享，应先经过鉴权、网络和数据安全评审。
- 本知识库不执行自动合并、生产部署、数据库迁移或外部通知。
