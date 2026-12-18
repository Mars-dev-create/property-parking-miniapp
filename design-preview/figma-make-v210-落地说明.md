# Figma Make v2.1.0 视觉二改落地说明

日期：2026-09-22。设计来源是已分析文件 `design-preview/figma-make-实现规格.md`、`figma-make-spec.json` 和 `figma-make-gallery/`，不是 Figma MCP 直连。本轮只改呈现层和 H5 预览演示数据，不改 OpenAPI、后端、service、store 或业务状态机。

## 证据

H5 预览地址是 `http://127.0.0.1:4175`（4174 已被其他进程占用，本轮没有关掉它）。脚本 `frontend/scripts/figma-make-v210-shots.mjs` 在登录页点「功能预览」后按 hash 路由截图，20 张全部写出：

- 手机 390×844：`harness/evidence/figma-make-v210/v210-01-login.png` 到 `v210-11-profile.png`
- 交互：`v210-05b-room-sheet.png`、`v210-06b-shop-filter.png`、`v210-07b-parking-map.png`、`v210-10b-statistics-detail.png`
- 桌面 1280×900：`v210-d1-building.png` 到 `v210-d5-profile.png`

`v210-05b-room-sheet.png` 是打开户号弹层后滚到居住状态的画面，用来证明状态胶囊不再被保存按钮盖住。采集过程中控制台有一条 `pageerror: Object`，出现在车位页和车库新建页之间，本轮没有追到具体抛出点。

H5 生产构建已通过。产物 `frontend/dist/build/h5/assets/index-CpvIktw5.js` 里是 `environment:"production"`、`apiBaseUrl` 为 `https://api.joesix.cloud/api/v1`、微信登录开启、预览关闭，没有 `127.0.0.1` 或 `localhost`。`dist/` 被 gitignore，不进入提交。

微信小程序构建产物在 `frontend/dist/build/mp-weixin`。`frontend/scripts/build-mp-weixin-staging.mjs` 在 Windows 上调用 `pnpm.cmd`，当前 PATH 里没有 pnpm，脚本因此退出 1。随后用同一套环境变量改走 `corepack pnpm exec uni build -p mp-weixin`：`VITE_APP_ENV=staging`、`VITE_API_BASE_URL=https://api.joesix.cloud/api/v1`、微信登录开启、H5 开发登录和预览关闭。`config/env.js` 含 `environment:"staging"`、`apiBaseUrl` 以 `https://` 开头、`wechatLoginEnabled` 为 true，没有本机地址。微信开发者工具和真机没有跑，不能把 H5 截图当成小程序端验收。

## 五个主 Tab 改了什么

- 楼栋：户号格用页面内浅色映射。长住、度假、已收楼为绿，已租为蓝，装修中为黄，其余为暖灰。只有 `billing_status === overdue` 把格子改成红色，未缴和部分缴纳不算欠费。楼层标签改为 `1F` 这种灰字，不再用橙色胶囊。汇总卡数字在上，比例在下，仍按现有口径计算：入住率是长住，收缴率是已缴，出租率是已租。全局 `LIVING_STATUS_COLORS` 没动，户号弹层里白字选项仍用原来的饱和色。
- 商铺：封面只保留品类渐变（零售橙、餐饮和服务绿、其余金色），状态标签用真实经营状态。没有加设计稿里的承租方、月租或第四个欠费指标。
- 车位：视图切换和次要按钮从钴蓝改成主色浅底。车位类型仍显示固定、子母、无障碍、机械，对应 `normal`、`tandem`、`accessible`、`mechanical`。没有写成设计稿里的固定、月租、临时。
- 统计：概览四格用真实接口数字，出租率蓝、收缴率绿、入住率橙。缴费条和入住条改成绿、灰、红。入住图例仍是已绑定住户和未绑定住户，没有改成已入住、出租、空置，也没有写死金额。
- 我的：会员卡用深蓝底和浅金文字，底部增加 `物业管理助手 v2.1.0 · 2026-09-22`。没有写死姓名或成员数。

登录、引导、车库新建表单沿用本轮之前已经改过的暖色样式。

## 刻意没有照搬设计稿的地方

- 商铺列表没有承租方和月租字段，页面不补这两列。
- 车位 `space_type` 没有月租、临时。
- 房间格没有业主姓名，`RoomGridItemData` 里没有这个字段。
- 居住状态保持未登记、长住、度假、已租、待租、空置、已收楼、未收楼、装修中，不用设计稿的已入住、出租中、空置、欠费四态。
- 统计入住率仍是已绑定户数，不是设计稿的已入住加出租。

## 预览户号

先前楼栋截图是空的，因为预览模式在 `selectBuilding` 开头直接返回，也从不写入户号。演示户号现在只放在 `frontend/src/preview/demo-data.ts`：`getPreviewRoomGrid` 和 `getPreviewRoomDetail`。1 栋给 8 户、覆盖上述真实居住状态和缴费状态，不含业主姓名。预览打开弹层时不请求 `getRoom`。预览里点保存只提示「功能预览为只读演示」，不调用 `updateRoom`。登录后的真实楼栋加载路径没有改。

户号弹层的滚动容器原先把内容高度锁成视口高度，居住状态会被保存按钮裁切。现已让内容区按实际高度滚动，保存按钮留在底部。

## 验证和未完成项

- `frontend` 下 `vue-tsc --noEmit` 仍以退出码 2 结束。报错都在既有文件：`building-extra` 的 `uni` 类型、商铺附件和主体、统计页 312、322、525 行、车位 upsert、测试里的 `node:fs`。本轮改过的 `demo-data.ts`、`building/index.vue`、`RoomQuickSheet.vue`、商铺页、车位布局、我的页没有新的类型错误。统计页那三处是改色之前就有的。
- H5 生产构建和微信小程序 staging 构建都已通过，结论见上文。微信开发者工具与真机仍未验证。
- `vue-tsc --noEmit` 的既有错误没有在本轮修，也没有为了通过检查而放宽断言。
- `frontend/.env` 是从 `.env.example` 复制的本地预览配置，含本机 API 地址，不提交。构建产物 `frontend/dist/` 也不提交。
