# 小程序 UI 自动化缺陷修复复验（2026-10-23）

## 修复后复验

```bash
cd frontend
pnpm test:mp-ui
```

- 从 `9420` 开始寻找空闲自动化端口，本次在 `9422` 启动全新的开发者工具窗口。
- 校验 appId `wxeba2686d00f4e0ad` 与 `project.config.json` 一致。
- 4/4 用例通过：shell、tabs、subpackages、deep-links。
- 深链 5/5：楼栋、户号、车位、车库布局、商铺费。
- 证据：`summary.md`、`summary.json`、`screenshots/`。

## 本轮修复

1. **避免测到旧构建**：`test:mp-ui` 不再优先连接已占用端口，而是从 9420 向后寻找空闲端口启动新窗口；全部占用时才回退并警告可能运行旧构建。
2. **防止测错项目**：连接后调用 `getAccountInfoSync`，与 `project.config.json` 的 appid 比对，不一致立即失败。
3. **超时中止**：单个用例超时后，剩余用例标记为未执行，避免在未知页面状态上继续操作；超时用例的后续 Promise 失败被吞掉，不产生未处理拒绝。
4. **组件遍历**：自定义组件查询改为有深度上限的递归，覆盖多层 `AppPage`/状态组件。
5. **取样可诊断**：样本 API 失败时输出接口名与状态码，深链 SKIP 时有明确原因。
6. **API 地址告警**：构建产物 API 与自动化 API 不一致时打印警告。

## 额外验证

- `MP_UI_SPEC_TIMEOUT_MS=100 pnpm test:mp-ui:reuse`：`shell` 超时失败，其余 3 个用例标记 skipped，报告正确。
- `pnpm type-check` 与 `./scripts/verify.sh --quick` 通过。

## 限制

- 复用模式（`test:mp-ui:reuse`）仍可能连接到已打开的旧窗口；修改代码后请用 `test:mp-ui` 重建并启动新窗口。
- 依赖 GUI 版微信开发者工具，Linux/无头 CI 无法执行。
