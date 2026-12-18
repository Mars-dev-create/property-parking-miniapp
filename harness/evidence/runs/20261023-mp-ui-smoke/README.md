# 微信小程序 UI 自动化基线（2026-10-23）

## 目标

为轨道 B 建立可重复执行的微信开发者工具自动化基线，覆盖登录态恢复、五个 Tab、分包缺参错误态和真实样本深链。

## 运行

```bash
cd frontend
pnpm test:mp-ui:reuse
```

- 构建产物：`frontend/dist/build/mp-weixin`
- API：staging `https://api.youmide.cloud/api/v1`
- 自动化端口：`ws://127.0.0.1:9420`
- 环境：macOS + 微信开发者工具 GUI

## 结果

- 4/4 用例通过，耗时约 1 分 58 秒。
- `shell`：登录态恢复、楼栋首页外壳。
- `tabs`：楼栋、商铺、车位、统计、我的。
- `subpackages`：车位详情/主体/收费、户号详情缺参错误态；车位统计分包；`navigateTo` / `navigateBack`。
- `deep-links`：楼栋、户号、车位、车库布局、商铺费，5/5。
- 报告：`summary.md`、`summary.json`。
- 截图：`screenshots/01-*` 至 `screenshots/04-*`。

## 实现要点

- 单进程 runner 共享一个小程序实例，避免每个用例重复启动开发者工具。
- 登录态复用本机 refresh session；失效时用模拟器 `wx.login` 重建。令牌只写入小程序本地存储。
- 通过清空运行时 store 后进入楼栋首页，触发真实的 `ensureAuthenticationRestored` 链路。
- 另建独立只读 API 会话读取样本 ID，避免刷新轮换影响小程序会话。
- XPath 在当前开发者工具版本不可用，统一使用 CSS 选择器，并通过自定义组件的 `component` 节点向下查询。
- 首批只读，不创建、修改或删除业务数据。

## 限制

- 依赖 GUI 版微信开发者工具；Linux/无头 CI 无法执行，需记为未验证。
- 深链样本依赖当前账号已有楼栋、户号、车位和商铺；缺失时用例 SKIP 并写入报告。
- 未覆盖真机安全区、键盘、上传和支付等能力。
