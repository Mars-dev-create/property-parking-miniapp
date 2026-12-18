# 新建车库后车位页不刷新（0.2.18）

## 复现

本地 H5（真实本地 API、owner_pro 身份）：

1. 车位 Tab 已有车库 B2。
2. 新建车库 B4（B4 楼层、B 分区）→ 保存后跳到独立车位布局页，能看到 B4。
3. 返回车位 Tab → 仍然显示 B2，车库选择列表里没有 B4。

## 根因

- 车库增删改使用一次性 `dirty` 标记，`consumeDirty()` 会把它清掉。
- 新建成功后 `redirectTo` 打开的独立车位页先消费了标记；车位 Tab 返回时再调用 `initialize()`，而它只重载当前车库，不会重载车库列表，所以新车库永远不出现。
- 同时新建流程默认跳独立布局页，用户返回 Tab 后还要再找一次新车库。

## 修复

- `stores/parking-ledgers.ts`：`dirty` 改为递增 `revision`，并记录 `pendingLedgerId`。
- 每个车位页实例保存自己的 `handledLedgerRevision`，各自比较版本，互不吞标记。
- `refresh()` 重载车库列表后取出 `pendingLedgerId`，命中后选中新车库再加载车位。
- 新建成功后 `navigateBack()` 返回上一页（车位 Tab）；只有深链直接打开表单、没有上一页时才跳布局页。

## 验证

- 本地 H5 重新执行创建流程：保存后回到 `/pages/parking/index`，顶部直接显示“验收临时车库B5 · B5 · C 分区”，车库选择列表包含新车库。
- 新增 `tests/parking-ledger-refresh.test.ts`：版本递增、pending 选中、各实例比较版本、保存后返回上一页。
- 全量前端 109 文件 / 545 用例通过。
- 截图：`01-before-stale-tab.png`（返回后仍是 B2）、`02-after-new-ledger-selected.png`（返回后直接显示 B5）。

## 同类审计

- 商铺、楼栋、小区管理、成员/群组页均在 `onShow` 重载列表，没有同类一次性标记问题。
- 地图编辑发布后返回车位页会走 `initialize()` → `load()` → `loadPublishedMap()`，不属于本问题。
