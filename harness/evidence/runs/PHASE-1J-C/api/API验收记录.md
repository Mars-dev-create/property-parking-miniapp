# Phase 1J-C 邀请码 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_invitation_api.py
```

共记录 **17** 次 API 请求。

## API-01 未登录创建群组被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/groups`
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
  "name": "未登录群组",
  "reason": ""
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

## API-02 负责人登录取得未绑定会话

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

## API-03 负责人初始化物业工作区

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`201`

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
  "community_name": "虚构邀请 API 小区",
  "tenant_name": "虚构邀请 API 物业"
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
    "trial_ends_at": "2026-11-19T17:23:53.984614Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:53.984614Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-04 负责人创建群组并获得唯一限时邀请码

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/groups`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-10>"
}
```

### 请求内容

```json
{
  "name": "虚构邀请 API 群组",
  "reason": "验收"
}
```

### 响应内容

```json
{
  "data": {
    "active_invitation_count": 1,
    "active_member_count": 1,
    "can_delete": true,
    "community_id": "<generated-uuid-04>",
    "community_name": "虚构邀请 API 小区",
    "default_role_code": "SECURITY_CLEANER",
    "default_role_name": "保洁/保安",
    "group_id": "<generated-uuid-09>",
    "idempotency_replayed": false,
    "invite_code": "<redacted:invitation_code>",
    "invite_code_expires_at": "2026-10-21T17:23:54.142186Z",
    "invite_code_max_uses": 20,
    "invite_code_used_count": 0,
    "invite_expires_in_hours": 24,
    "invite_max_uses": 20,
    "is_group_owner": true,
    "is_owner_group": false,
    "name": "虚构邀请 API 群组",
    "owner_display_name": null,
    "resources": {
      "all_community": false,
      "building_ids": [],
      "parking_ledger_ids": [],
      "shop_ids": []
    },
    "status": "active",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-05 缺少幂等键重新生成邀请码被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/groups/7b7dfe49-ce25-4f32-bab6-56c3813ae713/invite-code/regenerate`
- 响应状态码：`400`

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

## API-06 邀请码安全配置不可用时受控失败

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/groups/7b7dfe49-ce25-4f32-bab6-56c3813ae713/invite-code/regenerate`
- 响应状态码：`503`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-11>"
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
    "code": "INTERNAL_ERROR",
    "details": {},
    "message": "邀请码安全配置暂时不可用",
    "request_id": "<request-id>"
  }
}
```

## API-07 待加入成员登录取得未绑定会话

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
      "id": "<generated-uuid-12>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 不存在的邀请码被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/invites/actions/accept`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-13>"
}
```

### 请求内容

```json
{
  "code": "<redacted:code>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "邀请码或目标群组不可用",
    "request_id": "<request-id>"
  }
}
```

## API-09 有效邀请码原子加入最低权限成员

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/invites/actions/accept`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-16>"
}
```

### 请求内容

```json
{
  "code": "<redacted:code>"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-04>",
    "group_id": "<generated-uuid-09>",
    "idempotency_replayed": false,
    "invitation_id": "<generated-uuid-14>",
    "invitation_status": "active",
    "max_uses": 20,
    "membership_id": "<generated-uuid-15>",
    "role_code": "SECURITY_CLEANER",
    "tenant_id": "<generated-uuid-03>",
    "used_count": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-10 接受邀请码幂等重放不重复计数

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/invites/actions/accept`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-16>"
}
```

### 请求内容

```json
{
  "code": "<redacted:code>"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-04>",
    "group_id": "<generated-uuid-09>",
    "idempotency_replayed": true,
    "invitation_id": "<generated-uuid-14>",
    "invitation_status": "active",
    "max_uses": 20,
    "membership_id": "<generated-uuid-15>",
    "role_code": "SECURITY_CLEANER",
    "tenant_id": "<generated-uuid-03>",
    "used_count": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-11 最低权限成员不能重新生成邀请码

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/groups/7b7dfe49-ce25-4f32-bab6-56c3813ae713/invite-code/regenerate`
- 响应状态码：`403`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-17>"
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
    "code": "PERMISSION_DENIED",
    "details": {
      "authorization_stage": "permission",
      "entitlement_code": "custom_rbac.enabled",
      "permission_code": "member.manage",
      "reason": "permission_required"
    },
    "message": "当前角色没有群组管理权限",
    "request_id": "<request-id>"
  }
}
```

## API-12 负责人重新生成邀请码并撤销旧码

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/groups/7b7dfe49-ce25-4f32-bab6-56c3813ae713/invite-code/regenerate`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-18>"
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
    "code": "<redacted:invitation_code>",
    "created_at": "2026-10-20T17:23:54.653015Z",
    "expires_at": "<timestamp>",
    "group_id": "<generated-uuid-09>",
    "max_uses": 20,
    "status": "active",
    "used_count": 0
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-13 第三名用户登录验证旧邀请码状态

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
      "id": "<generated-uuid-19>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 重新生成后旧邀请码不能加入成员

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/invites/actions/accept`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-20>"
}
```

### 请求内容

```json
{
  "code": "<redacted:code>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "邀请码已撤销",
    "request_id": "<request-id>"
  }
}
```

## API-15 负责人停用当前邀请码

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/groups/7b7dfe49-ce25-4f32-bab6-56c3813ae713/invite-code`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-21>"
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
    "group_id": "<generated-uuid-09>",
    "revoked_at": "2026-10-20T17:23:54.822664Z",
    "status": "revoked"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-16 已停用邀请码不能加入成员

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/invites/actions/accept`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-22>"
}
```

### 请求内容

```json
{
  "code": "<redacted:code>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "邀请码已撤销",
    "request_id": "<request-id>"
  }
}
```

## API-17 加入成功会话绑定服务端作用域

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
      "building.read",
      "parking.read",
      "shop.read"
    ],
    "role_codes": [
      "SECURITY_CLEANER"
    ],
    "session_id": "<generated-uuid-23>",
    "tenant_id": "<generated-uuid-03>",
    "user_id": "<generated-uuid-12>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```
