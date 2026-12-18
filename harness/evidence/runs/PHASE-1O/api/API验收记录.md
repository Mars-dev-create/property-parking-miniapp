# Phase 1O 户号水电费 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_utilities_api.py
```

共记录 **50** 次 API 请求。

## API-01 未登录登记水表被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/35e57ff1-6c88-4e4a-8741-5870e0353afa/utility-meters`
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
  "initial_reading": "100.000",
  "installed_on": "2026-01-01",
  "meter_kind": "fixed",
  "meter_number": "W-001",
  "utility_type": "water"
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

## API-02 负责人登录水电验收作用域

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
    "consented_at": "2026-08-12T09:00:00+08:00",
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

## API-03 创建虚构水电验收物业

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
  "community_name": "虚构水电验收小区",
  "tenant_name": "虚构水电验收物业"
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
    "trial_ends_at": "2026-11-19T17:25:45.713928Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:25:45.713928Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-04 预览创建首栋水电验收楼最终结构

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/actions/preview`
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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "水电验收一号楼",
  "numbering_style": "floor_dash_sequence",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "floor_count": 1,
    "non_residential_space_count": 0,
    "preview_fingerprint": "45c1e13a2416a7ba59d04612b5521c6861c7bef87a0fc733c42cef68280c2230",
    "residential_room_count": 1,
    "room_count": 1,
    "special_floor_count": 0,
    "unit_count": 1,
    "unit_floor_count": 1,
    "units": [
      {
        "floors": [
          {
            "floor_label": "1",
            "floor_no": 1,
            "rooms": [
              {
                "display_name": "1-01",
                "room_no": "01"
              }
            ],
            "usage": "residential"
          }
        ],
        "name": "1单元",
        "room_count": 1,
        "unit_no": 1
      }
    ],
    "warnings": []
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-05 创建首栋水电验收楼

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "水电验收一号楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "45c1e13a2416a7ba59d04612b5521c6861c7bef87a0fc733c42cef68280c2230",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "community_id": "<generated-uuid-04>",
    "floor_count": 1,
    "idempotency_replayed": false,
    "name": "水电验收一号楼",
    "room_count": 1,
    "special_floor_count": 0,
    "status": "active",
    "tenant_id": "<generated-uuid-03>",
    "unit_count": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-06 启用首栋水电验收楼

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/000a9d9a-ef25-430c-b066-ab34f121c76b/actions/activate`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-11>"
}
```

### 请求内容

```json
{
  "version": 1
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "请求的资源不存在",
    "request_id": "<request-id>"
  }
}
```

## API-07 预览创建第二栋用于范围拒绝最终结构

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/actions/preview`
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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "水电验收二号楼",
  "numbering_style": "floor_dash_sequence",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "floor_count": 1,
    "non_residential_space_count": 0,
    "preview_fingerprint": "e00492904b3cc2bd4bb24f2f6f7e7ced6d819031230d580d12f4204bcbcfd11b",
    "residential_room_count": 1,
    "room_count": 1,
    "special_floor_count": 0,
    "unit_count": 1,
    "unit_floor_count": 1,
    "units": [
      {
        "floors": [
          {
            "floor_label": "1",
            "floor_no": 1,
            "rooms": [
              {
                "display_name": "1-01",
                "room_no": "01"
              }
            ],
            "usage": "residential"
          }
        ],
        "name": "1单元",
        "room_count": 1,
        "unit_no": 1
      }
    ],
    "warnings": []
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 创建第二栋用于范围拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
- 响应状态码：`201`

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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "水电验收二号楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "e00492904b3cc2bd4bb24f2f6f7e7ced6d819031230d580d12f4204bcbcfd11b",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-12>",
    "community_id": "<generated-uuid-04>",
    "floor_count": 1,
    "idempotency_replayed": false,
    "name": "水电验收二号楼",
    "room_count": 1,
    "special_floor_count": 0,
    "status": "active",
    "tenant_id": "<generated-uuid-03>",
    "unit_count": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-09 启用第二栋用于范围拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/e611cf10-8a70-4a10-858b-8648523dd54d/actions/activate`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-14>"
}
```

### 请求内容

```json
{
  "version": 1
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "请求的资源不存在",
    "request_id": "<request-id>"
  }
}
```

## API-10 保洁保安没有水电写权限

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-meters`
- 响应状态码：`403`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-15>"
}
```

### 请求内容

```json
{
  "initial_reading": "100.000",
  "installed_on": "2026-01-01",
  "meter_kind": "fixed",
  "meter_number": "W-001",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "details": {
      "authorization_stage": "permission",
      "entitlement_code": "building.enabled",
      "permission_code": "utility_fee.write",
      "reason": "permission_required"
    },
    "message": "当前角色没有水电费操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-11 保洁保安不能预检单元批量登记表计

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-preview`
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
  "installed_on": "2026-01-01",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "details": {
      "authorization_stage": "permission",
      "entitlement_code": "building.enabled",
      "permission_code": "utility_fee.write",
      "reason": "permission_required"
    },
    "message": "当前角色没有水电费操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-12 保洁保安不能预检单元批量抄表

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-preview`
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
  "billing_month": 8,
  "billing_year": 2026,
  "due_date": "2026-08-31",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "details": {
      "authorization_stage": "permission",
      "entitlement_code": "building.enabled",
      "permission_code": "utility_fee.write",
      "reason": "permission_required"
    },
    "message": "当前角色没有水电费操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-13 为户号登记当前水表

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-meters`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-18>"
}
```

### 请求内容

```json
{
  "initial_reading": "100.000",
  "installed_on": "2026-01-01",
  "meter_kind": "fixed",
  "meter_number": "W-001",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "data": {
    "deactivated_at": null,
    "idempotency_replayed": false,
    "initial_reading": "100.000",
    "installed_on": "2026-01-01",
    "meter_id": "<generated-uuid-16>",
    "meter_kind": "fixed",
    "meter_number": "W-001",
    "parking_space_id": null,
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "status": "active",
    "utility_type": "water",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 相同幂等键重放不重复创建水表

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-meters`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-18>"
}
```

### 请求内容

```json
{
  "initial_reading": "100.000",
  "installed_on": "2026-01-01",
  "meter_kind": "fixed",
  "meter_number": "W-001",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "data": {
    "deactivated_at": null,
    "idempotency_replayed": true,
    "initial_reading": "100.000",
    "installed_on": "2026-01-01",
    "meter_id": "<generated-uuid-16>",
    "meter_kind": "fixed",
    "meter_number": "W-001",
    "parking_space_id": null,
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "status": "active",
    "utility_type": "water",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-15 同户号重复有效水表被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-meters`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-19>"
}
```

### 请求内容

```json
{
  "initial_reading": "100.000",
  "installed_on": "2026-01-01",
  "meter_kind": "fixed",
  "meter_number": "W-002",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "room_id",
        "utility_type",
        "billing_period"
      ]
    },
    "message": "当前户号已存在相同类型的有效表计或相同月份记录",
    "request_id": "<request-id>"
  }
}
```

## API-16 预检单元电表批量初始化范围

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-preview`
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
  "installed_on": "2026-01-01",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "can_create": true,
    "existing_meter_count": 0,
    "inactive_room_count": 0,
    "installed_on": "2026-01-01",
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "ready",
        "existing_meter_id": null,
        "existing_meter_number": null,
        "floor_no": 1,
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "preview_token": "700b1e8b4ca050dcaf60ffecca3b2cd6755e111986850dcbe1a43b57fbb4e5c8",
    "ready_count": 1,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-17 户号版本变化使表计批量预检令牌失效

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-create`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-21>"
}
```

### 请求内容

```json
{
  "entries": [
    {
      "initial_reading": "50.000",
      "meter_number": "E-STALE",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "installed_on": "2026-01-01",
  "preview_token": "700b1e8b4ca050dcaf60ffecca3b2cd6755e111986850dcbe1a43b57fbb4e5c8",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "details": {},
    "message": "批量范围、表计、读数基线或记录状态已变化，请重新预检后再提交",
    "request_id": "<request-id>"
  }
}
```

## API-18 重新预检单元电表批量初始化范围

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-preview`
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
  "installed_on": "2026-01-01",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "can_create": true,
    "existing_meter_count": 0,
    "inactive_room_count": 0,
    "installed_on": "2026-01-01",
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "ready",
        "existing_meter_id": null,
        "existing_meter_number": null,
        "floor_no": 1,
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "preview_token": "d861740168a052cbadf208afaffe18fd4010331000f9c3f40229997753ace774",
    "ready_count": 1,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-19 原子批量初始化单元电表

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-create`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-24>"
}
```

### 请求内容

```json
{
  "entries": [
    {
      "initial_reading": "50.000",
      "meter_number": " E-001 ",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "installed_on": "2026-01-01",
  "preview_token": "d861740168a052cbadf208afaffe18fd4010331000f9c3f40229997753ace774",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "created_count": 1,
    "idempotency_replayed": false,
    "installed_on": "2026-01-01",
    "items": [
      {
        "initial_reading": "50.000",
        "meter_id": "<generated-uuid-23>",
        "meter_number": "E-001",
        "room_id": "<generated-uuid-17>"
      }
    ],
    "operation_id": "<generated-uuid-22>",
    "unit_id": "<generated-uuid-20>",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-20 相同幂等键重放不重复批量初始化表计

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-create`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-24>"
}
```

### 请求内容

```json
{
  "entries": [
    {
      "initial_reading": "50.000",
      "meter_number": " E-001 ",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "installed_on": "2026-01-01",
  "preview_token": "d861740168a052cbadf208afaffe18fd4010331000f9c3f40229997753ace774",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "created_count": 1,
    "idempotency_replayed": true,
    "installed_on": "2026-01-01",
    "items": [
      {
        "initial_reading": "50.000",
        "meter_id": "<generated-uuid-23>",
        "meter_number": "E-001",
        "room_id": "<generated-uuid-17>"
      }
    ],
    "operation_id": "<generated-uuid-22>",
    "unit_id": "<generated-uuid-20>",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-21 批量初始化后预检明确显示已有表计

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-preview`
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
  "installed_on": "2026-01-01",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "can_create": false,
    "existing_meter_count": 1,
    "inactive_room_count": 0,
    "installed_on": "2026-01-01",
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "existing_meter",
        "existing_meter_id": "<generated-uuid-23>",
        "existing_meter_number": "E-001",
        "floor_no": 1,
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "preview_token": "cda70d8d2828a5a6ef5c7233a279fe3878730f0fb675eed081bd81d36087191e",
    "ready_count": 0,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-22 预检单元八月批量电表读数

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-preview`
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
  "billing_month": 8,
  "billing_year": 2026,
  "due_date": "2026-08-31",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "billing_month": 8,
    "billing_year": 2026,
    "building_id": "<generated-uuid-09>",
    "can_create": true,
    "due_date": "2026-08-31",
    "existing_record_count": 0,
    "inactive_room_count": 0,
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "ready",
        "existing_reading_status": null,
        "existing_record_id": null,
        "floor_no": 1,
        "latest_billing_month": null,
        "latest_billing_year": null,
        "meter_id": "<generated-uuid-23>",
        "meter_number": "E-001",
        "previous_reading": "50.000",
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "missing_meter_count": 0,
    "period_not_newer_count": 0,
    "preview_token": "c68856c3c89983126f14ecb14be4f308b0d710e967f9ed7d55da9ba154bb57cd",
    "ready_count": 1,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "unit_price": "0.8000",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-23 批量抄表任一读数倒退时整批拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-create`
- 响应状态码：`422`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-25>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "due_date": "2026-08-31",
  "entries": [
    {
      "current_reading": "49.999",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "preview_token": "c68856c3c89983126f14ecb14be4f308b0d710e967f9ed7d55da9ba154bb57cd",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "BUSINESS_RULE_VIOLATION",
    "details": {},
    "message": "本期读数不能小于上期读数；如已换表，请使用换表流程",
    "request_id": "<request-id>"
  }
}
```

## API-24 原子批量录入单元电表读数并立即生效

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-create`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-28>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "due_date": "2026-08-31",
  "entries": [
    {
      "current_reading": "55.000",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "preview_token": "c68856c3c89983126f14ecb14be4f308b0d710e967f9ed7d55da9ba154bb57cd",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "billing_month": 8,
    "billing_year": 2026,
    "created_count": 1,
    "idempotency_replayed": false,
    "items": [
      {
        "amount_payable": "4.00",
        "current_reading": "55.000",
        "previous_reading": "50.000",
        "reading_status": "issued",
        "record_id": "<generated-uuid-27>",
        "room_id": "<generated-uuid-17>",
        "usage_amount": "5.000"
      }
    ],
    "operation_id": "<generated-uuid-26>",
    "unit_id": "<generated-uuid-20>",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-25 相同幂等键重放不重复批量创建读数

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-create`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-28>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "due_date": "2026-08-31",
  "entries": [
    {
      "current_reading": "55.000",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "preview_token": "c68856c3c89983126f14ecb14be4f308b0d710e967f9ed7d55da9ba154bb57cd",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "billing_month": 8,
    "billing_year": 2026,
    "created_count": 1,
    "idempotency_replayed": true,
    "items": [
      {
        "amount_payable": "4.00",
        "current_reading": "55.000",
        "previous_reading": "50.000",
        "reading_status": "issued",
        "record_id": "<generated-uuid-27>",
        "room_id": "<generated-uuid-17>",
        "usage_amount": "5.000"
      }
    ],
    "operation_id": "<generated-uuid-26>",
    "unit_id": "<generated-uuid-20>",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-26 预检九月批量电表读数并冻结读数基线

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-preview`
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
  "billing_month": 9,
  "billing_year": 2026,
  "due_date": "2026-09-30",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "billing_month": 9,
    "billing_year": 2026,
    "building_id": "<generated-uuid-09>",
    "can_create": true,
    "due_date": "2026-09-30",
    "existing_record_count": 0,
    "inactive_room_count": 0,
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "ready",
        "existing_reading_status": null,
        "existing_record_id": null,
        "floor_no": 1,
        "latest_billing_month": 8,
        "latest_billing_year": 2026,
        "meter_id": "<generated-uuid-23>",
        "meter_number": "E-001",
        "previous_reading": "55.000",
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "missing_meter_count": 0,
    "period_not_newer_count": 0,
    "preview_token": "2e8f2cd9ed53fb9d5905699bd0d2a0b12889a584ff183168b1429d52efaf1621",
    "ready_count": 1,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "unit_price": "0.8000",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-27 过期批量抄表令牌被版本冲突拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-create`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-29>"
}
```

### 请求内容

```json
{
  "billing_month": 9,
  "billing_year": 2026,
  "due_date": "2026-09-30",
  "entries": [
    {
      "current_reading": "60.000",
      "room_id": "<generated-uuid-17>"
    }
  ],
  "preview_token": "2e8f2cd9ed53fb9d5905699bd0d2a0b12889a584ff183168b1429d52efaf1621",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "details": {},
    "message": "批量范围、表计、读数基线或记录状态已变化，请重新预检后再提交",
    "request_id": "<request-id>"
  }
}
```

## API-28 批量结算预检路由已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-finalize-preview`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "请求的资源不存在",
    "request_id": "<request-id>"
  }
}
```

## API-29 批量结算路由已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-finalize`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-30>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "preview_token": "0000000000000000000000000000000000000000000000000000000000000000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "请求的资源不存在",
    "request_id": "<request-id>"
  }
}
```

## API-30 录入八月水表读数并立即生效

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-records`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-32>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "current_reading": "112.345",
  "due_date": "2026-08-31",
  "unit_price": "3.5000",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "data": {
    "amount_paid": "0.00",
    "amount_payable": "43.21",
    "billing_month": 8,
    "billing_year": 2026,
    "current_reading": "112.345",
    "due_date": "2026-08-31",
    "idempotency_replayed": false,
    "issued_at": "2026-10-20T17:25:47.628630Z",
    "meter_id": "<generated-uuid-16>",
    "outstanding_amount": "43.21",
    "parking_space_id": null,
    "payment_status": "unpaid",
    "previous_reading": "100.000",
    "pricing_snapshot": {
      "method": "flat",
      "rounding": "half_up_cent",
      "unit_price": "3.5000",
      "usage_amount": "12.345",
      "version": 1
    },
    "reading_status": "issued",
    "record_id": "<generated-uuid-31>",
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "supersedes_id": null,
    "unit_price": "3.5000",
    "usage_amount": "12.345",
    "utility_type": "water",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-31 同户号同类型同月份重复记录被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-records`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-33>"
}
```

### 请求内容

```json
{
  "billing_month": 8,
  "billing_year": 2026,
  "current_reading": "112.345",
  "due_date": "2026-08-31",
  "unit_price": "3.5000",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "room_id",
        "utility_type",
        "billing_period"
      ]
    },
    "message": "当前户号已存在相同类型的有效表计或相同月份记录",
    "request_id": "<request-id>"
  }
}
```

## API-32 伪造 PNG 的水电缴费凭证被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/payment-proofs`
- 响应状态码：`422`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-34>"
}
```

### 请求内容

```json
{
  "file": {
    "content_type": "image/png",
    "filename": "invalid.png",
    "size_bytes": 9
  }
}
```

### 响应内容

```json
{
  "error": {
    "code": "BUSINESS_RULE_VIOLATION",
    "details": {},
    "message": "文件内容与声明类型不一致",
    "request_id": "<request-id>"
  }
}
```

## API-33 按住宅水电记录上传真实缴费凭证

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/payment-proofs`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-36>"
}
```

### 请求内容

```json
{
  "file": {
    "content_type": "image/png",
    "filename": "utility-receipt.png",
    "size_bytes": 70
  }
}
```

### 响应内容

```json
{
  "data": {
    "content_type": "image/png",
    "created_at": "2026-10-20T17:25:45.627343Z",
    "idempotency_replayed": false,
    "original_name": "utility-receipt.png",
    "proof_file_id": "<generated-uuid-35>",
    "sha256": "aa7bb0431aaeb198a77c26a14fe6dd714a75e4d7db94e3e1238a1fdcbfe1f8d4",
    "size_bytes": 70
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-34 登记八月水费部分缴费

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/actions/record-payment`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-38>"
}
```

### 请求内容

```json
{
  "amount": "10.00",
  "method": "cash",
  "paid_at": "2026-08-12T12:30:00+08:00",
  "proof_file_id": "<generated-uuid-35>",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "idempotency_replayed": false,
    "payment": {
      "amount": "10.00",
      "method": "cash",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-08-12T12:30:00+08:00",
      "payment_id": "<generated-uuid-37>",
      "proof_file_id": "<generated-uuid-35>",
      "reason": null,
      "reverses_payment_id": null,
      "source": "manual",
      "status": "succeeded",
      "utility_record_id": "<generated-uuid-31>",
      "version": 1
    },
    "record": {
      "amount_paid": "10.00",
      "amount_payable": "43.21",
      "billing_month": 8,
      "billing_year": 2026,
      "current_reading": "112.345",
      "due_date": "2026-08-31",
      "issued_at": "2026-10-20T17:25:47.628630Z",
      "meter_id": "<generated-uuid-16>",
      "outstanding_amount": "33.21",
      "parking_space_id": null,
      "payment_status": "partially_paid",
      "previous_reading": "100.000",
      "pricing_snapshot": {
        "method": "flat",
        "rounding": "half_up_cent",
        "unit_price": "3.5000",
        "usage_amount": "12.345",
        "version": 1
      },
      "reading_status": "issued",
      "record_id": "<generated-uuid-31>",
      "room_id": "<generated-uuid-17>",
      "shop_id": null,
      "supersedes_id": null,
      "unit_price": "3.5000",
      "usage_amount": "12.345",
      "utility_type": "water",
      "version": 2
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-35 按住宅水电权限读取已绑定缴费凭证

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/utility-payment-proofs/7dbd7a05-c729-4267-aee6-39270d120ef2/content`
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
  "content_type": "image/png",
  "sha256": "aa7bb0431aaeb198a77c26a14fe6dd714a75e4d7db94e3e1238a1fdcbfe1f8d4",
  "size_bytes": 70
}
```

## API-36 存在实缴的水电记录不能直接更正

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/actions/correct`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-39>"
}
```

### 请求内容

```json
{
  "current_reading": "113.000",
  "due_date": "2026-08-31",
  "reason": "缴费后尝试覆盖",
  "unit_price": "3.5000",
  "version": 2
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "当前水电记录状态不允许执行该操作",
    "request_id": "<request-id>"
  }
}
```

## API-37 查询水电缴费流水

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/payments`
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
    "items": [
      {
        "amount": "10.00",
        "method": "cash",
        "operator_member_id": "<generated-uuid-06>",
        "paid_at": "2026-08-12T04:30:00Z",
        "payment_id": "<generated-uuid-37>",
        "proof_file_id": "<generated-uuid-35>",
        "reason": null,
        "reverses_payment_id": null,
        "source": "manual",
        "status": "succeeded",
        "utility_record_id": "<generated-uuid-31>",
        "version": 1
      }
    ],
    "total": 1,
    "utility_record_id": "<generated-uuid-31>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-38 只读角色可查看住宅水电缴费流水

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/payments`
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
    "items": [
      {
        "amount": "10.00",
        "method": "cash",
        "operator_member_id": "<generated-uuid-06>",
        "paid_at": "2026-08-12T04:30:00Z",
        "payment_id": "<generated-uuid-37>",
        "proof_file_id": "<generated-uuid-35>",
        "reason": null,
        "reverses_payment_id": null,
        "source": "manual",
        "status": "succeeded",
        "utility_record_id": "<generated-uuid-31>",
        "version": 1
      }
    ],
    "total": 1,
    "utility_record_id": "<generated-uuid-31>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-39 冲正八月水费部分缴费

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-payments/4b0aac73-6918-42f4-b61c-e15a76ec1ab6/actions/reverse`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-41>"
}
```

### 请求内容

```json
{
  "bill_version": 2,
  "reason": "现金登记金额有误"
}
```

### 响应内容

```json
{
  "data": {
    "idempotency_replayed": false,
    "payment": {
      "amount": "-10.00",
      "method": "cash",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-10-20T17:25:48.400443Z",
      "payment_id": "<generated-uuid-40>",
      "proof_file_id": null,
      "reason": "现金登记金额有误",
      "reverses_payment_id": "<generated-uuid-37>",
      "source": "reversal",
      "status": "succeeded",
      "utility_record_id": "<generated-uuid-31>",
      "version": 1
    },
    "record": {
      "amount_paid": "0.00",
      "amount_payable": "43.21",
      "billing_month": 8,
      "billing_year": 2026,
      "current_reading": "112.345",
      "due_date": "2026-08-31",
      "issued_at": "2026-10-20T17:25:47.628630Z",
      "meter_id": "<generated-uuid-16>",
      "outstanding_amount": "43.21",
      "parking_space_id": null,
      "payment_status": "unpaid",
      "previous_reading": "100.000",
      "pricing_snapshot": {
        "method": "flat",
        "rounding": "half_up_cent",
        "unit_price": "3.5000",
        "usage_amount": "12.345",
        "version": 1
      },
      "reading_status": "issued",
      "record_id": "<generated-uuid-31>",
      "room_id": "<generated-uuid-17>",
      "shop_id": null,
      "supersedes_id": null,
      "unit_price": "3.5000",
      "usage_amount": "12.345",
      "utility_type": "water",
      "version": 3
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-40 读数就地编辑路由已下线返回 404

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-42>"
}
```

### 请求内容

```json
{
  "current_reading": "113.000",
  "version": 3
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "请求的资源不存在",
    "request_id": "<request-id>"
  }
}
```

## API-41 已生效读数创建更正版本并保留原记录

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-records/3108224a-cc23-4d81-a36f-629bc1801bb9/actions/correct`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-44>"
}
```

### 请求内容

```json
{
  "current_reading": "113.000",
  "due_date": "2026-08-31",
  "reason": "抄表数字录入错误",
  "unit_price": "3.5000",
  "version": 3
}
```

### 响应内容

```json
{
  "data": {
    "amount_paid": "0.00",
    "amount_payable": "45.50",
    "billing_month": 8,
    "billing_year": 2026,
    "current_reading": "113.000",
    "due_date": "2026-08-31",
    "idempotency_replayed": false,
    "issued_at": "2026-10-20T17:25:48.481952Z",
    "meter_id": "<generated-uuid-16>",
    "outstanding_amount": "45.50",
    "parking_space_id": null,
    "payment_status": "unpaid",
    "previous_reading": "100.000",
    "pricing_snapshot": {
      "method": "flat",
      "rounding": "half_up_cent",
      "unit_price": "3.5000",
      "usage_amount": "13.000",
      "version": 1
    },
    "reading_status": "issued",
    "record_id": "<generated-uuid-43>",
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "supersedes_id": "<generated-uuid-31>",
    "unit_price": "3.5000",
    "usage_amount": "13.000",
    "utility_type": "water",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-42 换表保留旧表终止和新表初始读数

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-meters/24516c3e-93b8-4932-9bcd-5eb27abbff34/actions/replace`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-47>"
}
```

### 请求内容

```json
{
  "new_initial_reading": "0.000",
  "new_meter_number": "W-NEW-001",
  "old_final_reading": "113.000",
  "reason": "旧表损坏更换",
  "replaced_at": "2026-08-12T12:00:00+08:00",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "idempotency_replayed": false,
    "new_initial_reading": "0.000",
    "new_meter": {
      "deactivated_at": null,
      "initial_reading": "0.000",
      "installed_on": "2026-08-12",
      "meter_id": "<generated-uuid-46>",
      "meter_kind": "fixed",
      "meter_number": "W-NEW-001",
      "parking_space_id": null,
      "room_id": "<generated-uuid-17>",
      "shop_id": null,
      "status": "active",
      "utility_type": "water",
      "version": 1
    },
    "old_final_reading": "113.000",
    "old_meter": {
      "deactivated_at": "2026-08-12T12:00:00+08:00",
      "initial_reading": "100.000",
      "installed_on": "2026-01-01",
      "meter_id": "<generated-uuid-16>",
      "meter_kind": "fixed",
      "meter_number": "W-001",
      "parking_space_id": null,
      "room_id": "<generated-uuid-17>",
      "shop_id": null,
      "status": "inactive",
      "utility_type": "water",
      "version": 2
    },
    "reason": "旧表损坏更换",
    "replaced_at": "2026-08-12T12:00:00+08:00",
    "replacement_id": "<generated-uuid-45>"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-43 把换表后的在用水表改为业主表

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/utility-meters/31331e0e-1fde-45a4-b239-2c146c2ece58/actions/set-kind`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-48>"
}
```

### 请求内容

```json
{
  "meter_kind": "manual",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "deactivated_at": null,
    "idempotency_replayed": false,
    "initial_reading": "0.000",
    "installed_on": "2026-08-12",
    "meter_id": "<generated-uuid-46>",
    "meter_kind": "manual",
    "meter_number": "W-NEW-001",
    "parking_space_id": null,
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "status": "active",
    "utility_type": "water",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-44 换表后九月读数使用新表初始读数

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-records`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-50>"
}
```

### 请求内容

```json
{
  "billing_month": 9,
  "billing_year": 2026,
  "current_reading": "5.500",
  "due_date": "2026-09-30",
  "unit_price": "3.6000",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "data": {
    "amount_paid": "0.00",
    "amount_payable": "19.80",
    "billing_month": 9,
    "billing_year": 2026,
    "current_reading": "5.500",
    "due_date": "2026-09-30",
    "idempotency_replayed": false,
    "issued_at": "2026-10-20T17:25:48.732397Z",
    "meter_id": "<generated-uuid-46>",
    "outstanding_amount": "19.80",
    "parking_space_id": null,
    "payment_status": "unpaid",
    "previous_reading": "0.000",
    "pricing_snapshot": {
      "method": "flat",
      "rounding": "half_up_cent",
      "unit_price": "3.6000",
      "usage_amount": "5.500",
      "version": 1
    },
    "reading_status": "issued",
    "record_id": "<generated-uuid-49>",
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "supersedes_id": null,
    "unit_price": "3.6000",
    "usage_amount": "5.500",
    "utility_type": "water",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-45 水电工可查看已分配楼栋户号水电记录

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/cc65a164-beb9-429d-b2e1-5e53f5a86f15/utility-records`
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
    "items": [
      {
        "amount_paid": "0.00",
        "amount_payable": "19.80",
        "billing_month": 9,
        "billing_year": 2026,
        "current_reading": "5.500",
        "due_date": "2026-09-30",
        "issued_at": "2026-10-20T17:25:48.732397Z",
        "meter_id": "<generated-uuid-46>",
        "outstanding_amount": "19.80",
        "parking_space_id": null,
        "payment_status": "unpaid",
        "previous_reading": "0.000",
        "pricing_snapshot": {
          "method": "flat",
          "rounding": "half_up_cent",
          "unit_price": "3.6000",
          "usage_amount": "5.500",
          "version": 1
        },
        "reading_status": "issued",
        "record_id": "<generated-uuid-49>",
        "room_id": "<generated-uuid-17>",
        "shop_id": null,
        "supersedes_id": null,
        "unit_price": "3.6000",
        "usage_amount": "5.500",
        "utility_type": "water",
        "version": 1
      },
      {
        "amount_paid": "0.00",
        "amount_payable": "45.50",
        "billing_month": 8,
        "billing_year": 2026,
        "current_reading": "113.000",
        "due_date": "2026-08-31",
        "issued_at": "2026-10-20T17:25:48.481952Z",
        "meter_id": "<generated-uuid-16>",
        "outstanding_amount": "45.50",
        "parking_space_id": null,
        "payment_status": "unpaid",
        "previous_reading": "100.000",
        "pricing_snapshot": {
          "method": "flat",
          "rounding": "half_up_cent",
          "unit_price": "3.5000",
          "usage_amount": "13.000",
          "version": 1
        },
        "reading_status": "issued",
        "record_id": "<generated-uuid-43>",
        "room_id": "<generated-uuid-17>",
        "shop_id": null,
        "supersedes_id": "<generated-uuid-31>",
        "unit_price": "3.5000",
        "usage_amount": "13.000",
        "utility_type": "water",
        "version": 1
      },
      {
        "amount_paid": "0.00",
        "amount_payable": "4.00",
        "billing_month": 8,
        "billing_year": 2026,
        "current_reading": "55.000",
        "due_date": "2026-08-31",
        "issued_at": "2026-10-20T17:25:47.354380Z",
        "meter_id": "<generated-uuid-23>",
        "outstanding_amount": "4.00",
        "parking_space_id": null,
        "payment_status": "unpaid",
        "previous_reading": "50.000",
        "pricing_snapshot": {
          "method": "flat",
          "rounding": "half_up_cent",
          "unit_price": "0.8000",
          "usage_amount": "5.000",
          "version": 1
        },
        "reading_status": "issued",
        "record_id": "<generated-uuid-27>",
        "room_id": "<generated-uuid-17>",
        "shop_id": null,
        "supersedes_id": null,
        "unit_price": "0.8000",
        "usage_amount": "5.000",
        "utility_type": "electricity",
        "version": 2
      },
      {
        "amount_paid": "0.00",
        "amount_payable": "43.21",
        "billing_month": 8,
        "billing_year": 2026,
        "current_reading": "112.345",
        "due_date": "2026-08-31",
        "issued_at": "2026-10-20T17:25:47.628630Z",
        "meter_id": "<generated-uuid-16>",
        "outstanding_amount": "43.21",
        "parking_space_id": null,
        "payment_status": "unpaid",
        "previous_reading": "100.000",
        "pricing_snapshot": {
          "method": "flat",
          "rounding": "half_up_cent",
          "unit_price": "3.5000",
          "usage_amount": "12.345",
          "version": 1
        },
        "reading_status": "corrected",
        "record_id": "<generated-uuid-31>",
        "room_id": "<generated-uuid-17>",
        "shop_id": null,
        "supersedes_id": null,
        "unit_price": "3.5000",
        "usage_amount": "12.345",
        "utility_type": "water",
        "version": 4
      }
    ],
    "parking_space_id": null,
    "room_id": "<generated-uuid-17>",
    "shop_id": null,
    "total": 4
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-46 水电工越权到未分配楼栋按资源不可见拒绝

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/8e8e84c5-bc1a-49bb-9d06-a490469c773e/utility-records`
- 响应状态码：`404`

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
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "当前数据范围内不存在该资产、水电表、读数或缴费记录",
    "request_id": "<request-id>"
  }
}
```

## API-47 水电工可预检已分配楼栋单元批量抄表

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-records/actions/batch-preview`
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
  "billing_month": 10,
  "billing_year": 2026,
  "due_date": "2026-10-31",
  "unit_price": "0.8000",
  "utility_type": "electricity"
}
```

### 响应内容

```json
{
  "data": {
    "billing_month": 10,
    "billing_year": 2026,
    "building_id": "<generated-uuid-09>",
    "can_create": true,
    "due_date": "2026-10-31",
    "existing_record_count": 0,
    "inactive_room_count": 0,
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "ready",
        "existing_reading_status": null,
        "existing_record_id": null,
        "floor_no": 1,
        "latest_billing_month": 8,
        "latest_billing_year": 2026,
        "meter_id": "<generated-uuid-23>",
        "meter_number": "E-001",
        "previous_reading": "55.000",
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "missing_meter_count": 0,
    "period_not_newer_count": 0,
    "preview_token": "a691a3603e93c90932d66d022146dbeb043f8a2012f7df9162640f131bb22082",
    "ready_count": 1,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "unit_price": "0.8000",
    "utility_type": "electricity"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-48 水电工越权到未分配楼栋单元批量预检返回不可见

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/af570879-184c-4b94-9eb3-250c81881953/utility-records/actions/batch-preview`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
{
  "billing_month": 10,
  "billing_year": 2026,
  "due_date": "2026-10-31",
  "unit_price": "3.5000",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "当前数据范围内不存在该资产、水电表、读数或缴费记录",
    "request_id": "<request-id>"
  }
}
```

## API-49 水电工可预检已分配楼栋单元批量登记表计

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/929235b9-4f4f-444b-8ac0-0980bd94e712/utility-meters/actions/batch-preview`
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
  "installed_on": "2026-10-01",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "can_create": false,
    "existing_meter_count": 1,
    "inactive_room_count": 0,
    "installed_on": "2026-10-01",
    "items": [
      {
        "display_name": "1-01",
        "eligibility": "existing_meter",
        "existing_meter_id": "<generated-uuid-46>",
        "existing_meter_number": "W-NEW-001",
        "floor_no": 1,
        "room_id": "<generated-uuid-17>",
        "room_no": "01",
        "room_status": "active"
      }
    ],
    "preview_token": "b8943d555a02429d57191c0f9ee3fc907d395f68a9de0062d686674f1b8dd83e",
    "ready_count": 0,
    "target_room_count": 1,
    "unit_id": "<generated-uuid-20>",
    "unit_name": "1单元",
    "utility_type": "water"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-50 水电工越权单元批量登记表计预检返回不可见

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/units/af570879-184c-4b94-9eb3-250c81881953/utility-meters/actions/batch-preview`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>"
}
```

### 请求内容

```json
{
  "installed_on": "2026-10-01",
  "utility_type": "water"
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "当前数据范围内不存在该资产、水电表、读数或缴费记录",
    "request_id": "<request-id>"
  }
}
```
