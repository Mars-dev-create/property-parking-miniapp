# 小程序分包优化（2026-10-22）

## 范围

- 不改变页面行为、接口契约和业务状态机，只调整小程序包体结构。
- 主包只保留登录、初始化、五个 Tab 和车位布局（车位 Tab 直接以组件方式渲染布局页）。
- 只被单一分包引用的组件和二级页下沉到对应分包。
- 静态图标按代码实际使用的 `name/tone` 生成。

## 结果

| 指标 | 优化前 | 优化后 | 变化 |
| --- | ---: | ---: | ---: |
| 主包 | 1,445,175 B | 1,146,636 B | -298,539 B（-20.7%） |
| 构建总大小 | 2,054,316 B | 1,943,416 B | -110,900 B |
| 主包预算余量（1.5 MB） | 54,825 B | 353,364 B | +298,539 B |

体验版上传统计的主包为 1,669,430 B；以同一口径预计下降约 20%。

## 分包结构

| 包 | 内容 |
| --- | --- |
| 主包 | 登录、隐私/协议、初始化、楼栋/商铺/车位/统计/我的、车位布局 |
| `pages/parking-extra` | 地图编辑、车库/车位表单、主体、收费预留、车位详情 |
| `pages/shop-extra` | 商铺费、水电、商铺负责人、租户（新增） |
| `pages/building-extra` | 楼栋、户号与住户相关页面及其独享组件 |
| `pages/community-extra` | 小区资料、小区管理 |
| `pages/statistics/*` | 统计专题 |
| `pages/profile/*` | 账户、设置、消息、成员、群组、角色、VIP、权限、审计、导入 |

## 下沉清单

- 4 个 building-extra 独享组件：`RoomSubjectsSection`、`RoomBillingSection`、`RoomVehiclesSection`、`RoomFeaturesSection`。
- 8 个 parking-extra 独享组件：地图编辑 Canvas/工具栏/设置/跨层/图层/发布/批量面板与 `BottomActionBar`。
- 6 个二级页：`community/profile`、`shop/fee`、`shop/utility`、`shop/owner`、`shop/tenant`、`parking/detail`。
- 图标资产从 187 个缩减到 106 个，删除 82 个未被引用的 tone 变体（约 122 KB）。
- 补齐缺失的 `copy-primary.png`：负责人组邀请码复制按钮此前引用了一个不存在的文件。

## 验证

| 验证 | 结果 |
| --- | --- |
| `pnpm type-check` | 通过 |
| `pnpm test` | 105 个文件 / 530 个用例通过 |
| `pnpm build:mp-weixin` | 通过，主包 1,146,636 B（预算 1,500,000 B） |
| `pnpm build:h5` | 通过 |
| Playwright：`page-audit`、`shop-owner-tenant-pages`、`period-picker` | 8 个用例通过 |
| `./scripts/verify.sh --quick` | 通过 |

## 说明

- 本轮未上传体验版、未部署线上。下一次上传前需要递增 `versionCode`（建议 0.2.14）。
- `pages/parking/layout` 被 `pages/parking/index.vue` 直接 import 渲染，不能下沉。
- `RoomUtilitiesSection`、`PeriodPicker`、`StatisticsModulePage`、`RoleTemplatesPanel` 被多个分包共享，保留主包。
