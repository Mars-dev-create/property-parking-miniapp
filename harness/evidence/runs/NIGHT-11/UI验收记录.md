# Night 11 自定义角色与数据范围 H5 验收记录

- 验收日期：2026-08-13
- 轨道：真实 H5 + 真实 FastAPI + 本地专用 PostgreSQL
- 用例：`frontend/e2e-real/roles-scopes.spec.ts`
- 禁止项：无请求拦截或 `route.fulfill()`、无伪造 token、无直接写 localStorage/sessionStorage

## 覆盖

1. 专业版 OWNER 创建空白角色、复制系统文员模板、编辑和停用未引用角色。
2. 服务端并发更新后页面收到 409，保留用户草稿并提供“刷新最新版本”。
3. 自定义角色分配给锦云府经理并限定 1号楼；旧 Session 立即失效，重登后 2号楼不可见。
4. 引用角色再次修改权限后，目标成员旧 Session 再次失效。
5. 基础版个人中心显示“专业版未包含”，直接访问 `/roles` 由服务端返回 403 `ENTITLEMENT_REQUIRED`。
6. SELF 更新即使附带客户端 `room_ids` 也只保持服务端识别的 101 户号；旧 Session 失效，重登后 102 返回 404。
7. 320、390、844×390、1440 视口无横向溢出；角色编辑器、楼栋搜索多选和 SELF 说明保持可读。

## 截图

- `ui/01-role-list-mobile-390.png`
- `ui/02-role-conflict-mobile-390.png`
- `ui/03-member-building-scope-mobile-390.png`
- `ui/04-basic-entitlement-mobile-390.png`
- `ui/05-self-scope-mobile-390.png`
- `ui/06-role-list-small-mobile-320.png`
- `ui/07-role-list-landscape-844x390.png`
- `ui/08-role-list-desktop-1440.png`
