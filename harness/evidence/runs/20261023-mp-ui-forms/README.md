# 楼栋与住户表单自动化用例（2026-10-23）

## 运行

```bash
cd frontend
MP_UI_PORT=9432 pnpm test:mp-ui:reuse
```

- 用例：19 个
- 结果：15 通过、4 跳过、0 失败
- 环境：macOS + 微信开发者工具 GUI
- 构建产物：`frontend/dist/build/mp-weixin`

## 新增用例

| 用例 | 结果 | 覆盖 |
| --- | --- | --- |
| `building-form` | 通过 | 楼栋名称、单元数、起止楼层、每层户数、避难层边界校验 |
| `owner-form` | 通过 | 自然人/企业主体切换、姓名必填、手机号格式 |
| `tenant-form` | 通过 | 添加/修改租户标题、姓名必填、手机号格式 |
| `resident-form` | 通过 | 住户身份页签、添加租户入口、居住人数 0–99 弹窗校验 |

## 跳过项

- `statistics-scope`：当前账号只有一个可用小区。
- `garage-write`：未设置 `MP_UI_WRITE=1`。
- `building-write`：未设置 `MP_UI_WRITE=1`。
- `room-people-write`：未设置 `MP_UI_WRITE=1` 和 `MP_UI_TEST_ROOM_ID`。

## 受控写用例

- `building-write`：创建 1 单元/1 层/1 户楼栋，预览并确认，编辑名称，删除；API 校验创建/改名/删除结果；失败时 API 兜底清理。
- `room-people-write`：只对 `MP_UI_TEST_ROOM_ID` 指定的空测试户号操作；先确认没有主业主和租户，再通过业主页和租户页创建，API 校验关系，最后解绑清理。
- 两个用例默认 SKIP，避免误写生产数据。

## 实现说明

- `AppFormField` 新增可选 `testId`，用于楼栋、业主、租户字段的稳定定位。
- 楼栋表单先重置草稿，保证重复运行不受上一次输入影响。
- 住户人数错误是原生弹窗，通过 mock `showModal` 捕获内容后断言，再恢复原方法。
- 自定义组件按钮先取内部 `.app-button` 再点击，避免只点到组件外壳。
