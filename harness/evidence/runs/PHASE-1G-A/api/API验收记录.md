# Phase 1G-A API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_api_acceptance_evidence.py
```

共记录 **10** 次 API 请求。

## API-01 未登录访问当前会话被拒绝

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/auth/session`
- 响应状态码：`401`

### 请求头

```json
{}
```

### 请求内容

```json
null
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

## API-02 微信临时 code 登录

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
    "consented_at": "2026-08-04T04:00:00+00:00",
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
      "id": "<generated-uuid-01>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-03 读取未绑定作用域的当前会话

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
    "business_date": null,
    "business_year": null,
    "community_id": null,
    "community_timezone": null,
    "expires_at": "<timestamp>",
    "permissions": [],
    "role_codes": [],
    "session_id": "<generated-uuid-02>",
    "tenant_id": null,
    "user_id": "<generated-uuid-01>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-04 查询服务端计算的可用小区作用域

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/auth/session/scopes`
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
  "data": [
    {
      "community_id": "<community-id>",
      "community_name": "验收小区",
      "community_timezone": "Asia/Shanghai",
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
      "tenant_id": "<tenant-id>",
      "tenant_name": "验收物业"
    }
  ],
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-05 绑定无权限小区被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/auth/session/scope`
- 响应状态码：`403`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
{
  "community_id": "<denied-community-id>",
  "tenant_id": "<tenant-id>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "details": {},
    "message": "没有该租户或小区的有效成员权限",
    "request_id": "<request-id>"
  }
}
```

## API-06 绑定已授权租户与小区作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/auth/session/scope`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
{
  "community_id": "<community-id>",
  "tenant_id": "<tenant-id>"
}
```

### 响应内容

```json
{
  "data": {
    "business_date": "2026-10-21",
    "business_year": 2026,
    "community_id": "<community-id>",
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
    "session_id": "<generated-uuid-02>",
    "tenant_id": "<tenant-id>",
    "user_id": "<generated-uuid-01>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-07 刷新并轮换会话令牌

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/auth/refresh`
- 响应状态码：`200`

### 请求头

```json
{}
```

### 请求内容

```json
{
  "refresh_token": "<redacted:refresh_token>"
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
    "session": {
      "business_date": "2026-10-21",
      "business_year": 2026,
      "community_id": "<community-id>",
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
      "session_id": "<generated-uuid-03>",
      "tenant_id": "<tenant-id>",
      "user_id": "<generated-uuid-01>"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 旧访问令牌在刷新后失效

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/auth/session`
- 响应状态码：`401`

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
  "error": {
    "code": "AUTH_REQUIRED",
    "details": {},
    "message": "会话无效或已过期",
    "request_id": "<request-id>"
  }
}
```

## API-09 退出并撤销当前会话

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/auth/logout`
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
    "status": "logged_out"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-10 退出后的访问令牌不可重用

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/auth/session`
- 响应状态码：`401`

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
  "error": {
    "code": "AUTH_REQUIRED",
    "details": {},
    "message": "会话无效或已过期",
    "request_id": "<request-id>"
  }
}
```
