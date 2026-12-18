# 微信小程序 UI 自动化：20261023-mp-ui-forms

- 状态：**passed**
- 开始：2026-10-23T09:42:59.631Z
- 结束：2026-10-23T09:46:53.770Z
- 构建产物：`/Users/imac/Desktop/物业小程序/frontend/dist/build/mp-weixin`
- API：`https://api.youmide.cloud/api/v1`
- 自动化端口：ws://127.0.0.1:9432

## 会话

- 登录方式：refresh
- 工作小区：已绑定
- 角色：OWNER
- 权限数：20

## 用例

| 用例 | 状态 | 耗时 | 证据 |
| --- | --- | --- | --- |
| shell 启动、登录态与首页外壳 | passed | 6.2s | `screenshots/01-building-home.png` |
| tabs 五个 TabBar 路由与基础渲染 | passed | 29.4s | `screenshots/02-tab-building.png`<br>`screenshots/02-tab-shop.png`<br>`screenshots/02-tab-parking.png`<br>`screenshots/02-tab-statistics.png`<br>`screenshots/02-tab-profile.png` |
| subpackages 分包页面加载与缺参错误态 | passed | 46.8s | `screenshots/03-missing-parking-detail.png`<br>`screenshots/03-missing-parking-subjects.png`<br>`screenshots/03-missing-parking-operations.png`<br>`screenshots/03-missing-room-detail.png`<br>`screenshots/03-statistics-parking-subpackage.png` |
| deep-links 真实样本的详情深链 | passed | 33.9s | `screenshots/04-deep-building-detail.png`<br>`screenshots/04-deep-room-detail.png`<br>`screenshots/04-deep-parking-detail.png`<br>`screenshots/04-deep-parking-layout.png`<br>`screenshots/04-deep-shop-fee.png` |
| shop-filter 商铺楼栋筛选、同页停留与空结果页面外壳 | passed | 8.1s | `screenshots/05-shop-filter-building.png`<br>`screenshots/05-shop-filter-empty-chrome.png` |
| invite-code 邀请码未生成/已生成时的按钮文案 | passed | 6.8s | `screenshots/06-group-invite-wording.png` |
| member-filter 成员群组筛选在搜索与返回后保持 | passed | 18.0s | `screenshots/07-member-filter-search.png`<br>`screenshots/07-member-filter-return.png` |
| statistics-scope 切换小区后统计筛选与看板重置 | skipped | 1ms | - |
| room-fee 户号物业费全年预览、空值与零值拦截 | passed | 8.4s | `screenshots/09-room-fee-preview.png` |
| refresh 商铺下拉刷新与返回页面后的 onShow 刷新 | passed | 18.3s | `screenshots/10-refresh-pull-down.png`<br>`screenshots/10-refresh-onshow.png` |
| permissions-vip 权限状态展示与 VIP 只读锁定入口 | passed | 12.3s | `screenshots/11-permission-states.png` |
| form-validation 车库必填校验与保存前拦截 | passed | 6.7s | `screenshots/12-form-validation-garage.png` |
| garage-write 新建车库回显、改名与删除闭环（受控写） | skipped | 1ms | - |
| building-form 楼栋创建表单必填与结构校验 | passed | 9.7s | `screenshots/14-building-form-validation.png` |
| owner-form 业主信息表单：主体切换与必填/手机号校验 | passed | 8.8s | `screenshots/15-owner-form-validation.png` |
| tenant-form 租户信息表单：标题、必填与手机号校验 | passed | 7.9s | `screenshots/16-tenant-form-validation.png` |
| resident-form 住户与居住详情：页签、添加入口与居住人数校验 | passed | 7.7s | `screenshots/17-resident-form-validation.png` |
| building-write 新建楼栋、编辑名称与删除闭环（受控写） | skipped | 2ms | - |
| room-people-write 测试户号添加业主与租户并清理（受控写） | skipped | 0ms | - |

## 备注

- deep-links: 深链验证 5/5
- shop-filter: 筛选「独立商铺」：3 → 3 张卡片
- shop-filter: 空结果筛选「楼栋1」保留页面外壳
- invite-code: 负责人组邀请码：已生成 → 重新生成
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

## 说明

- 本报告只包含只读烟测，不创建、修改或删除业务数据。
- 登录令牌不写入报告、截图或日志。
- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。
