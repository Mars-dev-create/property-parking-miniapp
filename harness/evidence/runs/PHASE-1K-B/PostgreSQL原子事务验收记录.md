# Phase 1K-B PostgreSQL 原子治理事务验收记录

> 验收日期：2026-08-06
> 测试文件：`backend/tests/test_governed_action_gateway.py`
> 任务数据库：`property_parking_phase_1k_a`

## 执行结果

```text
pytest -vv tests/test_governed_action_gateway.py  PASS：2 passed
backend pytest（默认无任务库）                  PASS：44 passed / 21 skipped
./scripts/verify.sh --quick                     PASS
```

## 验收事实

1. 受控租户名称 versioned mutation、append-only 审计、成功幂等响应和 pending Outbox 在同一事务提交。
2. 相同用户/动作/幂等键与相同指纹重放已有响应，不再次执行 mutation，不增加审计或 Outbox。
3. 相同幂等键修改请求指纹返回冲突。
4. mutation 回调抛出异常时，业务字段、processing 幂等记录、审计和 Outbox 全部回滚。
5. expected version 不匹配时抛出版本冲突，治理事实不落库。
6. response/audit/outbox 中出现 access token 等敏感键时拒绝整个事务。
7. adapter 在写入前锁定 active actor，并重新确认 active tenant 及同 tenant/user 的 active member；dedup key 使用 tenant、actor、action 和幂等键的 SHA-256。

## 安全边界

- 测试只使用虚构物业、小区、用户和 UUID。
- 数据库连接串来自环境变量，凭证中不保存密码或完整 URL。
- 未开放 HTTP API、未启动 worker、未发送真实通知、未连接共享或生产环境。
