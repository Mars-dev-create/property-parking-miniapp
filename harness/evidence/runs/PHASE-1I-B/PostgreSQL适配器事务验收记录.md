# Phase 1I-B PostgreSQL Adapter 事务验收记录

> 执行日期：2026-08-06
>
> 环境：本机 Docker PostgreSQL 16，任务专用临时数据库 `property_parking_phase1ib`
>
> 数据：仅使用随机 UUID 和虚构物业/小区名称，验收后删除临时数据库

## 验收场景

1. 正常初始化同时创建 tenant、community、group、OWNER member、trial subscription、用户默认作用域、会话作用域和 idempotency record。
2. 相同幂等键和请求返回首次结果，不新增第二套工作区。
3. 相同幂等键但请求内容变化时拒绝。
4. 无效 session 时事务回滚，不留下 tenant、subscription 或 idempotency record。
5. 同一用户使用不同幂等键并发初始化时，只允许一次成功。

## 执行结果

```text
Running upgrade  -> 20260804_0001, Create identity and organization schema.
Running upgrade 20260804_0001 -> 20260806_0002, Add workspace initialization persistence schema.
...                                                                      [100%]
3 passed
```

## 结论

- 原子创建：通过。
- 幂等重放与请求冲突：通过。
- 无效会话回滚：通过。
- 同用户并发串行化：通过。
- 测试数据库清理：通过。
- 真实凭据和个人数据：未写入凭证。

本阶段尚未开放 HTTP API，因此使用真实 PostgreSQL 事务与查询断言作为验收凭证；Phase 1I-C 开放接口后补充完整请求/响应记录。
