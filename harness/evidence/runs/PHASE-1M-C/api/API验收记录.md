# Phase 1M-C Vehicle、车牌保护与户号车辆关系 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_vehicle_api.py
```

共记录 **32** 次 API 请求。

## API-01 负责人登录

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
    "consented_at": "2026-08-11T15:00:00+08:00",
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

## API-02 创建车辆关系验收物业作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-07>"
}
```

### 请求内容

```json
{
  "community_name": "虚构车辆关系小区",
  "tenant_name": "虚构车辆关系物业"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-03>",
    "group_id": "<generated-uuid-04>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-05>",
    "subscription_id": "<generated-uuid-06>",
    "tenant_id": "<generated-uuid-02>",
    "trial_ends_at": "2026-11-19T17:25:50.454964Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:25:50.454964Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-03 预览创建车辆关系验收楼与车辆验收户号最终结构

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
  "default_rooms_per_floor": 2,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "车辆关系验收楼",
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
    "preview_fingerprint": "e0dcfed39bcdcb6675804f18f1858a808a7285ce40dc5462711af0ba11b35323",
    "residential_room_count": 2,
    "room_count": 2,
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
              },
              {
                "display_name": "1-02",
                "room_no": "02"
              }
            ],
            "usage": "residential"
          }
        ],
        "name": "1单元",
        "room_count": 2,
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

## API-04 创建车辆关系验收楼与车辆验收户号

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-09>"
}
```

### 请求内容

```json
{
  "default_rooms_per_floor": 2,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "车辆关系验收楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "e0dcfed39bcdcb6675804f18f1858a808a7285ce40dc5462711af0ba11b35323",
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
    "building_id": "<generated-uuid-08>",
    "community_id": "<generated-uuid-03>",
    "floor_count": 1,
    "idempotency_replayed": false,
    "name": "车辆关系验收楼",
    "room_count": 2,
    "special_floor_count": 0,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-05 读取车辆关系验收楼取得真实单元

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/9a8a0abf-0925-4c62-aad5-fda491081ccb`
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
    "building_id": "<generated-uuid-08>",
    "community_id": "<generated-uuid-03>",
    "floor_count": 1,
    "generation": {
      "default_rooms_per_floor": 2,
      "excluded_room_numbers": [],
      "floor_overrides": [],
      "highest_floor": 1,
      "mode": "rules",
      "numbering_style": "floor_dash_sequence",
      "skipped_floors": [],
      "start_floor": 1,
      "units": [
        {
          "default_rooms_per_floor": null,
          "name": "1单元",
          "unit_no": 1
        }
      ],
      "version": 2
    },
    "name": "车辆关系验收楼",
    "room_count": 2,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 1,
    "units": [
      {
        "name": "1单元",
        "room_count": 2,
        "status": "active",
        "unit_id": "<generated-uuid-10>",
        "unit_no": 1
      }
    ],
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-06 读取车辆关系验收楼取得真实户号

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/0c2790c1-2492-494c-9f66-14c74970ddc3/rooms`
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
    "building_id": "<generated-uuid-08>",
    "items": [
      {
        "billing_status": "not_created",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": false,
        "living_status": "unknown",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-11>",
        "room_no": "01",
        "status": "active",
        "version": 1
      },
      {
        "billing_status": "not_created",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-02",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": false,
        "living_status": "unknown",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-07 创建受保护 Vehicle 并绑定首个户号

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
- 响应状态码：`201`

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
  "relation_type": "resident",
  "vehicle": {
    "brand": "虚构品牌",
    "plate_color": "blue",
    "plate_number": "<redacted:plate_number>",
    "vehicle_type": "small_car"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-13>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "resident",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:25:52.531540Z",
    "status": "active",
    "vehicle": {
      "brand": "虚构品牌",
      "display_plate_number": "粤B***45",
      "full_plate_number": "<redacted:full_plate_number>",
      "plate_color": "blue",
      "status": "active",
      "tenant_id": "<generated-uuid-02>",
      "vehicle_id": "<generated-uuid-14>",
      "vehicle_type": "small_car",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 相同幂等键重放不重复创建车辆或关系

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
- 响应状态码：`201`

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
  "relation_type": "resident",
  "vehicle": {
    "brand": "虚构品牌",
    "plate_color": "blue",
    "plate_number": "<redacted:plate_number>",
    "vehicle_type": "small_car"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-13>",
    "ended_at": null,
    "idempotency_replayed": true,
    "relation_type": "resident",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:25:52.531540Z",
    "status": "active",
    "vehicle": {
      "brand": "虚构品牌",
      "display_plate_number": "粤B***45",
      "full_plate_number": "<redacted:full_plate_number>",
      "plate_color": "blue",
      "status": "active",
      "tenant_id": "<generated-uuid-02>",
      "vehicle_id": "<generated-uuid-14>",
      "vehicle_type": "small_car",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-09 规范化重复车牌在同小区复用 Vehicle 绑定第二户号

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/4750a033-b1c8-42d3-a5f4-7a15aa90ee43/vehicles`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-17>"
}
```

### 请求内容

```json
{
  "relation_type": "resident",
  "vehicle": {
    "brand": "虚构品牌",
    "plate_color": "blue",
    "plate_number": "<redacted:plate_number>",
    "vehicle_type": "small_car"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-16>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "resident",
    "room_id": "<generated-uuid-12>",
    "source": "manual",
    "started_at": "2026-10-20T17:25:52.669064Z",
    "status": "active",
    "vehicle": {
      "brand": "虚构品牌",
      "display_plate_number": "粤B***45",
      "full_plate_number": "<redacted:full_plate_number>",
      "plate_color": "blue",
      "status": "active",
      "tenant_id": "<generated-uuid-02>",
      "vehicle_id": "<generated-uuid-14>",
      "vehicle_type": "small_car",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-10 按品牌搜索当前小区车辆并返回脱敏结果

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/vehicles/actions/search`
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
  "brand": "虚构",
  "page_size": 10
}
```

### 响应内容

```json
{
  "data": {
    "has_more": false,
    "items": [
      {
        "room_labels": [
          "车辆关系验收楼 · 1单元 · 1-01",
          "车辆关系验收楼 · 1单元 · 1-02"
        ],
        "vehicle": {
          "brand": "虚构品牌",
          "display_plate_number": "粤B***45",
          "full_plate_number": "<redacted:full_plate_number>",
          "plate_color": "blue",
          "status": "active",
          "tenant_id": "<generated-uuid-02>",
          "vehicle_id": "<generated-uuid-14>",
          "vehicle_type": "small_car",
          "version": 1
        }
      }
    ],
    "next_cursor": null
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-11 有写权限时按受保护车牌精确搜索车辆

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/vehicles/actions/search`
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
  "plate_number": "<redacted:plate_number>"
}
```

### 响应内容

```json
{
  "data": {
    "has_more": false,
    "items": [
      {
        "room_labels": [
          "车辆关系验收楼 · 1单元 · 1-01",
          "车辆关系验收楼 · 1单元 · 1-02"
        ],
        "vehicle": {
          "brand": "虚构品牌",
          "display_plate_number": "粤B***45",
          "full_plate_number": "<redacted:full_plate_number>",
          "plate_color": "blue",
          "status": "active",
          "tenant_id": "<generated-uuid-02>",
          "vehicle_id": "<generated-uuid-14>",
          "vehicle_type": "small_car",
          "version": 1
        }
      }
    ],
    "next_cursor": null
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-12 同一户号不能重复绑定同一 Vehicle

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
- 响应状态码：`409`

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
  "relation_type": "resident",
  "vehicle_id": "<generated-uuid-14>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "vehicle_id"
      ]
    },
    "message": "当前户号已绑定该车辆",
    "request_id": "<request-id>"
  }
}
```

## API-13 相同车牌但冲突元数据返回稳定冲突

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/4750a033-b1c8-42d3-a5f4-7a15aa90ee43/vehicles`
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
  "relation_type": "resident",
  "vehicle": {
    "brand": "虚构品牌",
    "plate_color": "yellow",
    "plate_number": "<redacted:plate_number>",
    "vehicle_type": "small_car"
  }
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "plate_number"
      ]
    },
    "message": "车牌已存在且不能在当前作用域直接复用",
    "request_id": "<request-id>"
  }
}
```

## API-14 默认列表只返回脱敏车牌

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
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
        "binding_id": "<generated-uuid-13>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "resident",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:25:52.531540Z",
        "status": "active",
        "vehicle": {
          "brand": "虚构品牌",
          "display_plate_number": "粤B***45",
          "full_plate_number": "<redacted:full_plate_number>",
          "plate_color": "blue",
          "status": "active",
          "tenant_id": "<generated-uuid-02>",
          "vehicle_id": "<generated-uuid-14>",
          "vehicle_type": "small_car",
          "version": 1
        },
        "version": 1
      }
    ],
    "room_id": "<generated-uuid-11>",
    "total": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-15 有写权限时显式读取完整车牌

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles?include_sensitive=true`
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
        "binding_id": "<generated-uuid-13>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "resident",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:25:52.531540Z",
        "status": "active",
        "vehicle": {
          "brand": "虚构品牌",
          "display_plate_number": "粤B***45",
          "full_plate_number": "<redacted:full_plate_number>",
          "plate_color": "blue",
          "status": "active",
          "tenant_id": "<generated-uuid-02>",
          "vehicle_id": "<generated-uuid-14>",
          "vehicle_type": "small_car",
          "version": 1
        },
        "version": 1
      }
    ],
    "room_id": "<generated-uuid-11>",
    "total": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-16 只读成员不能读取完整车牌

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles?include_sensitive=true`
- 响应状态码：`403`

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
    "code": "PERMISSION_DENIED",
    "details": {
      "authorization_stage": "permission",
      "entitlement_code": "building.enabled",
      "permission_code": "building.write",
      "reason": "permission_required"
    },
    "message": "当前角色没有车辆资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-17 只读成员不能使用完整车牌精确检索

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/vehicles/actions/search`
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
  "plate_number": "<redacted:plate_number>"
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
      "permission_code": "building.write",
      "reason": "permission_required"
    },
    "message": "当前角色没有车辆资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-18 只读成员仍可按品牌检索脱敏车辆

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/vehicles/actions/search`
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
  "brand": "虚构"
}
```

### 响应内容

```json
{
  "data": {
    "has_more": false,
    "items": [
      {
        "room_labels": [
          "车辆关系验收楼 · 1单元 · 1-01",
          "车辆关系验收楼 · 1单元 · 1-02"
        ],
        "vehicle": {
          "brand": "虚构品牌",
          "display_plate_number": "粤B***45",
          "full_plate_number": "<redacted:full_plate_number>",
          "plate_color": "blue",
          "status": "active",
          "tenant_id": "<generated-uuid-02>",
          "vehicle_id": "<generated-uuid-14>",
          "vehicle_type": "small_car",
          "version": 1
        }
      }
    ],
    "next_cursor": null
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-19 只读成员仍可读取脱敏车辆列表

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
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
        "binding_id": "<generated-uuid-13>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "resident",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:25:52.531540Z",
        "status": "active",
        "vehicle": {
          "brand": "虚构品牌",
          "display_plate_number": "粤B***45",
          "full_plate_number": "<redacted:full_plate_number>",
          "plate_color": "blue",
          "status": "active",
          "tenant_id": "<generated-uuid-02>",
          "vehicle_id": "<generated-uuid-14>",
          "vehicle_type": "small_car",
          "version": 1
        },
        "version": 1
      }
    ],
    "room_id": "<generated-uuid-11>",
    "total": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-20 只读成员不能绑定车辆

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
- 响应状态码：`403`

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
  "relation_type": "other",
  "vehicle_id": "<generated-uuid-14>"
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
      "permission_code": "building.write",
      "reason": "permission_required"
    },
    "message": "当前角色没有车辆资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-21 旧关系版本返回稳定版本冲突

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles/c65e62cb-4844-44e3-bb5e-5e35a2dd2136`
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
  "reason": "虚构错误版本验证",
  "version": 99
}
```

### 响应内容

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "details": {},
    "message": "资源已被其他操作更新，请刷新后重试",
    "request_id": "<request-id>"
  }
}
```

## API-22 填写原因后停用车辆关系并保留历史

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles/c65e62cb-4844-44e3-bb5e-5e35a2dd2136`
- 响应状态码：`200`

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
  "reason": "住户车辆关系已核验变更",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-13>",
    "ended_at": "2026-10-20T17:25:53.327606Z",
    "idempotency_replayed": false,
    "room_id": "<generated-uuid-11>",
    "status": "inactive",
    "vehicle_id": "<generated-uuid-14>",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-23 解除后可使用同一 Vehicle 建立新关系

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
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
  "relation_type": "tenant",
  "vehicle_id": "<generated-uuid-14>"
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-23>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "tenant",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:25:53.389698Z",
    "status": "active",
    "vehicle": {
      "brand": "虚构品牌",
      "display_plate_number": "粤B***45",
      "full_plate_number": "<redacted:full_plate_number>",
      "plate_color": "blue",
      "status": "active",
      "tenant_id": "<generated-uuid-02>",
      "vehicle_id": "<generated-uuid-14>",
      "vehicle_type": "small_car",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-24 已有车辆历史的楼栋草稿禁止物理删除

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/buildings/9a8a0abf-0925-4c62-aad5-fda491081ccb`
- 响应状态码：`409`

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
  "reason": "验证车辆依赖删除保护",
  "version": 1
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "当前状态不允许执行该操作",
    "request_id": "<request-id>"
  }
}
```

## API-25 另一物业负责人登录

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
    "consented_at": "2026-08-11T15:00:00+08:00",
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
      "id": "<generated-uuid-26>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-26 创建第二个独立车辆作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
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
  "community_name": "虚构第二车辆小区",
  "tenant_name": "虚构第二车辆物业"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-28>",
    "group_id": "<generated-uuid-29>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-30>",
    "subscription_id": "<generated-uuid-31>",
    "tenant_id": "<generated-uuid-27>",
    "trial_ends_at": "2026-11-19T17:25:53.549382Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:25:53.549382Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-27 预览创建第二车辆验收楼与车辆验收户号最终结构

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
  "name": "第二车辆验收楼",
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
    "preview_fingerprint": "c990236a23401f0c0fdbc4686ba17ec062896d59cc6353c096882657e5ca779a",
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

## API-28 创建第二车辆验收楼与车辆验收户号

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
- 响应状态码：`201`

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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "第二车辆验收楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "c990236a23401f0c0fdbc4686ba17ec062896d59cc6353c096882657e5ca779a",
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
    "building_id": "<generated-uuid-33>",
    "community_id": "<generated-uuid-28>",
    "floor_count": 1,
    "idempotency_replayed": false,
    "name": "第二车辆验收楼",
    "room_count": 1,
    "special_floor_count": 0,
    "status": "active",
    "tenant_id": "<generated-uuid-27>",
    "unit_count": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-29 读取第二车辆验收楼取得真实单元

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/75b67a4b-74ae-4fbf-8a2d-5910bed571ca`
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
    "building_id": "<generated-uuid-33>",
    "community_id": "<generated-uuid-28>",
    "floor_count": 1,
    "generation": {
      "default_rooms_per_floor": 1,
      "excluded_room_numbers": [],
      "floor_overrides": [],
      "highest_floor": 1,
      "mode": "rules",
      "numbering_style": "floor_dash_sequence",
      "skipped_floors": [],
      "start_floor": 1,
      "units": [
        {
          "default_rooms_per_floor": null,
          "name": "1单元",
          "unit_no": 1
        }
      ],
      "version": 2
    },
    "name": "第二车辆验收楼",
    "room_count": 1,
    "status": "active",
    "tenant_id": "<generated-uuid-27>",
    "unit_count": 1,
    "units": [
      {
        "name": "1单元",
        "room_count": 1,
        "status": "active",
        "unit_id": "<generated-uuid-35>",
        "unit_no": 1
      }
    ],
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-30 读取第二车辆验收楼取得真实户号

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/5e6ab0a3-e0d2-4c64-a782-b13e5c2bbb7a/rooms`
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
    "building_id": "<generated-uuid-33>",
    "items": [
      {
        "billing_status": "not_created",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": false,
        "living_status": "unknown",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-36>",
        "room_no": "01",
        "status": "active",
        "version": 1
      }
    ],
    "total": 1,
    "unit_id": "<generated-uuid-35>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-31 跨租户户号车辆列表按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/8f579fac-011c-4fda-aa18-4f3e004f3ee1/vehicles`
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
    "message": "当前小区中不存在该车辆或户号关系",
    "request_id": "<request-id>"
  }
}
```

## API-32 跨租户已知 Vehicle ID 绑定按不存在处理

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/517603ca-2e05-449e-a3e0-e671a8959414/vehicles`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-37>"
}
```

### 请求内容

```json
{
  "relation_type": "resident",
  "vehicle_id": "<generated-uuid-14>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "details": {},
    "message": "当前小区中不存在该车辆或户号关系",
    "request_id": "<request-id>"
  }
}
```
