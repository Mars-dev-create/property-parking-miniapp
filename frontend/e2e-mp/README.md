# 微信小程序 UI 自动化（轨道 B）

用 [`miniprogram-automator`](https://www.npmjs.com/package/miniprogram-automator) 驱动**图形界面版微信开发者工具**，验证小程序真实运行时的 TabBar、分包、登录态和详情深链。它和 `frontend/e2e/` 下的 H5 Playwright 是两条独立的轨道，不能互相替代。

## 前置条件

1. 安装并登录微信开发者工具（macOS：`/Applications/wechatwebdevtools.app`）。
2. 开发者工具里能打开本项目的小程序产物 `frontend/dist/build/mp-weixin`。
3. 登录状态使用开发者工具模拟器里的微信账号；账号必须能完成 `wx.login`。
4. Linux、纯无头 CI 或没有图形会话的机器无法执行本轨。

## 运行

```bash
cd frontend

# 完整：先构建 staging 小程序，再跑全部只读烟测
pnpm test:mp-ui

# 复用已有构建产物，跑得更快
pnpm test:mp-ui:reuse

# 只跑某个用例（按 id 或标题子串匹配）
pnpm test:mp-ui:reuse -- --only=tabs

# 列出用例
pnpm test:mp-ui:list
```

默认证据目录：

```text
harness/evidence/runs/<UTC 时间戳>-mp-ui/
├── summary.md
├── summary.json
└── screenshots/
```

## 它做了什么

每个 spec 共享同一个小程序实例，避免反复启动开发者工具：

1. 连接或启动开发者工具自动化。`test:mp-ui` 会从默认端口向后找空闲端口，避免复用仍在运行旧构建的窗口；`test:mp-ui:reuse` 优先复用已有窗口。
2. 校验当前小程序 appId 与 `project.config.json` 一致，防止端口被其他项目占用时测错对象。
3. 读取本机已有 refresh session 并刷新；失效时用模拟器 `wx.login` 换取新会话。令牌只写入小程序本地存储，不进入仓库或报告。
4. 清空运行时 store 并进入楼栋首页，让页面走真实的 `ensureAuthenticationRestored` 恢复链路。
5. 另外建立一个独立的只读 API 会话，按当前工作小区读取样本 ID（楼栋、户号、车位、商铺），不影响小程序会话。
6. 依次执行 `specs/*.spec.mjs`，记录截图、控制台错误和未捕获异常。单个用例超时后，剩余用例标记为未执行，避免在未知页面状态上继续操作。
7. 输出 `summary.md` / `summary.json`，失败时退出码为 `1`。

默认用例全部**只读**，不创建、修改或删除业务数据：

| 用例 | 覆盖 |
| --- | --- |
| `shell` | 登录后首页外壳、工作台/住户/空工作区 |
| `tabs` | 楼栋、商铺、车位、统计、我的五个 Tab |
| `subpackages` | 车位详情/主体/收费、户号详情的缺参错误态；统计分包；`navigateTo`/`navigateBack` |
| `deep-links` | 真实样本的楼栋、户号、车位、车库布局、商铺费深链 |
| `shop-filter` | 楼栋快捷筛选同页停留、当前 chip 高亮、空结果保留页面外壳 |
| `invite-code` | 未生成显示「生成邀请码」、已生成显示「重新生成」及「停用」一致性 |
| `member-filter` | 带 `group_id` 进入成员页，搜索和 onShow 返回后筛选不丢失 |
| `statistics-scope` | 切换小区后统计楼栋/车库筛选、数据类型重置；只有一个小区时 SKIP |
| `room-fee` | 全年预览「每月 × 12」、空值/零值/三位小数拦截 |
| `refresh` | 商铺下拉刷新与返回页面后的 onShow 刷新保留筛选 |
| `permissions-vip` | 权限清单状态标签；VIP 只读锁定入口；已开通时记录备注 |
| `form-validation` | 车库名称为空时的必填拦截 |
| `building-form` | 楼栋名称、单元数、楼层、每层户数、避难层边界校验 |
| `owner-form` | 业主自然人/企业主体切换、姓名必填、手机号格式 |
| `tenant-form` | 租户标题（添加/修改）、姓名必填、手机号格式 |
| `resident-form` | 住户身份页签、添加租户入口、居住人数 0–99 校验 |
| `shop-detail` | 商铺详情面板标题、字段、业主/租户/费用/水电分区、关闭 |
| `shop-create-form` | 新建商铺表单结构、必填拦截、取消返回 |
| `shop-fee` | 商铺身份卡、三格汇总、账单/空态、展开缴费入口但不提交 |
| `shop-utility` | 水电类型切换、汇总、表计/记录只读检查 |
| `parking-overview` | 车位摘要、状态筛选、搜索空态、选中面板、列表/布局图切换 |
| `parking-detail` | 车位详情、主体页、收费与预留页只读检查 |
| `statistics-home` | 四项概览、模块入口、范围面板、明细视图、导出菜单（不提交） |
| `statistics-modules` | 四个统计模块、详情、欠费、趋势、居住特征页 |
| `profile-home` | 账号、套餐卡、六个菜单入口 |
| `profile-pages` | 个人资料、设置、消息、角色、VIP、审计、导入子页 |
| `profile-groups-join` | 加入群组面板、6 位邀请码客户端校验 |
| `missing-params` | 商铺费/水电、业主/租户/住户/物业费/水电费缺参时进入错误态 |

受控写用例默认 SKIP，只有显式开启才会执行：

| 用例 | 覆盖 |
| --- | --- |
| `garage-write` | 新建车库后自动选中并回显、改名、删除；自动清理测试数据 |
| `building-write` | 新建 1 单元/1 层/1 户楼栋、编辑名称、删除；自动清理 |
| `room-people-write` | 在指定测试户号添加业主和租户，校验后解绑清理 |

```bash
# 仅在专用测试小区、且已获得写操作授权时使用
MP_UI_WRITE=1 MP_UI_WRITE_PREFIX="自动化测试" pnpm test:mp-ui:reuse -- --only=garage-write
MP_UI_WRITE=1 MP_UI_WRITE_PREFIX="自动化测试" pnpm test:mp-ui:reuse -- --only=building-write

# 户号人员写入必须显式指定一个可回滚的测试户号
MP_UI_WRITE=1 MP_UI_TEST_ROOM_ID="<测试户号 ID>" \
  pnpm test:mp-ui:reuse -- --only=room-people-write
```

写用例使用唯一名称并在 `finally` 中尝试清理；失败会在报告中保留现场，不会静默吞掉。不要把它们指向包含真实业务数据的生产小区。

受控写和切小区用例需要以下隔离环境，缺一项时对应用例仍会 SKIP：

- 同一账号至少两个可用小区，且小区内有楼栋和户号样本。
- 车库用例使用每次运行唯一的楼层和区域代号，避免与同小区历史车库冲突。
- 户号人员用例的 `MP_UI_TEST_ROOM_ID` 必须指向无主业主、无租户的可回滚户号。
- 删除确认在开发者工具的原生弹层中无法输入原因，用例通过运行时 mock 返回确认结果，删除按钮和删除接口仍走真实链路。

切小区用例从楼栋页的小区下拉菜单切换，校验统计 store 的楼栋、车库筛选和数据类型被重置，结束时切回原小区。

## Allure 报告

每次运行默认同时生成 Allure 结果和静态 HTML：

```text
harness/evidence/runs/<run-id>/
├── summary.md
├── summary.json
├── allure-results/        # Allure 原始结果与截图 attachment
└── allure-report/         # 可直接打开的 HTML 报告
```

- 每个 spec 是一个 Allure test，包含「执行用例」和「证据截图」两个 step。
- 截图以 `image/png` attachment 挂到对应用例，跳过/失败原因写入 status details。
- 报告带 feature/story/severity/tag 标签，可按模块筛选。
- 依赖 `allure-commandline` 和 Java 21；缺少时仍生成 `allure-results`，只跳过 HTML。
- 关闭：`MP_UI_ALLURE=0` 或 `--no-allure`。

从已有 `summary.json` 重新生成：

```bash
cd frontend
pnpm test:mp-ui:allure -- --summary=../harness/evidence/runs/<run-id>/summary.json
```

打开报告：

```bash
# 方式一
allure open ../harness/evidence/runs/<run-id>/allure-report

# 方式二
python3 -m http.server 4180 --directory ../harness/evidence/runs/<run-id>/allure-report
# 访问 http://127.0.0.1:4180/
```

`allure-results/` 和 `allure-report/` 是生成物，已在 `.gitignore` 中忽略；`summary.md`/`summary.json` 仍作为版本化证据。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `WECHAT_DEVTOOLS_CLI` | 平台默认路径 | 开发者工具 CLI 路径 |
| `MP_UI_PROJECT_PATH` | `frontend/dist/build/mp-weixin` | 小程序构建产物 |
| `MP_UI_API_BASE_URL` | 从构建产物 `config/env.js` 读取 | 必须与实际构建指向同一后端 |
| `MP_UI_PORT` | `9420` | 自动化端口 |
| `MP_UI_WS_ENDPOINT` | 空 | 设置后直接连接，不再启动工具，例如 `ws://127.0.0.1:9420` |
| `MP_UI_EVIDENCE_DIR` | `harness/evidence/runs/<runId>` | 证据输出目录 |
| `MP_UI_RUN_ID` | 自动生成 | 报告内的运行标识 |
| `MP_UI_ONLY` | 空 | 等价于 `--only` |
| `MP_UI_WRITE` | 空 | 设为 `1` 才执行 `garage-write` 受控写用例 |
| `MP_UI_WRITE_PREFIX` | `自动化测试` | 受控写用例的唯一名称前缀 |
| `MP_UI_TEST_ROOM_ID` | 空 | 户号人员写入使用的可回滚测试户号；未设置时跳过 |
| `MP_UI_ALLURE` | 开启 | 设为 `0` 时不生成 Allure 报告 |
| `MP_UI_ALLURE_RESULTS_DIR` | 证据目录下 `allure-results` | Allure 原始结果目录 |
| `MP_UI_ALLURE_REPORT_DIR` | 证据目录下 `allure-report` | Allure HTML 输出目录 |
| `MP_UI_SPEC_TIMEOUT_MS` | `90000` | 单个用例超时 |
| `MP_UI_ALLOW_EXCEPTIONS` | 空 | 设为 `1` 时未捕获异常只记录不失败 |
| `MP_UI_STRICT_CONSOLE` | 空 | 设为 `1` 时控制台 `error` 也判失败 |

不要把这些变量写进 `.env` 提交。自动化登录不读取、不写死账号密码，也不把 access/refresh token 写入报告或截图。

## 目录

```text
e2e-mp/
├── config.mjs      # 参数、路径、端口、证据目录
├── helpers.mjs     # 启动/连接、登录、选择器、等待、截图、API 取样
├── report.mjs      # summary.json / summary.md
├── runner.mjs      # 单进程执行器
└── specs/          # 默认只读烟测 + 一个受控写用例
```

## 常见问题

**启动失败 / 连不上 9420**

- 确认开发者工具已登录并打开了项目。
- 设置 → 安全设置 → 服务端口 已开启。
- `test:mp-ui` 会自动尝试 9420–9429；全部占用时才回退到 9420 已开启的窗口，并提示可能运行旧构建。
- 关闭其他正在占用自动化端口的会话，或手动执行 `cli auto --project <dist 路径> --auto-port 9420`，再用 `MP_UI_WS_ENDPOINT=ws://127.0.0.1:9420 pnpm test:mp-ui:reuse`。

**停在登录页**

- 构建必须是 staging 且 `VITE_WECHAT_LOGIN_ENABLED=true`。`pnpm build:mp-weixin` 已强制这一点。
- 开发者工具右上角必须处于已登录状态，模拟器里的 `wx.login` 才能换到 code。
- 本地 refresh session 失效时 runner 会自动重新 `wx.login`；若仍失败，`summary.md` 会给出会话准备阶段的错误。

**深链用例 SKIP**

- 账号没有可用小区、没有样本数据，或当前角色无权限。`summary.md` 的备注会写明具体原因。

**截图里有真实业务数据**

- 证据默认写入 `harness/evidence/runs/`。提交前人工检查，含真实姓名、手机号、车牌、账单的截图不要入库。
