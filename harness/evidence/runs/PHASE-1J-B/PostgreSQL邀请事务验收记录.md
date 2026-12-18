# Phase 1J-B PostgreSQL 邀请事务验收记录

> 验收日期：2026-08-06
> 数据库：任务专用本地 PostgreSQL `property_parking_phase_1j_b`
> revision：`20260806_0003 (head)`

## 专项自动化结果

```text
tests/test_invitation_security.py::test_invitation_code_is_hmaced_encrypted_and_recoverable_for_replay PASSED
tests/test_invitation_security.py::test_hash_is_deterministic_per_key_and_ciphertext_is_authenticated PASSED
tests/test_invitation_security.py::test_missing_or_weak_invitation_key_is_rejected PASSED
tests/test_invitation_gateway.py::test_create_replays_encrypted_code_and_rejects_member_without_permission[asyncio] PASSED
tests/test_invitation_gateway.py::test_accept_is_atomic_idempotent_and_binds_server_scope[asyncio] PASSED
tests/test_invitation_gateway.py::test_concurrent_accept_never_exceeds_single_use_limit[asyncio] PASSED
tests/test_invitation_gateway.py::test_revoke_is_idempotent_and_blocks_acceptance[asyncio] PASSED
tests/test_invitation_gateway.py::test_expired_invitation_is_materialized_and_creates_no_member[asyncio] PASSED

8 passed
```

## 已验证事务事实

- 邀请码使用独立密钥 HMAC，数据库 invitation 只保存 64 位哈希。
- 创建幂等响应保存认证密文，JSON 中不包含 6 位明文；重放可恢复同一邀请码。
- 缺少 `member.manage` 或 session 无效时，不创建邀请码和幂等事实。
- 接受成功原子创建 `SECURITY_CLEANER/COMMUNITY_SET` 成员，使用次数增加 1，并绑定用户默认作用域和当前 session。
- 相同接受幂等键重放不增加成员和计数；同一键改用其他 code 被拒绝。
- max_uses=1 时两个用户并发接受，恰好一个成功、一个收到 consumed，最终成员数 1、used_count=1。
- 撤销重放只保存一次撤销事实；撤销后接受不创建成员。
- 到期后服务端将状态物化为 expired，used_count 保持 0，不创建成员。

## 全量回归

```text
Ruff                            PASS
Ruff format                     PASS
Alembic head                    20260806_0003
Backend pytest                  42 passed, 17 skipped
OpenAPI snapshot                PASS
```

17 个 skipped 用例均要求对应任务的 `TEST_DATABASE_URL`；Phase 1J-B 的 5 项 PostgreSQL gateway 用例已在专用数据库实际通过。

## 安全检查

- 测试邀请码、用户、物业、小区和 UUID 全部为运行时虚构数据。
- 数据库密码只进入进程环境变量，未打印、未写入仓库或验收记录。
- 未访问共享/生产数据库，未调用真实微信，未执行部署或远端推送。
