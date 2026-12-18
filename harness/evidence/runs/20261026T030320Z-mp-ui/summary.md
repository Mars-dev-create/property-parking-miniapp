# 微信小程序 UI 自动化：20261026T030320Z-mp-ui

- 状态：**passed**
- 开始：2026-10-26T03:03:54.644Z
- 结束：2026-10-26T03:11:21.592Z
- 构建产物：`/Users/imac/Desktop/物业小程序/frontend/dist/build/mp-weixin`
- API：`https://api.youmide.cloud/api/v1`
- 自动化端口：ws://127.0.0.1:9420

## 会话

- 登录方式：refresh
- 工作小区：已绑定
- 角色：MANAGER, OWNER
- 权限数：20

## 用例

| 用例 | 状态 | 耗时 | 证据 |
| --- | --- | --- | --- |
| shell 启动、登录态与首页外壳 | passed | 6.1s | `screenshots/01-building-home.png` |
| tabs 五个 TabBar 路由与基础渲染 | passed | 29.2s | `screenshots/02-tab-building.png`<br>`screenshots/02-tab-shop.png`<br>`screenshots/02-tab-parking.png`<br>`screenshots/02-tab-statistics.png`<br>`screenshots/02-tab-profile.png` |
| subpackages 分包页面加载与缺参错误态 | passed | 47.6s | `screenshots/03-missing-parking-detail.png`<br>`screenshots/03-missing-parking-subjects.png`<br>`screenshots/03-missing-parking-operations.png`<br>`screenshots/03-missing-room-detail.png`<br>`screenshots/03-statistics-parking-subpackage.png` |
| deep-links 真实样本的详情深链 | passed | 33.6s | `screenshots/04-deep-building-detail.png`<br>`screenshots/04-deep-room-detail.png`<br>`screenshots/04-deep-parking-detail.png`<br>`screenshots/04-deep-parking-layout.png`<br>`screenshots/04-deep-shop-fee.png` |
| shop-filter 商铺楼栋下拉筛选、同页停留与空结果页面外壳 | passed | 8.9s | `screenshots/05-shop-filter-building.png`<br>`screenshots/05-shop-filter-empty-chrome.png` |
| invite-code 邀请码未生成/已生成时的按钮文案 | passed | 7.0s | `screenshots/06-group-invite-wording.png` |
| member-filter 成员群组筛选在搜索与返回后保持 | passed | 18.0s | `screenshots/07-member-filter-search.png`<br>`screenshots/07-member-filter-return.png` |
| statistics-scope 切换小区后统计筛选与看板重置 | skipped | 1ms | - |
| room-fee 户号物业费全年预览、空值与零值拦截 | passed | 8.3s | `screenshots/09-room-fee-preview.png` |
| refresh 商铺下拉刷新与返回页面后的 onShow 刷新 | passed | 19.0s | `screenshots/10-refresh-pull-down.png`<br>`screenshots/10-refresh-onshow.png` |
| permissions-vip 权限状态展示与 VIP 只读锁定入口 | passed | 12.2s | `screenshots/11-permission-states.png` |
| form-validation 车库必填校验与保存前拦截 | passed | 6.5s | `screenshots/12-form-validation-garage.png` |
| garage-write 新建车库回显、改名与删除闭环（受控写） | skipped | 0ms | - |
| building-form 楼栋创建表单必填与结构校验 | passed | 9.8s | `screenshots/14-building-form-validation.png` |
| owner-form 业主信息表单：主体切换与必填/手机号校验 | passed | 8.9s | `screenshots/15-owner-form-validation.png` |
| tenant-form 租户信息表单：标题、必填与手机号校验 | passed | 7.8s | `screenshots/16-tenant-form-validation.png` |
| resident-form 住户与居住详情：页签、添加入口与居住人数校验 | passed | 7.6s | `screenshots/17-resident-form-validation.png` |
| building-write 新建楼栋、编辑名称与删除闭环（受控写） | skipped | 1ms | - |
| room-people-write 测试户号添加业主与租户并清理（受控写） | skipped | 1ms | - |
| shop-detail 商铺详情面板分区与关闭 | passed | 7.0s | `screenshots/20-shop-detail-panel.png` |
| shop-create-form 新建商铺表单结构与必填拦截 | passed | 5.9s | `screenshots/21-shop-create-validation.png` |
| shop-fee 商铺费身份、汇总与账单只读检查 | passed | 6.8s | `screenshots/22-shop-fee-readonly.png` |
| shop-utility 商铺水电类型切换与表计记录只读检查 | passed | 7.8s | `screenshots/23-shop-utility-readonly.png` |
| parking-overview 车位首页摘要、筛选、搜索与选中面板 | passed | 9.2s | `screenshots/24-parking-overview.png` |
| parking-detail 车位详情、主体与收费页面只读检查 | passed | 20.2s | `screenshots/25-parking-detail.png`<br>`screenshots/25-parking-subjects.png`<br>`screenshots/25-parking-operations.png` |
| statistics-home 统计首页指标、模块、范围与导出菜单 | passed | 7.2s | `screenshots/26-statistics-home.png` |
| statistics-modules 统计模块、详情、欠费、趋势与居住特征 | passed | 49.0s | `screenshots/27-statistics-modules.png` |
| profile-home 我的首页账号、套餐与菜单入口 | passed | 6.2s | `screenshots/28-profile-home.png` |
| profile-pages 我的子页：资料、设置、消息、角色、VIP、审计、导入 | passed | 43.5s | `screenshots/29-profile-pages.png` |
| profile-groups-join 群组加入面板与 6 位邀请码客户端校验 | passed | 6.7s | `screenshots/30-profile-group-join-validation.png` |
| missing-params 商铺与户号子页缺参时的错误态 | passed | 41.8s | `screenshots/31-missing-params.png` |

## 备注

- deep-links: 深链验证 5/5
- shop-filter: 筛选「独立商铺」：3 → 3 张卡片
- shop-filter: 空结果筛选「楼栋1」保留页面外壳
- invite-code: 负责人组邀请码：未生成 → 生成邀请码
- member-filter: 群组「小区1负责人组」筛选在搜索与 onShow 后保持
- statistics-scope: 当前账号只有一个可用小区，无法验证切小区重置
- room-fee: 全年预览：每月 ¥100.00 × 12 = ¥1200.00
- room-fee: 金额格式校验：0 → 必须大于 0；0.001 → 格式不正确
- refresh: 下拉刷新后保留筛选「楼栋1」
- refresh: onShow 返回后保留筛选「楼栋1」
- permissions-vip: 权限清单 17 行，状态标签完整
- permissions-vip: 当前账号已具备车位写权限，未出现 VIP 只读锁定入口
- form-validation: 车库名称为空时被客户端拦截
- garage-write: 未启用 MP_UI_WRITE=1，跳过受控写用例
- building-form: 楼栋名称/单元数/楼层/每层户数/避难层校验均已拦截
- owner-form: 业主主体切换、姓名必填、手机号格式校验通过；未保存
- tenant-form: 租户表单「添加租户信息」必填与手机号校验通过；未保存
- resident-form: 住户身份页签、添加租户入口、居住人数 0–99 校验通过；未保存
- building-write: 未启用 MP_UI_WRITE=1，跳过受控写用例
- room-people-write: 未启用 MP_UI_WRITE=1，跳过受控写用例
- shop-detail: 商铺详情：4 个字段，4 个关系分区入口
- shop-create-form: 新建商铺空表单被客户端校验拦截，未提交
- shop-fee: 当前商铺暂无账单，空态正常
- shop-utility: 当前账期没有水电记录
- parking-overview: 列表/布局图切换正常
- parking-detail: 车位详情、主体、收费与预留页均只读加载正常
- statistics-home: 统计范围面板可展开
- statistics-home: 导出菜单 14 项，已打开并关闭，未提交
- statistics-modules: 统计详情无权限
- statistics-modules: 欠费明细无权限
- statistics-modules: 趋势分析无权限
- statistics-modules: 统计子页 5 个加载正常
- profile-home: 我的首页：6 个菜单入口，账号与套餐卡正常
- profile-pages: 消息通知当前为空态
- profile-pages: 我的子页 7 个加载正常
- profile-groups-join: 非法邀请码在客户端被拦截，未发起加入请求
- missing-params: 7 个缺参页面均进入错误态，没有卡在加载中

## 说明

- 本报告只包含只读烟测，不创建、修改或删除业务数据。
- 登录令牌不写入报告、截图或日志。
- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。
