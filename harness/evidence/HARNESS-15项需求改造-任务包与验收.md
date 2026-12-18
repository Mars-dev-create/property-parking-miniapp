# HARNESS-15项需求改造-任务包与验收

日期：2026-12-13
分支：master
基线提交：`a96fb5c7ed6ec37af7476b87e067403b173e70d7`

## 1. 任务范围

用户提出 15 项需求（对应截图 图一至图十五），按四批实施：

| 批次 | 范围 | 需求编号 |
|---|---|---|
| 批次 1 | 纯 UI，零数据风险 | 图二、图三、图四、图十一、图十三、图十四、图十五 |
| 批次 2 | 前后端小改 | 图一、图六、图七、图八、图九、图十 |
| 批次 3 | 数据模型变更 | 图五、图十二、面积计费前置 |
| 批次 4 | 复杂功能 | 公式引擎变量、跨年欠费合并缴纳 |

## 2. 决策记录

用户对 6 个开放问题的选择：

| 问题 | 用户选择 |
|---|---|
| 图五 存量 null 群组处理 | 方案甲：新建时强制带小区，存量保留兼容 |
| 图六 display_name | 用户可自定义 |
| 图十 楼层显示位置 | 网格方块内加小字 |
| 图十二 身份证可见范围 | `building.write` 都能看明文 |
| 公式变量扩展 | 由实现方补充（补 `residents`、`vehicles`） |
| 跨年收款凭证 | 每张账单各传一份 |

## 3. 实施清单

### 批次 1：纯 UI

| 需求 | 改动 | 验收证据 |
|---|---|---|
| 图二/图三 按钮加大 | `RoomQuickSheet` 52→88rpx；`room/index.vue`、`ClassOptionSheet` 加 `min-width/min-height: 88rpx`；齿轮 72→88rpx | 414px 视口实测 48.6px，满足 44px 触控下限 |
| 图四 滚动 | 详情页底部留白 96→180rpx | 注入 2000px 内容后 `scrollTop=1882=maxScroll`，`lastChildBottom=870 ≤ panelBottom=896` |
| 图十一 党员标签 | `tagOptions` 增加 `"党员"` | 数组长度 6→7 |
| 图十三/十四/十五 网格 | 方块 104→128rpx、房号 30→26rpx、状态 21→22rpx、楼层 `nowrap` + 40rpx、列数上限 4→8、每层 `scroll-view scroll-x`、方块内加楼层小字 | 实测：方块 57.4→70.6px，房号 16.56→14.35px，状态 11.59→12.14px，`hasScrollView=true` |
| 图七 保存去向 | 保存后 `redirectTo` 户号详情 `anchor=resident` + 滚动定位 | 测试断言 `anchor=resident` 存在 |

### 批次 2：前后端小改

| 需求 | 改动 | 验收证据 |
|---|---|---|
| 图一 分享 | 8 个页面注册 `onShareAppMessage` | 全项目扫描：8 个页面已注册 |
| 图六/图十 编号 | `UpdateRoomRequest.display_name`（1-50 字）+ 仓储优先级逻辑 + 前端输入框 + 校验 | 后端 schema 测试；前端 `validateRoomDraft` 返回 `display_name` |
| 图八 年度生成 | `conflict_policy: abort/skip/overwrite` + 响应 `skipped_count`/`voided_count`/`skipped_periods` + 前端两按钮 | 8 个后端测试；前端提示区分三种结果 |
| 图九 沟通记录 | 新表 `room_communication_logs` + 3 个接口 + 前端独立保存/删除 | 9 个 schema 测试；前端 `saveCommunicationRecord` |

### 批次 3：数据模型

| 需求 | 改动 | 验收证据 |
|---|---|---|
| 图五 群组隔离 | `CreateGroupRequest.community_id` + 跨租户校验 + 前端按小区分组 | 前端测试断言 `managedGroupSections`、`跨小区协作组` |
| 图十二 身份证 | `subjects` 加 `id_card_hash`/`id_card_ciphertext`/`id_card_masked` + GB 11643 校验 + 前后端 | 13 个后端测试；前端 `normalizeIdCard` |
| 面积计费前置 | 户号详情首屏卡片 + `pricing=area` 预选 | 卡片显示每月应缴，无面积时显示「去登记面积」 |

### 批次 4：复杂功能

| 需求 | 改动 | 验收证据 |
|---|---|---|
| 公式引擎 | `ALLOWED_VARIABLES` 增加 `residents`、`vehicles` + 批量车辆数查询 | 18 个公式测试（含 7 个新增） |
| 跨年合并缴纳 | 新表 `payment_batches` + `payments.batch_id` + `settle-arrears` 接口 | 11 个测试；分配算法按账期升序 |

## 4. 数据库迁移

| 迁移 | 内容 |
|---|---|
| `20261213_0077_room_communication_logs.py` | 沟通记录表 |
| `20261213_0078_subject_id_card.py` | 身份证三列 + 索引 |
| `20261213_0079_payment_batches.py` | 收款批次表 + `payments.batch_id` |

迁移链线性：`0076 → 0077 → 0078 → 0079`。

## 5. 自动化验证结果

### 5.1 后端

```
uv run ruff check app/ tests/     → All checks passed!
uv run pytest --tb=no             → 508 passed, 111 skipped, 1 failed
```

跳过 111 个：需要 `TEST_DATABASE_URL`（PostgreSQL）的集成测试。
失败 1 个：`test_release_preflight.py::test_preflight_honors_explicit_env_path`，原因是 Windows 缺少 Bash 运行时，与本次改动无关。

### 5.2 前端

```
pnpm run type-check   → 通过
pnpm run test         → 118 files / 601 tests 全部通过
```

### 5.3 小程序构建

```
pnpm run build:mp-weixin:staging
→ 微信开发者工具构建配置已确认：staging / HTTPS API / 微信登录已开启；主包 1076829 bytes
```

主包低于 1,500,000 bytes 预算。

### 5.4 仓库门禁

```
./scripts/verify.sh --quick
```

逐项结果：

| 检查项 | 结果 |
|---|---|
| 必需文档与配置存在 | PASS |
| 文档交叉引用（uni-app / Vue 3 / FastAPI / 8 角色 / 17 权限等） | PASS |
| WXSS 选择器符合微信限制 | PASS |
| harness policy verification: 19 operations, 13 cases | PASS |
| Playwright 截图与 pytest API 凭证 | PASS |
| real E2E boundary | PASS |
| operational resilience contract | PASS |
| Node.js 语法检查 | SKIP（WSL 无 Node），已在 Windows 侧单独验证 24 个 `.mjs` 全部通过 |
| knowledge_base 索引校验 | **2 项失败，环境原因，详见第 6 节** |

## 6. 已知环境限制

本轮验证暴露两个**与代码改动无关**的环境问题，均源于仓库以 zip 形式分发、丢失了原始 git 历史：

### 6.1 项目根目录原本不是 git 仓库

初始状态 `git rev-parse` 报 `fatal: not a git repository`。`knowledge_base` 的同步依赖 git HEAD，导致 `./knowledge_base/verify.sh` 直接崩溃。

处理：执行 `git init` 并建立基线提交 `a96fb5c`。`.gitignore` 补充了临时产物规则（`.chrome-tmp/`、截图、二维码、`*.exe` 等）。

### 6.2 features.json 引用原作者仓库的历史提交

`knowledge_base/catalog/features.json` 中 40 个 feature 的 `completion_commit` 指向原作者仓库的提交哈希（如 `46f8e761...`、`91b23cab...`），本地仓库只有 1 个提交，因此：

- `test_commit_paths_preserve_utf8_names` 查 `7262db6` 返回 None → 失败
- 图数据库产生 40 条 `implemented_in` orphan edge → `test_database_integrity_check_passes` 失败

删除数据库重建索引后仍是 40 条，确认是**索引生成逻辑忠实反映了 features.json 的历史引用**，不是脏数据。

要彻底解决需要原仓库完整 git 历史（`git clone` 而非下载 zip）。当前状态不影响业务代码与 15 项需求交付。

## 7. 交付判定

| 项 | 状态 |
|---|---|
| 15 项需求全部实现 | 完成 |
| 后端测试通过 | 508 通过 |
| 前端测试通过 | 601 通过 |
| 类型检查通过 | 是 |
| 小程序可构建 | 是，主包 1076829 bytes |
| 文档同步（03/05/06/07） | 完成 |
| verify.sh 主体检查 | 全部 PASS |
| knowledge_base 校验 | 2 项环境性失败，已在 6.2 记录 |

## 8. 遗留事项

1. 群组 `primary_community_id` 彻底改为必填需要同步调整 `chat`、`invitation`、`member`、`profile` 四处共 12 个 `is_(None)` 判断，影响面较大，建议单独排期。
2. 恢复原始 git 历史后可消除 6.2 的两项失败。
3. 身份证字段的访问审计（读明文写 `audit_logs`）当前依赖既有 `building.write` 权限体系，如需字段级审计需另加。
