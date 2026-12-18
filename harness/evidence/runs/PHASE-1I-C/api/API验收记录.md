# Phase 1I-C 创建物业 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_workspace_initialization_api.py
```

共记录 **8** 次 API 请求。

## API-01 未登录创建物业被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`401`

### 请求头

```json
{
  "Idempotency-Key": "<generated-uuid-01>"
}
```

### 请求内容

```json
{
  "community_name": " 虚构安心家园一期 ",
  "tenant_name": "  虚构   安心物业  "
}
```

### 响应内容

```json
{
  "error": {
    "code": "AUTH_REQUIRED",
    "details": {},
    "message": "会话无效或已过期",
    "request_id": "<request-id>"
  }
}
```

## API-02 登录并取得未绑定作用域会话

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/auth/wechat/login`
- 响应状态码：`200`

### 请求头

```json
{}
```

### 请求内容

```json
{
  "code": "<redacted:code>",
  "privacy_consent": {
    "agreed": true,
    "consented_at": "2026-08-06T00:00:00+08:00",
    "privacy_policy_version": "2026-08-04-v1",
    "service_terms_version": "2026-08-04-v1"
  }
}
```

### 响应内容

```json
{
  "data": {
    "access_token": "<redacted:access_token>",
    "expires_at": "<timestamp>",
    "refresh_expires_at": "<timestamp>",
    "refresh_token": "<redacted:refresh_token>",
    "user": {
      "id": "<generated-uuid-02>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-03 缺少幂等键被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`400`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
{
  "community_name": " 虚构安心家园一期 ",
  "tenant_name": "  虚构   安心物业  "
}
```

### 响应内容

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "details": [
      {
        "field": "header.Idempotency-Key",
        "message": "Field required",
        "type": "missing"
      }
    ],
    "message": "请求参数校验失败",
    "request_id": "<request-id>"
  }
}
```

## API-04 原子创建物业工作区

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-01>"
}
```

### 请求内容

```json
{
  "community_name": " 虚构安心家园一期 ",
  "tenant_name": "  虚构   安心物业  "
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-04>",
    "group_id": "<generated-uuid-05>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-06>",
    "subscription_id": "<generated-uuid-07>",
    "tenant_id": "<generated-uuid-03>",
    "trial_ends_at": "2026-11-19T17:25:54.614947Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:25:54.614947Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-05 相同幂等键重放首次结果

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-01>"
}
```

### 请求内容

```json
{
  "community_name": " 虚构安心家园一期 ",
  "tenant_name": "  虚构   安心物业  "
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-04>",
    "group_id": "<generated-uuid-05>",
    "idempotency_replayed": true,
    "membership_id": "<generated-uuid-06>",
    "subscription_id": "<generated-uuid-07>",
    "tenant_id": "<generated-uuid-03>",
    "trial_ends_at": "2026-11-19T17:25:54.614947Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:25:54.614947Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-06 相同幂等键不同请求被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-01>"
}
```

### 请求内容

```json
{
  "community_name": "另一个虚构小区",
  "tenant_name": "另一家虚构物业"
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "幂等键已用于不同的创建请求",
    "request_id": "<request-id>"
  }
}
```

## API-07 已初始化用户不能创建第二套工作区

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-08>"
}
```

### 请求内容

```json
{
  "community_name": "第二个虚构小区",
  "tenant_name": "第二家虚构物业"
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "当前用户已经完成物业初始化",
    "request_id": "<request-id>"
  }
}
```

## API-08 当前会话已绑定新工作区作用域

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/auth/session`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
null
```

### 响应内容

```json
{
  "data": {
    "business_date": "2026-10-21",
    "business_year": 2026,
    "community_id": "<generated-uuid-04>",
    "community_timezone": "Asia/Shanghai",
    "expires_at": "<timestamp>",
    "permissions": [
      "building.delete",
      "building.read",
      "building.write",
      "community.manage",
      "export.execute",
      "member.manage",
      "parking.delete",
      "parking.read",
      "parking.write",
      "parking_fee.record",
      "property_fee.record",
      "room_feature.read",
      "room_feature.statistics",
      "room_feature.write",
      "shop.delete",
      "shop.read",
      "shop.write",
      "shop_fee.record",
      "statistics.read",
      "utility_fee.write"
    ],
    "role_codes": [
      "OWNER"
    ],
    "session_id": "<generated-uuid-09>",
    "tenant_id": "<generated-uuid-03>",
    "user_id": "<generated-uuid-02>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```
