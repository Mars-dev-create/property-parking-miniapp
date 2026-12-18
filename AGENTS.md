# Property Parking Miniapp 项目规则

通用开发原则与 planning-with-files 工作流见系统级 `~/.zcode/AGENTS.md`。本文只写本项目特有的事实与约束。

## 1. 项目边界

- 产品：物业楼栋、商铺、车位、缴费、巡检与运营管理微信小程序。
- 前端 `frontend/`：uni-app + Vue 3 + TypeScript + Pinia + SCSS。
- 后端 `backend/`：Python + FastAPI。
- 接口契约：`openapi/openapi.json` 与现有 TypeScript Contract。
- 用户已明确批准进入知识库阶段。`knowledge_base/` 是可删除重建的派生索引。Git 中版本化的需求、契约、源码、测试和验收凭证才是唯一事实源。
- 尚未进入生产数据迁移阶段：数据结构变化直接更新当前规范、模型和开发基线，不要为旧实现新增兼容逻辑或迁移链。任务涉及已有真实数据时，先停止相关写操作并取得明确方案与授权。

## 2. 事实源优先级

冲突时按此顺序处理：

1. 用户当前任务的明确要求。
2. `07-验收标准.md`、`harness/ACCEPTANCE.md` 和当前任务验收包。
3. `01-产品需求文档.md`、`02-角色权限矩阵.md`、`03-业务状态机.md`。
4. `04-前端技术架构.md`、`05-后端接口设计.md`、`06-数据模型.md`。
5. OpenAPI、TypeScript Contract、自动化测试和源码。
6. 标记为 `Ready-For-Dev` 的 Figma Frame。
7. 截图、参考应用、外部网页和 AI 推断。

不能安全消解的冲突写入 `待评审文档.md`，说明来源、影响和采用的决定；不得静默改变业务规则或接口。

## 3. 最小端到端开发顺序

1. 从需求、权限、状态机和 OpenAPI 确定一个可验收切片。
2. 打通最小真实链路：Contract → 后端领域/API → 前端 service/store/page。
3. 补后端 pytest、前端单元测试和必要的权限/状态异常测试。
4. 保存 H5 Playwright UI 截图，以及 API 地址、请求体、状态码和响应体凭证。
5. 更新对应编号文档、任务验收包和知识库 catalog。
6. 跑快速或完整验证，通过后才可声明完成。

不得一次性重写全部页面，也不得把无关重构混入当前切片。

## 4. 架构边界

- 页面不得直接拼 URL、硬编码 Mock 或调用 `wx` 专属 API；统一走 typed service、store 和平台 adapter。
- Mock 只放独立 `mocks/` 或 adapter 层，与真实 API 共用类型；生产构建默认关闭 Mock。
- 后端是 RBAC、租户/小区隔离、金额、套餐权益和业务状态迁移的唯一权威；前端隐藏按钮不能代替鉴权。
- OpenAPI 与 TypeScript Contract 是接口边界，UI 重构不得擅改字段、请求格式、错误码或状态机。
- 金额用整数分或 `Decimal`；客户端提交的 `tenant_id`、`community_id` 不得直接视为可信作用域。
- 外部平台能力通过 adapter 接入，微信、支付、存储、模型服务的细节不要散落在业务代码里。
- 公共 UI 抽成可复用组件，但只在当前存在真实复用时抽取。

## 5. uni-app 开发约束

- 页面至少覆盖适用的 Default、Loading、Empty、Error、NoPermission 和完成状态。
- 同时保持 H5 与微信小程序可构建；禁止依赖仅浏览器可用的 DOM/CSS/API。
- 用 Vue 3 Composition API、`<script setup lang="ts">` 和明确类型，不以 `any` 或关闭检查规避问题。
- 详细设计规则以 `09-Figma设计与uni-app开发规范.md` 为准。

## 6. UI 测试双轨制

- 轨道 A：H5 + Playwright，验证路由、交互、状态、移动视口并留截图凭证。
- 轨道 B：微信小程序构建及开发者工具/自动化，验证路由、授权、条件编译、安全区和真实端行为。
- Playwright 通过不能替代微信小程序端验证；微信小程序构建通过也不能替代 H5 视觉截图。两条轨道无法执行的一条必须标记为未验证并保存阻塞证据。

## 7. 完成门禁

提交前：

```bash
./scripts/verify.sh --quick
git diff --check
```

推送或阶段交付前：

```bash
./scripts/verify.sh --full
./knowledge_base/verify.sh --full
```

- 业务源码、OpenAPI、编号需求、测试或验收凭证变化时，提交前评审 `knowledge_base/catalog/features.json`：有语义变化就更新对应功能，确认只是内部重构时运行 `python -m knowledge_base.cli review --reason "<原因>"` 留下结构化结论。
- 每个含可索引文件变化的提交在暂存后运行 `./knowledge_base/update.sh`，并重新暂存生成的 `knowledge_base/reports/CURRENT_STATUS.md`。`./scripts/verify.sh --quick` 会强制检查报告新鲜度、catalog 评审和历史追溯缺口。
- UI 截图、API 记录和测试输出保存到 `harness/evidence/`，不得含敏感信息。
- 只有实际执行的验收全部通过才能声明完成；失败、跳过和环境阻塞必须明确列出。

## 8. 安全与 Git

- 不提交 API Key、令牌、密码、个人数据、真实账单或生产凭据；测试数据必须明显虚构。
- 开始前运行 `git status --short`，不覆盖、不回退用户或其他任务的未提交修改。
- 远端推送、部署、共享/生产环境变更、真实通知、支付和不可逆操作，需要针对该动作的明确批准。
- 阶段提交保持单一业务结果；禁止 `--no-verify`、强推、改写共享历史，禁止通过降低断言让检查通过。
- 每轮最多创建一个 Git commit，没有变更就不提交。只暂存本轮文件，不得混入用户或其他任务的变更；无法安全分离时停止提交并说明冲突。
- 提交前检查本轮新增文件的类型和 `.gitignore`；发现缓存、构建或临时产物缺少规则时先补忽略规则，但不得为了流程制造无意义的改动。
- 提交前检查 staged diff、跑覆盖主要风险的最小验证，并执行 `git diff --cached --check`。
- Commit Message 用 Conventional Commits：`feat`、`fix`、`refactor`、`docs`、`chore`，格式 `<type>(<scope>): <summary>`。
- 影响发布产物时按语义化版本递增并更新 `CHANGELOG.md`；规则、过程文档和内部记录变更不触发版本发布。
- 提交后用 Markdown 表格列出 Commit 哈希、时间、Message 和变更文件，并说明仍未提交的工作区变更。
- 自动提交不等于自动推送；只有明确要求才 `git push`。用户已明确允许直接推送 `main`（2026-10-06）：任务分支验证通过后可以直接合入并推 `main`，推送即触发 Gitee Go 的发布流水线完成部署；推送前必须让 `./scripts/verify.sh --full` 通过，不许为了过门禁放宽阈值或断言。

## 9. 服务器入口

2026-09-22 用户确认。只使用已验证端口，不扫描、不改安全组。密码、令牌和私钥不得写入本文件或 Git。

- 新服务器 `45.114.127.25`；`wye.ccwu.cc` 及 `www`、`api`、`weixin`、`brand`、`studio`、`ops` 的 A 记录指向它。
- SSH 端口 `6938`，用户 `root`，只接受 password，本机公钥尚未授权；公网 `22`、`80`、`443` 及其他已探测端口均超时，后续只走 `6938`。
- 现有线上仍是 `api.joesix.cloud`、`h5.joesix.cloud`（`119.91.95.151`）。未经明确批准，不得登录、部署或把小程序 API 改到 `api.wye.ccwu.cc`。
