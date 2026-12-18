# Git 驱动的增量项目知识库技术实现手册

> 适用于希望把产品文档、源码、API 契约、测试、验收证据和 Git 版本统一检索的研发团队。本手册以物业小程序知识库的已落地实现为参考，但架构可以迁移到 Java、Go、Node.js、Python、前端或多语言仓库。

## 1. 建设目标

这套知识库不是“把文档丢进向量库”，而是建立一个能够回答交付问题的工程索引：

1. 某项功能是已完成、部分完成、未开发、阻塞还是后续阶段？
2. 功能在哪个 commit 和分支完成？
3. 该 commit 修改了哪些文件？
4. 功能受哪些需求约束，由哪些测试和验收凭证证明？
5. 前端请求、后端路由和 OpenAPI 是否能建立对应关系？
6. 仓库更新后，如何只处理变化内容并保留同步历史？

首版应优先保证“事实准确、可以重建、可追溯”，再考虑 Embedding、RAG、图数据库和大模型问答。

## 2. 核心技术决策

### 2.1 Git 是事实源

事实源包括：

- 产品需求和技术设计文档。
- 源码、配置和数据库迁移。
- OpenAPI、AsyncAPI、GraphQL Schema 等接口契约。
- 单元测试、集成测试和 UI 自动化测试。
- 验收记录、截图和发布说明。
- Git commit、branch 和变更文件。

SQLite、全文索引、图节点和状态报告都属于派生产物，可以删除并从 Git 重建。知识库不得反向自动修改事实源。

### 2.2 功能状态必须显式治理

仅靠源码分析无法准确判断“是否完成”。因此需要一个受代码评审保护的功能目录：

- `done`：实现、测试和验收已达到完成标准。
- `partial`：存在部分实现或设计，但纵向闭环未完成。
- `planned`：需求已明确，尚未实现。
- `blocked`：存在明确且可验证的阻塞条件。
- `deferred`：主动放到后续阶段。

### 2.3 首版使用 SQLite

选择 SQLite 的原因：

- Python 标准库直接支持，部署成本低。
- 支持事务、索引、JSON 字符串字段和 FTS5。
- 单文件便于备份、删除和重建。
- 足够支撑单仓库、数千文件和数万关系的本地检索。

当需求变成多人共享、远程鉴权、百万级文本块或高并发查询时，再迁移到 PostgreSQL/pgvector 或专用图数据库。

## 3. 总体架构

```mermaid
flowchart LR
    Git["Git tracked files / commits / branches"] --> Sync["增量同步器"]
    Catalog["功能状态 Catalog"] --> Sync
    Sync --> Sources["sources + chunks + FTS5"]
    Sync --> Versions["commits + branches + commit_files"]
    Sync --> Entities["requirements / APIs / tests / tables / pages"]
    Sources --> Graph["graph_nodes + graph_edges"]
    Versions --> Graph
    Entities --> Graph
    Catalog --> Graph
    Sources --> Query["CLI / HTTP API"]
    Graph --> Query
    Versions --> Query
    Query --> Web["本地 Web UI"]
    Sync --> Report["状态报告与同步历史"]
```

同步过程在一个数据库事务中完成。任一阶段失败时记录失败原因，不提交半成品索引。

## 4. 推荐目录结构

```text
knowledge_base/
├── __init__.py
├── store.py                       # Schema、同步、图构建和查询
├── cli.py                         # 命令行入口
├── server.py                      # HTTP API 和 UTF-8 静态服务
├── catalog/
│   └── features.json              # 功能状态事实目录
├── web/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── tests/
│   └── test_store.py
├── artifacts/
│   └── .gitignore                 # knowledge.db 不进入 Git
├── reports/
│   └── CURRENT_STATUS.md          # 可提交的状态快照
├── start.sh
├── update.sh
└── verify.sh
```

如果目标仓库不是 Python 项目，也可以把 `knowledge_base/` 作为独立工具目录运行，不影响业务技术栈。

## 5. SQLite 数据模型

### 5.1 元数据与同步历史

| 表 | 作用 | 关键字段 |
|---|---|---|
| `metadata` | 保存最新索引版本 | schema version、HEAD、branch、manifest hash |
| `sync_runs` | 保存每次同步结果 | sync ID、时间、状态、HEAD、统计、错误 |
| `change_events` | 保存增量事件 | entity kind、entity ID、added/changed/deleted |

`sync_id` 推荐使用：

```text
<HEAD 前 12 位>-<UTC 时间到微秒>
```

微秒可以避免同一秒内连续同步发生主键冲突。

### 5.2 文本与全文检索

| 表 | 作用 |
|---|---|
| `sources` | 一个 Git tracked 文本文件对应一条记录 |
| `chunks` | 文件切分后的文本块和行号 |
| `chunks_fts` | FTS5 全文索引 |
| `source_entities` | 从文件中抽取的需求、接口、测试、表和页面 |

`sources` 至少保存：

- 仓库相对路径。
- 文件类型和语言。
- 文档标题。
- SHA-256 内容哈希。
- 最近变更 commit。
- active/deleted 状态。

### 5.3 功能目录

`features` 保存 catalog 的规范化结果。数组字段可在首版用 JSON 字符串保存：

- requirements
- source paths
- test paths
- evidence paths
- dependencies
- risks

如果迁移 PostgreSQL，可改为 JSONB 或拆成关联表。

### 5.4 Git 版本

| 表 | 作用 |
|---|---|
| `commits` | commit SHA、父提交、时间和说明 |
| `branches` | 本地/远端分支当前指向 |
| `commit_files` | 每个提交涉及的文件和 A/M/D/R/C 类型 |

### 5.5 关系图

`graph_nodes` 和 `graph_edges` 使用稳定字符串 ID，而不是自增 ID。例如：

```text
feature:AUTH-SCOPE-LIFECYCLE
commit:7262db6341d18de686661b2a093c28f45189e100
source:backend/app/api/v1/auth.py
requirement:FR-AUTH-004
test:backend/tests/test_session_scope_api.py:test_session_scope_refresh_membership_and_logout_lifecycle
endpoint:POST /api/v1/auth/wechat/login
```

稳定 ID 的价值是：同步顺序改变后，节点身份和历史关系不会漂移。

## 6. 增量同步实现

### 6.1 第一步：获取文件清单

使用 NUL 分隔避免空格和中文路径问题：

```bash
git ls-files -z
```

只索引 Git tracked 文件有三个好处：

- 不摄取构建产物和临时文件。
- 新文件是否进入知识库由 Git 暂存/提交行为控制。
- 删除和重命名可以与版本历史对应。

### 6.2 第二步：安全过滤

建议默认忽略：

```text
.git/
node_modules/
dist/
unpackage/
.venv/
artifacts/
backups/
.env 和 .env.*
*.pem / *.key / *.p12 / *.pfx
超出单文件大小上限的文件
```

生成报告不能再次作为同步输入，否则会形成：

```text
同步 → 报告变化 → 下次检测到报告变化 → 报告再次变化
```

因此当前方案显式排除 `knowledge_base/reports/`。

### 6.3 第三步：编码与哈希

推荐读取顺序：

1. `utf-8-sig`
2. `gb18030`
3. 无法解码则跳过并计数

文件内容使用 SHA-256：

```python
digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
```

若路径、内容哈希和 active 状态均未变化，直接记为 `unchanged`，不重新分块和抽取实体。

### 6.4 第四步：文本分块

当前实现按行分块：

- 每块最多 90 行。
- 相邻块重叠 12 行。
- 记录 start line、end line 和最近 Markdown heading。
- chunk ID 使用 `chunk:<path>:<index>`。

这种方式比固定字符数更适合代码和 Markdown，也便于后续跳转到文件行号。

可迁移项目应根据内容调整：

- 代码：优先按类、函数或 AST 节点切分。
- Markdown：优先按标题层级切分。
- OpenAPI：优先按 endpoint 切分。
- 超长日志或生成文件：不要进入知识库。

### 6.5 第五步：删除处理

不再出现在当前清单中的 source：

- 标记为 deleted。
- 删除对应 chunks、FTS 和 source entities。
- 记录 deleted change event。

图节点和图关系使用软删除，保留 `first_seen_sync`、`last_changed_sync` 和 `deleted_at`，方便审计变化。

### 6.6 第六步：计算 manifest

将 active source 的路径和内容哈希排序后组合，再加上 catalog 哈希，生成整体 manifest hash：

```text
SHA256(path1\0hash1\npath2\0hash2\n...\ncatalog\0catalog_hash)
```

manifest 用于快速判断两次同步的事实输入是否一致。

## 7. 实体抽取

首版使用确定性规则，避免让大模型决定事实关系。

### 7.1 推荐抽取对象

| 实体 | 示例来源 | 抽取方式 |
|---|---|---|
| requirement | `FR-AUTH-004` | 规范化编号正则 |
| acceptance | `AC-AUTH-007` | 规范化编号正则 |
| API endpoint | OpenAPI paths | JSON 解析 |
| backend route | FastAPI/Flask 等路由 | 框架规则或 AST |
| client API | request client 配置 | path + method 规则 |
| page | uni-app `pages.json` | JSON 解析 |
| database table | ORM、migration、数据模型文档 | AST/正则/结构化解析 |
| test | `test_*`、`test()`、`it()` | 语言测试规则 |

### 7.2 为什么先用规则

- 结果可重复。
- 可以写单元测试。
- 不依赖模型和网络。
- 不会把模型猜测写成事实。
- 调试时能追溯到具体规则。

大模型适合在第二阶段生成摘要、同义词和问答解释，但这些结果必须标记为 derived/AI-generated，不能覆盖确定性实体。

## 8. Git 版本索引

### 8.1 commit 元数据

可使用不可见分隔符，避免提交说明中的空格影响解析：

```bash
git log --all --pretty=format:%H%x1f%P%x1f%aI%x1f%s%x1e
```

### 8.2 变更文件

必须使用 `-z`：

```bash
git diff-tree --root --no-commit-id --name-status -r -z <commit>
```

不要依赖 Git 默认引号输出，否则中文文件名可能保存成八进制转义文本。Rename/Copy 会返回旧路径和新路径，索引提交结果树时应保存新路径。

### 8.3 branch

同时读取本地和 origin 远端分支：

```bash
git for-each-ref \
  --format='%(refname)%09%(objectname)' \
  refs/heads refs/remotes/origin
```

分支是可移动指针；commit 才是稳定版本。因此功能完成版本必须保存完整 commit SHA，branch 只提供上下文。

## 9. 功能 Catalog 设计

建议格式：

```json
{
  "id": "FEATURE-STABLE-ID",
  "title": "功能名称",
  "area": "业务领域",
  "status": "planned",
  "priority": "P0",
  "summary": "可被检索的范围说明",
  "target_phase": "Phase 1",
  "completion_commit": null,
  "completion_branch": null,
  "requirements": ["FR-XXX-001"],
  "source_paths": ["docs/requirement.md"],
  "test_paths": [],
  "evidence_paths": [],
  "depends_on": [],
  "risks": []
}
```

治理规则：

1. ID 发布后不更换、不复用。
2. `done` 必须填写完整 40 位 completion commit。
3. source/test/evidence 路径必须是仓库相对路径。
4. 页面壳、接口定义或领域契约不等于完整功能，应使用 `partial`。
5. catalog 修改必须经过代码评审。

## 10. 关系图构建

### 10.1 推荐核心关系

| 起点 | 关系 | 终点 |
|---|---|---|
| repository | `contains` | source |
| repository | `tracks` | feature |
| repository | `has_version` | commit |
| source | `declares` | requirement/API/test/table/page |
| feature | `implemented_in` | commit |
| commit | `changes` | source |
| feature | `governed_by` | requirement/acceptance |
| requirement | `tested_by` | test |
| feature | `verified_by` | test |
| feature | `accepted_by` | evidence source |
| feature | `depends_on` | feature |
| client_api | `calls_api` | api_endpoint |
| branch | `points_to` | commit |

### 10.2 边 ID

边 ID 可以由三元组生成：

```text
edge:<SHA256(source_id + NUL + edge_type + NUL + target_id) 前 24 位>
```

同一关系重复构建时仍得到同一 ID，便于识别 added/changed/deleted。

### 10.3 图完整性

至少检查：

- 不存在指向已删除/不存在节点的 active orphan edge。
- 存在 `implemented_in`。
- 存在 `tested_by`。
- 存在 `calls_api`。
- 功能依赖引用的 feature ID 都存在。

不同项目可把“必须存在的核心关系”做成配置。

## 11. 检索策略

当前检索按以下顺序合并：

1. 功能 ID、名称和摘要的 LIKE 查询。
2. 图节点 FTS5。
3. 文本块 FTS5。
4. FTS 无结果时使用内容 LIKE 兜底。
5. 按稳定 item ID 去重并截断 limit。

FTS5 使用：

```sql
tokenize='unicode61 remove_diacritics 2'
```

需要注意：SQLite 默认 tokenizer 对中文分词能力有限。当前项目通过精确短语和 LIKE 兜底满足首版需求。若出现大量自然语言中文查询，可演进为：

- 应用层结巴分词后写入额外 token 字段。
- PostgreSQL + zhparser。
- OpenSearch/Elasticsearch 中文 analyzer。
- Embedding 召回 + 关键词召回的混合检索。

## 12. CLI 和 HTTP API

### 12.1 CLI 最小集合

```text
sync       增量同步
status     查看规模和状态
search     联合检索
features   按状态/领域过滤功能
feature    查看功能版本与关系
commits    查看提交列表
commit     查看提交文件与关联功能
node       查看任意节点一跳关系
history    查看同步历史
check      完整性检查
serve      启动本地服务
```

### 12.2 HTTP API

| API | 用途 |
|---|---|
| `GET /api/health` | 存活检查 |
| `GET /api/status` | 指标、状态、领域和节点类型 |
| `GET /api/search?q=` | 联合检索 |
| `GET /api/features` | 功能列表和过滤 |
| `GET /api/feature?id=` | 功能详情和关系 |
| `GET /api/commits` | commit 列表 |
| `GET /api/commit?sha=` | commit 详情 |
| `GET /api/node?id=` | 图节点详情 |
| `GET /api/history` | 同步历史 |
| `GET /api/changes` | 指定同步的变化事件 |

所有 JSON 和文本响应必须显式返回 UTF-8：

```http
Content-Type: application/json; charset=utf-8
Content-Type: text/html; charset=utf-8
```

本地首版只监听 `127.0.0.1`。若改为团队共享服务，必须增加认证、授权、TLS、访问日志、限流和数据分级。

## 13. Web UI 实现

首版不需要前端框架，原生 HTML/CSS/JavaScript 即可完成：

- 状态指标卡。
- 功能进度看板。
- 状态和领域筛选。
- 全文搜索。
- commit 历史和变更文件。
- 同步历史。
- 功能详情和一跳 SVG 关系图。

关系图建议只显示一跳邻居，并限制单侧节点数量。当前节点置中、入边置左、出边置右；大图在移动端放进独立横向滚动容器，避免整个页面横向溢出。

不要在首版直接把全部节点绘制成“毛线团”。全局图适合分析工具，不适合作为日常检索入口。

## 14. 启动、更新和备份

### 14.1 start.sh

职责：

1. 每次启动前增量同步，避免已有本地数据库静默落后。
2. 同步使用临时报表，不覆盖版本化状态报告。
3. 启动前执行完整性检查。
4. 默认监听本地地址。

### 14.2 update.sh

职责：

1. 备份已有数据库。
2. 默认保留最近 10 份。
3. 执行 sync。
4. 执行 check。
5. 更新可提交的状态报告。
6. 执行 freshness，检查内容 manifest、catalog 评审和追溯缺口基线。

### 14.3 verify.sh

验证脚本不应修改 Git 工作区。Quick 首先比较当前受版本控制内容与状态报告 manifest；全量验证需要同步 SQLite 时，应把报告写入临时文件：

```bash
VERIFY_REPORT="${TMPDIR:-/tmp}/knowledge-verify-$$.md"
python3 -m knowledge_base.cli sync --report "$VERIFY_REPORT"
rm -f "$VERIFY_REPORT"
```

正式刷新 `CURRENT_STATUS.md` 只能由 `update.sh` 完成。不能用报告中的 HEAD 判断新鲜度，因为提交报告本身和合并提交都会产生新 HEAD；内容 manifest 排除报告目录，不存在自引用循环。

## 15. 自动化测试与验收

最低测试集：

1. 临时 SQLite 可以完成首次同步。
2. done、partial 和 planned 数量均符合预期。
3. 第二次同步 source/feature 的 added 和 changed 为 0。
4. 中文关键词能检索到功能或文本。
5. 已完成功能能解析 completion commit。
6. planned 功能可以筛选。
7. 中文 Git 文件名不会变成引号或八进制转义。
8. `implemented_in`、`tested_by`、`calls_api` 和 `changes` 均存在。
9. 数据库完整性检查通过。
10. HTTP health、status、feature、planned 和 search API 返回正确结果。
11. 修改受版本控制源码后陈旧报告会失败，重新同步后通过。
12. 产品路径变化必须伴随功能目录修改或路径完全匹配的结构化 review。
13. 存量追溯缺口可以减少，但新 done 功能不得新增缺 commit、测试或凭证。

UI 验收至少覆盖：

- 桌面总览。
- 未开发筛选。
- 功能版本详情和 SVG 关系图。
- 中文搜索。
- 手机端首屏无横向溢出。
- 手机端关系图容器可横向滚动。
- 控制台无 error/warning。

## 16. 从空仓库落地的实施步骤

### 阶段 A：建立事实源

1. 确定需求编号、验收编号和文档命名规范。
2. 确保 API 契约、测试和验收证据进入 Git。
3. 明确哪些目录和文件禁止摄取。
4. 创建首版 `features.json`，同时录入已完成和未开发能力。

### 阶段 B：实现增量索引

1. 建立 SQLite schema。
2. 实现 tracked files、编码、安全过滤和 SHA-256。
3. 实现 chunk 和 FTS5。
4. 实现 catalog 同步。
5. 实现 Git commit/branch/change file 同步。
6. 实现 source entity 抽取。

### 阶段 C：构建关系

1. 先定义稳定 node ID。
2. 建立 feature、commit、source、requirement、test 和 API 关系。
3. 实现边的稳定 ID和软删除。
4. 增加 orphan 和核心关系检查。

### 阶段 D：提供查询入口

1. 先完成 CLI，便于验证数据。
2. 再提供只读 HTTP API。
3. 最后实现 Web UI。
4. 对桌面和手机端做真实截图验收。

### 阶段 E：接入研发流程

1. 把 quick 验证接入 commit hook。
2. 把 full 验证接入 push hook 或 CI。
3. 功能验收完成后更新 catalog 和状态报告。
4. SQLite 数据库、备份和运行日志加入 `.gitignore`。

## 17. 不同技术栈如何适配

| 当前规则 | 其他技术栈替换方式 |
|---|---|
| FastAPI `@router.get/post` | Spring Mapping、Gin/Echo 路由、Express/Nest 装饰器 |
| uni-app `pages.json` | React Router、Vue Router、Next.js routes、Android/iOS 页面清单 |
| Python `def test_*` | JUnit `@Test`、Go `TestXxx`、Vitest/Jest `test/it` |
| SQLAlchemy `__tablename__` | JPA `@Table`、GORM model、Prisma schema、DDL migration |
| OpenAPI JSON | YAML OpenAPI、AsyncAPI、GraphQL schema |

建议为每种语言创建独立 extractor，并给每个 extractor 写固定样例测试。不要把所有语言堆进一个复杂正则。

## 18. 团队共享和第二阶段演进

### 18.1 何时继续使用本地 SQLite

- 单仓库或少量仓库。
- 主要供开发者本机查询。
- 更新由人工或 CI 触发。
- 关系和文本规模在数万级。

### 18.2 何时迁移共享服务

- 多人需要同一 URL。
- 需要账号权限和审计。
- 需要跨仓库检索。
- 需要 webhook 实时同步。
- 需要模型问答和语义召回。

推荐演进顺序：

1. 将 SQLite schema 迁移到 PostgreSQL。
2. 增加仓库、组织和访问权限字段。
3. 用队列处理 Gitee/GitHub webhook。
4. 增加对象存储保存构建凭证。
5. 增加 pgvector 和关键词混合检索。
6. 需要复杂全局图分析时再引入 Neo4j/JanusGraph。
7. 最后接入 RAG/Agent，只允许读取经过权限过滤的检索结果。

不要让向量库成为新的事实源；Embedding 必须可以从 source/chunk 重建。

## 19. 常见失败与规避

| 问题 | 原因 | 解决方式 |
|---|---|---|
| 中文文件名乱码 | 使用 Git 默认 quoted path | `diff-tree -z` 并按 UTF-8 解码 |
| 每次同步都有变化 | 把生成报告作为输入 | 排除 reports，验证使用临时报告 |
| 图关系不显示 | catalog 路径与仓库路径不一致 | 完整性检查 + 路径测试 |
| 功能全部显示完成 | 仅按“有文件”推断状态 | 人工评审 catalog，partial/planned 显式治理 |
| 搜索不到中文 | tokenizer 不适合自然分词 | LIKE 兜底或增加中文分词/混合检索 |
| 全局图不可读 | 一次绘制全部节点 | 默认一跳关系图，按类型筛选 |
| push 后工作区变脏 | full verify 重写报告 | 验证报告写临时文件 |
| SQLite 被提交 | `.gitignore` 不完整 | 忽略 db、wal、shm 和 backups |
| 知识库泄露密钥 | 未做文件过滤和扫描 | 默认拒绝敏感文件，CI 增加密钥扫描 |

## 20. 上线验收清单

- [ ] Git 是唯一事实源，派生索引可删除重建。
- [ ] 敏感文件和生成目录默认排除。
- [ ] 首次同步和连续第二次同步测试通过。
- [ ] catalog 同时覆盖已完成、部分完成和未开发内容。
- [ ] done 功能具有准确 completion commit。
- [ ] 中文路径、中文内容和 UTF-8 HTTP 响应正常。
- [ ] commit、branch 和 changed files 可查询。
- [ ] requirement、test、API 和 feature 核心关系存在。
- [ ] 不存在 active orphan edge。
- [ ] Web 桌面和手机端完成截图验收。
- [ ] 数据库、备份和日志不进入 Git。
- [ ] quick/full 验证不会修改工作区。
- [ ] 团队知道何时运行 update，何时只运行 verify。
- [ ] 共享部署前完成认证、授权、TLS 和数据安全评审。

## 21. 当前参考实现文件映射

- Schema、增量同步、实体抽取、图和查询：`knowledge_base/store.py`
- CLI：`knowledge_base/cli.py`
- HTTP API 和 UTF-8 静态服务：`knowledge_base/server.py`
- 功能状态目录：`knowledge_base/catalog/features.json`
- Web UI：`knowledge_base/web/`
- 自动化测试：`knowledge_base/tests/test_store.py`
- 启动与更新：`knowledge_base/start.sh`、`knowledge_base/update.sh`
- 验证门禁：`knowledge_base/verify.sh`
- 日常操作说明：`knowledge_base/KNOWLEDGE_BASE_MANUAL.md`
- 当前状态快照：`knowledge_base/reports/CURRENT_STATUS.md`

这套实现的关键不是 SQLite 或 SVG，而是把“功能状态、Git 版本、需求、实现、测试和验收”放进同一条可重复验证的追溯链中。
