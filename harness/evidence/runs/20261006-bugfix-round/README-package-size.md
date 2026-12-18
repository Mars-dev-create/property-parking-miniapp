# 主包瘦身：移除 uni-ui（1,521,623 → 1,374,260 bytes）

- 日期：2026-10-06
- 目的：主包体积门禁（预算 1,500,000 bytes）在改动前就已超限（1,516,401，修复轮后 1,521,623），会让 `verify.sh --full` 失败、CI 的 verify 阶段不过、部署不会执行。本轮把它压到预算内。

## 定位

`frontend/dist/build/mp-weixin` 主包最大的可动项：

| 体积 | 文件 |
| --- | --- |
| 89.6 KB | `common/vendor.js`（Vue/uni 运行时，动不了） |
| **53.3 KB** | `node-modules/@dcloudio/uni-ui/lib/uni-icons/uni-icons.wxss` |

`uni-icons` 在源码里**没有任何人直接引用**——它是 `uni-easyinput` / `uni-datetime-picker` 的内部依赖。只要主包里有任意一个页面用了 uni-ui 组件，`node-modules/@dcloudio/uni-ui/**` 整条链就留在主包（子包页面用相对路径 `../../../node-modules/...` 反向引用主包，所以子包用得再多也不会把它挪走）。

先试了 uni-app 自带的 `mp-weixin.optimization.subPackages: true`：**实测开与关主包都是 1,374,298 bytes，没有任何效果**，因此没有保留这条配置（不留无效配置）。

## 改动

把 uni-ui 从源码里彻底替换掉，用项目自己的组件与原生控件：

| 原用法 | 替换为 | 位置 |
| --- | --- | --- |
| `<uni-easyinput>` 文本/数字 | `<input class="asset-input">` | parking-extra 的 ledger-form、operations、space-form，以及主包内的 parking/layout |
| `<uni-easyinput type="textarea">` | `<textarea class="asset-textarea">` | operations |
| `<uni-datetime-picker type="date">` | `<picker mode="date">` | operations（账期开始/结束、缴费期限） |
| `<uni-datetime-picker type="datetime">` | `<picker mode="date">` + `<picker mode="time">` 拼回 `YYYY-MM-DD HH:mm:ss` | operations（预留开始/结束）。该格式由页面已有的 `asAwareIso` 归一成带时区的 ISO，语义不变 |
| `<uni-load-more status="loading">` | 一行「正在加载…」文案 | parking/layout、parking/detail、parking-extra 的 subjects、map-editor、operations |

同时删掉 `pages.json` 里随之为空的 `easycom.custom` 规则（`^uni-(.*)`）与 `package.json` 的 `@dcloudio/uni-ui` 依赖。

## 结果

- 主包 **1,521,623 → 1,374,260 bytes**（预算 1,500,000），余量约 123 KB。
- `npm run build:mp-weixin`（带体积门禁的 staging 构建）**通过**，输出「主包 1374260 bytes」——这正是之前卡住 CI 的那道门。
- `npx vitest run` 94 文件 434 用例通过；`npx vue-tsc --noEmit` 50 个报错（与修复轮一致）。
- `optimization.subPackages` 实测无效果，未保留。

## 凭证

- `02-parking-page.png`：模拟器实测车位页，搜索框已换成原生 input + 项目图标，样式与替换前一致。
- 编译产物核对：`pages/parking-extra/operations/index.wxml` 里有 `<picker mode="date" value bindchange>`、三个页面的 `class="asset-input"` 都已编译进去，`uni-easyinput` / `uni-load-more` 归零。

## 未验证 / 注意

- 车位编辑表单、车库表单、车位操作的**表单页没有逐页目视确认**（模拟器里这些页面要经过车位网格点击才能进入，自动化选择器进不去自定义组件内部）；它们有编译通过与单测覆盖，样式沿用项目既有的 `asset-input` 类。
- `tests/parking-ledger-form-readable.test.ts` 里一条断言原本校验 `:clearable="false"`（uni-easyinput 的清除按钮属性），随组件替换改为校验「区域输入是原生 input 且不再有 uni-easyinput」——它守的是「行尾只留一个 × 删除图标」，语义未变。
- `@dcloudio/uni-ui` 已从依赖移除，`pnpm-lock.yaml` 随之更新；CI 用 `pnpm install --frozen-lockfile`，两者一致。
