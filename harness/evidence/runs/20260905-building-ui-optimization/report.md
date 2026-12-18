---
id: building-ui-p0-verification
title: 楼栋 UI P0 验证记录
type: verification
status: active
owner: property-parking-team
canonical_for: building-ui-p0-verification
created_at: 2026-09-05
updated_at: 2026-09-05
---

# 楼栋 UI P0 验证记录

## 范围与事实
- verified：本轮仅优化当前小区楼栋搜索与操作入口、新建/名称编辑四步向导、删除确认和相关状态反馈；不扩展户号详情、批量操作、后端或数据库。
- verified：编辑仅发送 `PATCH /api/v1/buildings/{id}` 的 `name/version`；创建保留原有 `POST /api/v1/buildings/actions/preview` 与 `POST /api/v1/buildings` 契约，使用已确认预览的指纹。
- verified：删除使用现有 `DELETE /api/v1/buildings/{id}` 与版本号；说明结构数据不可恢复，未虚构数量，后端仍为权限和关联数据限制的权威。
- verified：楼栋新增不再隐式创建或切换小区；小区管理、切换和首次初始化原有入口保留。
- verified：成功后由用户点击返回列表，按服务端返回的楼栋 ID 定位；可点击查看全部恢复全列表。
- 测试基础：分支 `codex/room-compact-classification-20260904`，实施期间其他任务提交了 `10a31a5`；本轮没有修改该提交的验证脚本。
- 配置方案：[building-ui-optimization-plan.md](../../../../docs/plans/building-ui-optimization-plan.md)。

## 已执行验证

命令从仓库根目录执行。Windows H5 测试临时在 PATH 前置 `C:\Program Files\Git\usr\bin`，仅为现有启动命令提供 `env`，不修改项目配置。

| 验证 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `pnpm --dir frontend type-check` | passed，退出 0 |
| 前端单元测试 | `pnpm --dir frontend test` | passed，65 文件、226 项；含新增 10 项向导测试 |
| 楼栋 H5 回归 | `pnpm --dir frontend exec playwright test e2e/building-p0-evidence.spec.ts e2e/building-slice-evidence.spec.ts e2e/building-lifecycle-room-evidence.spec.ts` | passed，5 项，18.4 秒 |
| H5 构建 | `pnpm --dir frontend build:h5` | passed，退出 0 |
| 微信小程序构建 | `pnpm --dir frontend build:mp-weixin` | passed，退出 0；主包 1,459,592 bytes |
| 差异空白检查 | `git diff --check` | passed |
| 仓库快速门禁 | `bash ./scripts/verify.sh --quick` | passed，退出 0；包含真实 E2E 边界、运行韧性、知识库 10 项测试与敏感信息检查 |
| 仓库完整门禁 | `bash ./scripts/verify.sh --full` | failed，后端 342 passed / 74 skipped / 2 failed，未进入该脚本的后续前端段；本轮已独立执行前端验证 |
| 知识库完整验证 | `bash ./knowledge_base/verify.sh --full` | passed，退出 0；10 项测试、索引检查及本地 HTTP smoke |
| 知识库同步与检查 | `python -m knowledge_base.cli sync --report <本地临时路径>` / `python -m knowledge_base.cli check` | passed，均退出 0；作为 Windows update.sh 的等效执行，不等于完整门禁通过 |
| 微信开发者工具/实机 | 未运行 | not verified；仅有编译结果，无端内截图、键盘/安全区/原生返回验证 |
| 真实 API / 数据库联调 | 未运行 | not verified；H5 使用本地模拟 API，不冒充真实链路 |

构建将 `VITE_API_BASE_URL` 临时设为 `https://example.invalid/api/v1`，仅验证打包，不访问真实服务，不可直接作为联调或发布产物。未部署、未上传、未推送。

## 覆盖点
- 四步前进、上一步、按步骤校验、特殊规则预览、旧预览失效、显式确认保存与成功反馈。
- 预览失败/保存失败保留输入；重复保存防护；作用域变化和服务端 403 拒绝写入。
- 编辑生成规则只读，不触发预览生成或创建；继续填写不丢弃未保存草稿。
- 楼栋名称搜索及无结果清空；更多菜单、取消删除不发请求、确认删除携带版本与幂等键。
- 楼栋/户号加载失败可重试、列表为空及无权限；320/375/390 宽向导基础页、户号 320 和横屏回归。

## 截图索引
全部截图位于本目录 `ui-h5/`，使用明显虚构验收数据；截图不是微信端证据。
- [楼栋默认](ui-h5/p0-list-ready-390.png)、[搜索无结果](ui-h5/p0-search-empty-390.png)、[空列表](ui-h5/p0-list-empty-390.png)。
- [删除确认](ui-h5/p0-delete-confirm-390.png)、[列表异常](ui-h5/p0-list-error-390.png)、[无权限](ui-h5/p0-list-no-permission-390.png)。
- [向导 320](ui-h5/p0-wizard-basic-320.png)、[375](ui-h5/p0-wizard-basic-375.png)、[390](ui-h5/p0-wizard-basic-390.png)、[就地校验](ui-h5/p0-wizard-validation-390.png)。
- [生成规则](ui-h5/01-compact-building-form-mobile-390.png)、[结构预览](ui-h5/02-structure-preview-mobile-390.png)、[保存成功](ui-h5/02-compact-building-saved-mobile-390.png)。
- 名称编辑、户号既有功能及无权限回归截图同存 `ui-h5/`，共 20 张。

## 失败与修正记录
- 类型检查首次发现 aria-current 不允许 undefined，改为 false 后通过。
- H5 首轮测试选择器同时命中步骤名和按钮，改为限定操作栏；搜索测试改为定位 uni-input 内部 input。
- 编辑回归按实际成功页“返回楼栋列表”再进入详情，避免测试直接跳转绕过页面离开确认；未削弱业务断言。
- 知识库首次检查遇到索引输入变更（changed=3/1、added=1），工作区稳定后完整验证 passed；未修改索引实现。
- 仓库门禁曾被其他任务 `frontend/e2e-real/profile-lightweight.spec.ts` 的模拟请求/存储注入阻塞；该任务调整后，快速门禁 passed。本轮未修改其测试。
- 全仓完整门禁的剩余失败：`test_import_workbook_rejects_unsafe_archive_entries` 对反斜杠 ZIP 路径未抛出预期 `ImportWorkbookValidationError`；`test_preflight_follows_release_env_symlink_and_honors_explicit_path` 遇到 WinError 1314。两项均非本轮修改范围，未修复、未降低断言或跳过。要处理这两项须另行确认范围。
- `knowledge_base/update.sh` 首次因 Windows 的 python3 指向商店别名失败（退出 49），使用已安装的 Python 执行相同 CLI sync/check，不修改脚本或安装运行时。
- 存在依赖 Sass legacy API 等弃用警告，不在本轮调整依赖。

## 剩余边界
- 不自动进入详情导航、状态图例和户号信息分组阶段；扩大范围前须用户确认。
- 微信原生返回不支持以 H5 onBackPress 结果代替验收；新建沿用本地草稿恢复，未宣称跨端离开弹窗已通过。
- 实际主动执行总耗时 unknown（中途多次中断）；仅报告工具可验证的单次测试耗时。
- 全仓验收未通过，不能声明整体交付 passed。列出的单测、H5 和构建结果仅代表本轮实际运行时的工作区；其他任务仍在修改个人中心页面及测试。
