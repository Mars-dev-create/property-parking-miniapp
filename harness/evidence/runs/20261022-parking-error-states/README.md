# 车位二级页缺参与加载失败修复（0.2.15）

## 问题

微信开发者工具实测：车位详情、车位主体、车位收费与预留三个页面在没有 `id` 或记录不存在时：

- 详情页永远停在「正在加载车位详情…」
- 主体页永远停在「正在加载主体信息…」
- 收费与预留页整页空白

正常从列表点击进入都会带有效 `id`，但分享链接、旧链接、记录被删除时会卡死。户号详情、商铺业主、地图编辑已有可重试错误态，这三个页面缺失。

## 修复

| 页面 | 修改 |
| --- | --- |
| `pages/parking-extra/detail/index.vue` | 增加 `loadError`；缺少 id 时提示「缺少车位编号，无法加载详情」；请求失败展示 `AppStatePanel kind="error"` 和「重新加载」 |
| `pages/parking-extra/subjects/index.vue` | 同上，提示「缺少车位编号，无法加载主体信息」 |
| `pages/parking-extra/operations/index.vue` | 同上，提示「缺少车位编号，无法加载收费与预留数据」，不再渲染空白页 |

错误信息来自 `getAssetErrorMessage(error)`，记录不存在时展示「未找到该车位」。

## 验证

- 新增 `frontend/tests/parking-error-states.test.ts`，覆盖三个页面的错误态结构。
- 微信开发者工具 0.2.15 构建实测：无 id 与随机 UUID 均展示错误卡片和重试按钮。
- 证据截图：`01-detail-no-id.png`、`02-subjects-no-id.png`、`03-operations-no-id.png`。
