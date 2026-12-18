# 微信小程序 UI 自动化全量执行（2026-10-26）

- 状态：passed
- API：`https://api.youmide.cloud/api/v1`
- 开发者工具：登录态 refresh，工作小区已绑定，角色 MANAGER/OWNER
- 结果：27 passed，4 skipped
- 跳过项：
  - `statistics-scope`：当前账号只有一个可用小区
  - `garage-write`、`building-write`、`room-people-write`：未启用 `MP_UI_WRITE=1` 的受控写
- 证据：`screenshots/` 下 31 个用例的截图；`summary.md` / `summary.json` 为完整结果。
- 本次执行基于本地最新 `mp-weixin` 构建，验证了商铺下拉筛选、刷新保留筛选、角色/设置页加载、详情深链和缺参错误态。
