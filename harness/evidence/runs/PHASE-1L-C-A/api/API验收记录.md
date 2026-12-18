# Phase 1L-C-A 楼栋生命周期与户号业务详情 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_building_lifecycle_api.py
```

共记录 **24** 次 API 请求。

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
    "consented_at": "2026-08-11T09:00:00+08:00",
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

## API-02 创建生命周期验收物业作用域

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
  "community_name": "虚构生命周期小区",
  "tenant_name": "虚构生命周期物业"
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
    "trial_ends_at": "2026-11-19T17:23:18.856211Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:18.856211Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-03 预览待编辑楼栋真实结构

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
  "highest_floor": 2,
  "name": "1号楼",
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
    "floor_count": 2,
    "non_residential_space_count": 0,
    "preview_fingerprint": "2baaee62c507e16f510f8868c8d6bbb0cee25ffb0077a8b190fcb7e4998672b4",
    "residential_room_count": 4,
    "room_count": 4,
    "special_floor_count": 0,
    "unit_count": 1,
    "unit_floor_count": 2,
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
          },
          {
            "floor_label": "2",
            "floor_no": 2,
            "rooms": [
              {
                "display_name": "2-01",
                "room_no": "01"
              },
              {
                "display_name": "2-02",
                "room_no": "02"
              }
            ],
            "usage": "residential"
          }
        ],
        "name": "1单元",
        "room_count": 4,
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

## API-04 创建待编辑楼栋和结构户号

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
  "highest_floor": 2,
  "name": "1号楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "2baaee62c507e16f510f8868c8d6bbb0cee25ffb0077a8b190fcb7e4998672b4",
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
    "floor_count": 2,
    "idempotency_replayed": false,
    "name": "1号楼",
    "room_count": 4,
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

## API-05 读取楼栋详情取得真实单元标识

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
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
    "floor_count": 2,
    "generation": {
      "default_rooms_per_floor": 2,
      "excluded_room_numbers": [],
      "floor_overrides": [],
      "highest_floor": 2,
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
    "name": "1号楼",
    "room_count": 4,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 1,
    "units": [
      {
        "name": "1单元",
        "room_count": 4,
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

## API-06 读取单元真实户号网格

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/1709c687-aaa8-4186-af41-5ef03d24ebc3/rooms`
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
        "display_name": "2-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 2,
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
        "display_name": "2-02",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 2,
        "is_overdue": false,
        "living_status": "unknown",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "02",
        "status": "active",
        "version": 1
      },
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
        "room_id": "<generated-uuid-13>",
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
        "room_id": "<generated-uuid-14>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 4,
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-07 只读成员不能编辑楼栋

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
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
  "name": "无权修改",
  "version": 1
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
    "message": "当前角色没有楼栋操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-08 编辑楼栋名称并递增乐观锁版本

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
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
  "name": "  迎宾   1号楼 ",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-08>",
    "idempotency_replayed": false,
    "name": "迎宾 1号楼",
    "status": "active",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-09 楼栋编辑相同幂等键重放

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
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
  "name": "  迎宾   1号楼 ",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-08>",
    "idempotency_replayed": true,
    "name": "迎宾 1号楼",
    "status": "active",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-10 旧版本编辑返回版本冲突

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
- 响应状态码：`409`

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
  "name": "过期修改",
  "version": 1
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

## API-11 读取户号默认正式属性

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/bfcab202-0e5c-4298-85ad-cfea66a03713`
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
    "area_sqm": null,
    "building_id": "<generated-uuid-08>",
    "building_name": "迎宾 1号楼",
    "community_id": "<generated-uuid-03>",
    "customer_nature_score": null,
    "customer_type": null,
    "display_name": "1-01",
    "floor_no": 1,
    "living_status": "unknown",
    "move_in_date": null,
    "owner_voice": "",
    "property_fee_mode": "prepay",
    "property_fee_monthly_fee": "0.00",
    "property_fee_months": 0,
    "property_fee_period_end": null,
    "property_fee_period_start": null,
    "resident_count": null,
    "room_id": "<generated-uuid-13>",
    "room_no": "01",
    "room_tags": [],
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1,
    "usage_purpose": "unknown",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-12 修改户号房号面积和客户属性

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/rooms/bfcab202-0e5c-4298-85ad-cfea66a03713`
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
{
  "area_sqm": "98.50",
  "customer_nature_score": 4,
  "customer_type": "B",
  "living_status": "long_stay",
  "room_no": "01A",
  "room_tags": [
    "老人",
    "重点关注"
  ],
  "usage_purpose": "self_use",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "area_sqm": "98.50",
    "building_id": "<generated-uuid-08>",
    "building_name": "迎宾 1号楼",
    "community_id": "<generated-uuid-03>",
    "customer_nature_score": 4,
    "customer_type": "B",
    "display_name": "1-01A",
    "floor_no": 1,
    "living_status": "long_stay",
    "move_in_date": null,
    "owner_voice": "",
    "property_fee_mode": "prepay",
    "property_fee_monthly_fee": "0.00",
    "property_fee_months": 0,
    "property_fee_period_end": null,
    "property_fee_period_start": null,
    "resident_count": null,
    "room_id": "<generated-uuid-13>",
    "room_no": "01A",
    "room_tags": [
      "老人",
      "重点关注"
    ],
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1,
    "usage_purpose": "self_use",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-13 户号网格返回客户类型供楼栋首页色块展示

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/1709c687-aaa8-4186-af41-5ef03d24ebc3/rooms`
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
        "display_name": "2-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 2,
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
        "display_name": "2-02",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 2,
        "is_overdue": false,
        "living_status": "unknown",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "02",
        "status": "active",
        "version": 1
      },
      {
        "billing_status": "not_created",
        "billing_year": 2026,
        "customer_nature_score": 4,
        "customer_type": "B",
        "display_name": "1-01A",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": false,
        "living_status": "long_stay",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-13>",
        "room_no": "01A",
        "status": "active",
        "version": 2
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
        "room_id": "<generated-uuid-14>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 4,
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 户号修改相同幂等键不重复递增版本

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/rooms/bfcab202-0e5c-4298-85ad-cfea66a03713`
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
{
  "area_sqm": "98.50",
  "customer_nature_score": 4,
  "customer_type": "B",
  "living_status": "long_stay",
  "room_no": "01A",
  "room_tags": [
    "老人",
    "重点关注"
  ],
  "usage_purpose": "self_use",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "area_sqm": "98.50",
    "building_id": "<generated-uuid-08>",
    "building_name": "迎宾 1号楼",
    "community_id": "<generated-uuid-03>",
    "customer_nature_score": 4,
    "customer_type": "B",
    "display_name": "1-01A",
    "floor_no": 1,
    "living_status": "long_stay",
    "move_in_date": null,
    "owner_voice": "",
    "property_fee_mode": "prepay",
    "property_fee_monthly_fee": "0.00",
    "property_fee_months": 0,
    "property_fee_period_end": null,
    "property_fee_period_start": null,
    "resident_count": null,
    "room_id": "<generated-uuid-13>",
    "room_no": "01A",
    "room_tags": [
      "老人",
      "重点关注"
    ],
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1,
    "usage_purpose": "self_use",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-15 同层重复户号返回字段冲突

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/rooms/bfcab202-0e5c-4298-85ad-cfea66a03713`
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
  "room_no": "02",
  "version": 2
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "room_no"
      ]
    },
    "message": "当前单元楼层已存在相同户号",
    "request_id": "<request-id>"
  }
}
```

## API-16 楼栋状态动作 activate 已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4/actions/activate`
- 响应状态码：`404`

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
  "version": 2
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

## API-17 楼栋状态动作 deactivate 已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4/actions/deactivate`
- 响应状态码：`404`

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
  "version": 2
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

## API-18 楼栋状态动作 archive 已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4/actions/archive`
- 响应状态码：`404`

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
  "version": 2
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

## API-19 楼栋状态动作 restore 已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4/actions/restore`
- 响应状态码：`404`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-23>"
}
```

### 请求内容

```json
{
  "version": 2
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

## API-20 无历史楼栋允许物理删除并级联结构

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
- 响应状态码：`200`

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
  "reason": "误建楼栋清理",
  "version": 2
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-08>",
    "deleted": true,
    "idempotency_replayed": false
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-21 读取已删除楼栋按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/2eaaab88-b814-4130-ad9e-efe9903eedd4`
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
    "message": "当前小区中不存在该楼栋",
    "request_id": "<request-id>"
  }
}
```

## API-22 另一物业负责人登录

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
    "consented_at": "2026-08-11T09:00:00+08:00",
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
      "id": "<generated-uuid-25>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-23 创建第二个独立物业作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-31>"
}
```

### 请求内容

```json
{
  "community_name": "虚构第二生命周期小区",
  "tenant_name": "虚构第二生命周期物业"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-27>",
    "group_id": "<generated-uuid-28>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-29>",
    "subscription_id": "<generated-uuid-30>",
    "tenant_id": "<generated-uuid-26>",
    "trial_ends_at": "2026-11-19T17:23:21.225258Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:21.225258Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-24 跨租户读取户号按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/bfcab202-0e5c-4298-85ad-cfea66a03713`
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
    "message": "当前小区中不存在该户号",
    "request_id": "<request-id>"
  }
}
```
