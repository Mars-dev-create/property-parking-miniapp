# Phase 1N 物业费账单与人工缴费 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_billing_api.py
```

共记录 **49** 次 API 请求。

## API-01 未登录生成物业费账单被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed"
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

## API-02 负责人登录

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

## API-03 创建物业费验收作用域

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
  "community_name": "虚构物业费验收小区",
  "tenant_name": "虚构物业费验收物业"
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
    "trial_ends_at": "2026-11-19T17:23:10.698469Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:10.698469Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-04 预览创建两个户号用于物业费验收最终结构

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
  "name": "物业费验收楼",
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
    "preview_fingerprint": "259dd2409e9e5d0cd1531032afaafd5b2930c3ea8434705a20055cc5a22950ab",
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

## API-05 创建两个户号用于物业费验收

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
  "default_rooms_per_floor": 2,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "物业费验收楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "259dd2409e9e5d0cd1531032afaafd5b2930c3ea8434705a20055cc5a22950ab",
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
    "name": "物业费验收楼",
    "room_count": 2,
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

## API-06 读取楼栋真实单元

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/9c6a6ae7-5cae-4a10-91b9-a9eb346bfe88`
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
    "building_id": "<generated-uuid-09>",
    "community_id": "<generated-uuid-04>",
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
    "name": "物业费验收楼",
    "room_count": 2,
    "status": "active",
    "tenant_id": "<generated-uuid-03>",
    "unit_count": 1,
    "units": [
      {
        "name": "1单元",
        "room_count": 2,
        "status": "active",
        "unit_id": "<generated-uuid-11>",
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

## API-07 读取两个真实户号

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/ffb9913a-8255-46a7-96ac-4b2fb2bc3d16/rooms`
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
    "building_id": "<generated-uuid-09>",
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
        "room_id": "<generated-uuid-12>",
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
        "room_id": "<generated-uuid-13>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 读取首个户号版本

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/9412f3d3-5339-460e-91e2-74514fe5a3f4`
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
    "building_id": "<generated-uuid-09>",
    "building_name": "物业费验收楼",
    "community_id": "<generated-uuid-04>",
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
    "room_id": "<generated-uuid-12>",
    "room_no": "01",
    "room_tags": [],
    "status": "active",
    "tenant_id": "<generated-uuid-03>",
    "unit_id": "<generated-uuid-11>",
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

## API-09 为首个户号登记计费面积

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/rooms/9412f3d3-5339-460e-91e2-74514fe5a3f4`
- 响应状态码：`200`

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
  "area_sqm": "98.50",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "area_sqm": "98.50",
    "building_id": "<generated-uuid-09>",
    "building_name": "物业费验收楼",
    "community_id": "<generated-uuid-04>",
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
    "room_id": "<generated-uuid-12>",
    "room_no": "01",
    "room_tags": [],
    "status": "active",
    "tenant_id": "<generated-uuid-03>",
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1,
    "usage_purpose": "unknown",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-10 为第 1 个户号登记有效主业主

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/9412f3d3-5339-460e-91e2-74514fe5a3f4/subjects`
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
  "relation_type": "primary_owner",
  "source": "manual",
  "subject": {
    "contacts": [
      {
        "is_primary": true,
        "label": "mobile",
        "value": "<redacted:value>"
      }
    ],
    "individual_name": "虚构账单业主1",
    "subject_type": "individual"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-15>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "primary_owner",
    "room_id": "<generated-uuid-12>",
    "source": "manual",
    "started_at": "2026-10-20T17:23:11.271647Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-17>",
          "contact_type": "phone",
          "display_value": "+8613****1001",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "mobile"
        }
      ],
      "display_credit_code": null,
      "display_name": "虚构账单业主1",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": false,
      "idempotency_replayed": false,
      "individual_name": "虚构账单业主1",
      "note": "<redacted:note>",
      "organization_name": null,
      "status": "active",
      "subject_id": "<generated-uuid-16>",
      "subject_type": "individual",
      "tenant_id": "<generated-uuid-03>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-11 为第 2 个户号登记有效主业主

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/c0613e31-d84a-48f3-8d80-ac5d57e24dd1/subjects`
- 响应状态码：`201`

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
  "relation_type": "primary_owner",
  "source": "manual",
  "subject": {
    "contacts": [
      {
        "is_primary": true,
        "label": "mobile",
        "value": "<redacted:value>"
      }
    ],
    "individual_name": "虚构账单业主2",
    "subject_type": "individual"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-19>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "primary_owner",
    "room_id": "<generated-uuid-13>",
    "source": "manual",
    "started_at": "2026-10-20T17:23:11.380370Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-21>",
          "contact_type": "phone",
          "display_value": "+8613****1002",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "mobile"
        }
      ],
      "display_credit_code": null,
      "display_name": "虚构账单业主2",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": false,
      "idempotency_replayed": false,
      "individual_name": "虚构账单业主2",
      "note": "<redacted:note>",
      "organization_name": null,
      "status": "active",
      "subject_id": "<generated-uuid-20>",
      "subject_type": "individual",
      "tenant_id": "<generated-uuid-03>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-12 按面积批量生成预检聚合缺失面积户号

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/preview`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "pricing_method": "area",
  "unit_id": "<generated-uuid-11>",
  "unit_price": "2.50"
}
```

### 响应内容

```json
{
  "data": {
    "amount_due": null,
    "amount_payable": null,
    "billing_period_end": "2026-01-01",
    "billing_period_start": "2026-01-01",
    "can_generate": false,
    "discount_amount": null,
    "existing_bill_count": 0,
    "issues": [
      {
        "display_name": "1-02",
        "reasons": [
          "missing_area"
        ],
        "room_id": "<generated-uuid-13>"
      }
    ],
    "issues_truncated": false,
    "lines": [
      {
        "amount_due": null,
        "amount_payable": null,
        "discount_amount": null,
        "display_name": "1-02",
        "reasons": [
          "missing_area"
        ],
        "room_id": "<generated-uuid-13>"
      },
      {
        "amount_due": "246.25",
        "amount_payable": "246.25",
        "discount_amount": "0.00",
        "display_name": "1-01",
        "reasons": [],
        "room_id": "<generated-uuid-12>"
      }
    ],
    "lines_truncated": false,
    "missing_area_count": 1,
    "ready_count": 1,
    "target_count": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-13 固定金额批量生成预检返回范围与金额聚合

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/preview`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "discount_amount": "100.00",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "unit_id": "<generated-uuid-11>"
}
```

### 响应内容

```json
{
  "data": {
    "amount_due": "2400.00",
    "amount_payable": "2200.00",
    "billing_period_end": "2026-01-01",
    "billing_period_start": "2026-01-01",
    "can_generate": true,
    "discount_amount": "200.00",
    "existing_bill_count": 0,
    "issues": [],
    "issues_truncated": false,
    "lines": [
      {
        "amount_due": "1200.00",
        "amount_payable": "1100.00",
        "discount_amount": "100.00",
        "display_name": "1-01",
        "reasons": [],
        "room_id": "<generated-uuid-12>"
      },
      {
        "amount_due": "1200.00",
        "amount_payable": "1100.00",
        "discount_amount": "100.00",
        "display_name": "1-02",
        "reasons": [],
        "room_id": "<generated-uuid-13>"
      }
    ],
    "lines_truncated": false,
    "missing_area_count": 0,
    "ready_count": 2,
    "target_count": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 按面积批量生成遇到缺失面积时整批回滚

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
- 响应状态码：`422`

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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "pricing_method": "area",
  "unit_id": "<generated-uuid-11>",
  "unit_price": "2.50"
}
```

### 响应内容

```json
{
  "error": {
    "code": "BUSINESS_RULE_VIOLATION",
    "details": {},
    "message": "户号 1-02 缺少面积，不能按面积生成账单",
    "request_id": "<request-id>"
  }
}
```

## API-15 只有楼栋查看权限的成员不能生成账单

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
- 响应状态码：`403`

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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "room_id": "<generated-uuid-12>"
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
      "permission_code": "property_fee.record",
      "reason": "permission_required"
    },
    "message": "当前角色没有物业费操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-16 只有楼栋查看权限的成员不能预检批量账单

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/preview`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "room_id": "<generated-uuid-12>"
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
      "permission_code": "property_fee.record",
      "reason": "permission_required"
    },
    "message": "当前角色没有物业费操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-17 会计可登记费用但不能编辑楼栋

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/buildings/9c6a6ae7-5cae-4a10-91b9-a9eb346bfe88`
- 响应状态码：`403`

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
  "name": "会计不应改名",
  "version": 2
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

## API-18 为单个户号生成单月物业费账单

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "room_id": "<generated-uuid-12>"
}
```

### 响应内容

```json
{
  "data": {
    "batch_id": "<generated-uuid-26>",
    "created_count": 1,
    "idempotency_replayed": false,
    "items": [
      {
        "amount_due": "1200.00",
        "amount_paid": "0.00",
        "amount_payable": "1200.00",
        "bill_id": "<generated-uuid-27>",
        "billing_period_end": "2026-01-31",
        "billing_period_start": "2026-01-01",
        "billing_year": 2026,
        "discount_amount": "0.00",
        "due_date": "2026-01-31",
        "is_overdue": true,
        "issued_at": "2026-10-20T17:23:11.700423Z",
        "outstanding_amount": "1200.00",
        "pricing_snapshot": {
          "discount_amount": "0",
          "fixed_amount": "1200.00",
          "method": "fixed",
          "monthly": true,
          "months": 1,
          "version": 1
        },
        "room_id": "<generated-uuid-12>",
        "status": "issued",
        "version": 1
      }
    ]
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-19 户号网格分别展示已登记业主与账单草稿

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/ffb9913a-8255-46a7-96ac-4b2fb2bc3d16/rooms`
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
    "building_id": "<generated-uuid-09>",
    "items": [
      {
        "billing_status": "unpaid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": true,
        "living_status": "unknown",
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "01",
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
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-13>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-20 账单生成相同幂等键重放不重复创建

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "room_id": "<generated-uuid-12>"
}
```

### 响应内容

```json
{
  "data": {
    "batch_id": "<generated-uuid-26>",
    "created_count": 1,
    "idempotency_replayed": true,
    "items": [
      {
        "amount_due": "1200.00",
        "amount_paid": "0.00",
        "amount_payable": "1200.00",
        "bill_id": "<generated-uuid-27>",
        "billing_period_end": "2026-01-31",
        "billing_period_start": "2026-01-01",
        "billing_year": 2026,
        "discount_amount": "0.00",
        "due_date": "2026-01-31",
        "is_overdue": true,
        "issued_at": "2026-10-20T17:23:11.700423Z",
        "outstanding_amount": "1200.00",
        "pricing_snapshot": {
          "discount_amount": "0",
          "fixed_amount": "1200.00",
          "method": "fixed",
          "monthly": true,
          "months": 1,
          "version": 1
        },
        "room_id": "<generated-uuid-12>",
        "status": "issued",
        "version": 1
      }
    ]
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-21 同户号同账期重复账单被唯一业务规则拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "room_id": "<generated-uuid-12>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "asset_id",
        "billing_period"
      ]
    },
    "message": "所选资产已存在相同计费周期的有效账单",
    "request_id": "<request-id>"
  }
}
```

## API-22 批量预检聚合已有账期账单冲突

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/preview`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "1200.00",
  "pricing_method": "fixed",
  "unit_id": "<generated-uuid-11>"
}
```

### 响应内容

```json
{
  "data": {
    "amount_due": "2400.00",
    "amount_payable": "2400.00",
    "billing_period_end": "2026-01-01",
    "billing_period_start": "2026-01-01",
    "can_generate": false,
    "discount_amount": "0.00",
    "existing_bill_count": 1,
    "issues": [
      {
        "display_name": "1-01",
        "reasons": [
          "existing_bill"
        ],
        "room_id": "<generated-uuid-12>"
      }
    ],
    "issues_truncated": false,
    "lines": [
      {
        "amount_due": "1200.00",
        "amount_payable": "1200.00",
        "discount_amount": "0.00",
        "display_name": "1-01",
        "reasons": [
          "existing_bill"
        ],
        "room_id": "<generated-uuid-12>"
      },
      {
        "amount_due": "1200.00",
        "amount_payable": "1200.00",
        "discount_amount": "0.00",
        "display_name": "1-02",
        "reasons": [],
        "room_id": "<generated-uuid-13>"
      }
    ],
    "lines_truncated": false,
    "missing_area_count": 0,
    "ready_count": 1,
    "target_count": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-23 草稿发布预检路由已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/issue-preview`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "unit_id": "<generated-uuid-11>"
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

## API-24 草稿编辑路由已下线返回 404

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e`
- 响应状态码：`405`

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
  "amount_due": "1300.00",
  "version": 1
}
```

### 响应内容

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "details": {},
    "message": "请求处理失败",
    "request_id": "<request-id>"
  }
}
```

## API-25 单账单发布路由已下线返回 404

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e/actions/issue`
- 响应状态码：`404`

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

## API-26 伪造 PNG 文件签名的缴费凭证被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/payment-proofs`
- 响应状态码：`422`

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

## API-27 上传真实 PNG 人工缴费凭证

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/payment-proofs`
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
  "file": {
    "content_type": "image/png",
    "filename": "bank-receipt.png",
    "size_bytes": 70
  }
}
```

### 响应内容

```json
{
  "data": {
    "content_type": "image/png",
    "created_at": "2026-10-20T17:23:10.613543Z",
    "idempotency_replayed": false,
    "original_name": "bank-receipt.png",
    "proof_file_id": "<generated-uuid-33>",
    "sha256": "aa7bb0431aaeb198a77c26a14fe6dd714a75e4d7db94e3e1238a1fdcbfe1f8d4",
    "size_bytes": 70
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-28 查询缴费凭证元数据

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/billing/payment-proofs/23b81ef5-c2ca-4126-9200-95b399e7bfbb`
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
    "content_type": "image/png",
    "created_at": "2026-10-20T17:23:10.613543Z",
    "idempotency_replayed": false,
    "original_name": "bank-receipt.png",
    "proof_file_id": "<generated-uuid-33>",
    "sha256": "aa7bb0431aaeb198a77c26a14fe6dd714a75e4d7db94e3e1238a1fdcbfe1f8d4",
    "size_bytes": 70
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-29 人工登记部分缴费

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e/actions/record-payment`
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
  "amount": "400.00",
  "method": "bank_transfer",
  "paid_at": "2026-08-11T10:00:00+08:00",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "bill": {
      "amount_due": "1200.00",
      "amount_paid": "400.00",
      "amount_payable": "1200.00",
      "bill_id": "<generated-uuid-27>",
      "billing_period_end": "2026-01-31",
      "billing_period_start": "2026-01-01",
      "billing_year": 2026,
      "discount_amount": "0.00",
      "due_date": "2026-01-31",
      "is_overdue": true,
      "issued_at": "2026-10-20T17:23:11.700423Z",
      "outstanding_amount": "800.00",
      "pricing_snapshot": {
        "discount_amount": "0",
        "fixed_amount": "1200.00",
        "method": "fixed",
        "monthly": true,
        "months": 1,
        "version": 1
      },
      "room_id": "<generated-uuid-12>",
      "status": "partially_paid",
      "version": 2
    },
    "idempotency_replayed": false,
    "payment": {
      "amount": "400.00",
      "bill_id": "<generated-uuid-27>",
      "method": "bank_transfer",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-08-11T10:00:00+08:00",
      "payment_id": "<generated-uuid-35>",
      "proof_file_id": null,
      "reason": null,
      "reverses_payment_id": null,
      "source": "manual",
      "status": "succeeded",
      "version": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-30 人工缴费相同幂等键重放不创建第二条流水

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e/actions/record-payment`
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
  "amount": "400.00",
  "method": "bank_transfer",
  "paid_at": "2026-08-11T10:00:00+08:00",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "bill": {
      "amount_due": "1200.00",
      "amount_paid": "400.00",
      "amount_payable": "1200.00",
      "bill_id": "<generated-uuid-27>",
      "billing_period_end": "2026-01-31",
      "billing_period_start": "2026-01-01",
      "billing_year": 2026,
      "discount_amount": "0.00",
      "due_date": "2026-01-31",
      "is_overdue": true,
      "issued_at": "2026-10-20T17:23:11.700423Z",
      "outstanding_amount": "800.00",
      "pricing_snapshot": {
        "discount_amount": "0",
        "fixed_amount": "1200.00",
        "method": "fixed",
        "monthly": true,
        "months": 1,
        "version": 1
      },
      "room_id": "<generated-uuid-12>",
      "status": "partially_paid",
      "version": 2
    },
    "idempotency_replayed": true,
    "payment": {
      "amount": "400.00",
      "bill_id": "<generated-uuid-27>",
      "method": "bank_transfer",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-08-11T10:00:00+08:00",
      "payment_id": "<generated-uuid-35>",
      "proof_file_id": null,
      "reason": null,
      "reverses_payment_id": null,
      "source": "manual",
      "status": "succeeded",
      "version": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-31 补齐剩余金额后账单结清

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e/actions/record-payment`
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
  "amount": "800.00",
  "method": "cash",
  "paid_at": "2026-08-11T11:00:00+08:00",
  "proof_file_id": "<generated-uuid-33>",
  "version": 2
}
```

### 响应内容

```json
{
  "data": {
    "bill": {
      "amount_due": "1200.00",
      "amount_paid": "1200.00",
      "amount_payable": "1200.00",
      "bill_id": "<generated-uuid-27>",
      "billing_period_end": "2026-01-31",
      "billing_period_start": "2026-01-01",
      "billing_year": 2026,
      "discount_amount": "0.00",
      "due_date": "2026-01-31",
      "is_overdue": false,
      "issued_at": "2026-10-20T17:23:11.700423Z",
      "outstanding_amount": "0.00",
      "pricing_snapshot": {
        "discount_amount": "0",
        "fixed_amount": "1200.00",
        "method": "fixed",
        "monthly": true,
        "months": 1,
        "version": 1
      },
      "room_id": "<generated-uuid-12>",
      "status": "paid",
      "version": 3
    },
    "idempotency_replayed": false,
    "payment": {
      "amount": "800.00",
      "bill_id": "<generated-uuid-27>",
      "method": "cash",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-08-11T11:00:00+08:00",
      "payment_id": "<generated-uuid-37>",
      "proof_file_id": "<generated-uuid-33>",
      "reason": null,
      "reverses_payment_id": null,
      "source": "manual",
      "status": "succeeded",
      "version": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-32 授权下载已绑定的缴费凭证内容

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/billing/payment-proofs/23b81ef5-c2ca-4126-9200-95b399e7bfbb/content`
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

## API-33 户号网格聚合显示已缴费

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/ffb9913a-8255-46a7-96ac-4b2fb2bc3d16/rooms`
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
    "building_id": "<generated-uuid-09>",
    "items": [
      {
        "billing_status": "paid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": false,
        "living_status": "unknown",
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "01",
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
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-13>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-34 带原因撤销人工缴费并创建负数冲正流水

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/payments/2757f8a3-e47e-4951-b2ea-ec9c8a7aa560/actions/reverse`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-40>"
}
```

### 请求内容

```json
{
  "bill_version": 3,
  "reason": "银行流水登记错误"
}
```

### 响应内容

```json
{
  "data": {
    "bill": {
      "amount_due": "1200.00",
      "amount_paid": "800.00",
      "amount_payable": "1200.00",
      "bill_id": "<generated-uuid-27>",
      "billing_period_end": "2026-01-31",
      "billing_period_start": "2026-01-01",
      "billing_year": 2026,
      "discount_amount": "0.00",
      "due_date": "2026-01-31",
      "is_overdue": true,
      "issued_at": "2026-10-20T17:23:11.700423Z",
      "outstanding_amount": "400.00",
      "pricing_snapshot": {
        "discount_amount": "0",
        "fixed_amount": "1200.00",
        "method": "fixed",
        "monthly": true,
        "months": 1,
        "version": 1
      },
      "room_id": "<generated-uuid-12>",
      "status": "partially_paid",
      "version": 4
    },
    "idempotency_replayed": false,
    "payment": {
      "amount": "-400.00",
      "bill_id": "<generated-uuid-27>",
      "method": "bank_transfer",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-10-20T17:23:12.703730Z",
      "payment_id": "<generated-uuid-39>",
      "proof_file_id": null,
      "reason": "银行流水登记错误",
      "reverses_payment_id": "<generated-uuid-35>",
      "source": "reversal",
      "status": "succeeded",
      "version": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-35 冲正后户号网格显示部分缴

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/ffb9913a-8255-46a7-96ac-4b2fb2bc3d16/rooms`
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
    "building_id": "<generated-uuid-09>",
    "items": [
      {
        "billing_status": "partially_paid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": true,
        "living_status": "unknown",
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "01",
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
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-13>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-36 撤销相同幂等键重放不重复冲正

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/payments/2757f8a3-e47e-4951-b2ea-ec9c8a7aa560/actions/reverse`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-40>"
}
```

### 请求内容

```json
{
  "bill_version": 3,
  "reason": "银行流水登记错误"
}
```

### 响应内容

```json
{
  "data": {
    "bill": {
      "amount_due": "1200.00",
      "amount_paid": "800.00",
      "amount_payable": "1200.00",
      "bill_id": "<generated-uuid-27>",
      "billing_period_end": "2026-01-31",
      "billing_period_start": "2026-01-01",
      "billing_year": 2026,
      "discount_amount": "0.00",
      "due_date": "2026-01-31",
      "is_overdue": true,
      "issued_at": "2026-10-20T17:23:11.700423Z",
      "outstanding_amount": "400.00",
      "pricing_snapshot": {
        "discount_amount": "0",
        "fixed_amount": "1200.00",
        "method": "fixed",
        "monthly": true,
        "months": 1,
        "version": 1
      },
      "room_id": "<generated-uuid-12>",
      "status": "partially_paid",
      "version": 4
    },
    "idempotency_replayed": true,
    "payment": {
      "amount": "-400.00",
      "bill_id": "<generated-uuid-27>",
      "method": "bank_transfer",
      "operator_member_id": "<generated-uuid-06>",
      "paid_at": "2026-10-20T17:23:12.703730Z",
      "payment_id": "<generated-uuid-39>",
      "proof_file_id": null,
      "reason": "银行流水登记错误",
      "reverses_payment_id": "<generated-uuid-35>",
      "source": "reversal",
      "status": "succeeded",
      "version": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-37 已撤销缴费不能再次冲正

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/payments/2757f8a3-e47e-4951-b2ea-ec9c8a7aa560/actions/reverse`
- 响应状态码：`409`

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
  "bill_version": 4,
  "reason": "重复撤销不应成功"
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "当前账单状态不允许执行该操作",
    "request_id": "<request-id>"
  }
}
```

## API-38 查询不可删除的缴费与冲正流水

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e/payments`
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
    "bill_id": "<generated-uuid-27>",
    "items": [
      {
        "amount": "-400.00",
        "bill_id": "<generated-uuid-27>",
        "method": "bank_transfer",
        "operator_member_id": "<generated-uuid-06>",
        "paid_at": "2026-10-20T17:23:12.703730Z",
        "payment_id": "<generated-uuid-39>",
        "proof_file_id": null,
        "reason": "银行流水登记错误",
        "reverses_payment_id": "<generated-uuid-35>",
        "source": "reversal",
        "status": "succeeded",
        "version": 1
      },
      {
        "amount": "800.00",
        "bill_id": "<generated-uuid-27>",
        "method": "cash",
        "operator_member_id": "<generated-uuid-06>",
        "paid_at": "2026-08-11T03:00:00Z",
        "payment_id": "<generated-uuid-37>",
        "proof_file_id": "<generated-uuid-33>",
        "reason": null,
        "reverses_payment_id": null,
        "source": "manual",
        "status": "succeeded",
        "version": 1
      },
      {
        "amount": "400.00",
        "bill_id": "<generated-uuid-27>",
        "method": "bank_transfer",
        "operator_member_id": "<generated-uuid-06>",
        "paid_at": "2026-08-11T02:00:00Z",
        "payment_id": "<generated-uuid-35>",
        "proof_file_id": null,
        "reason": null,
        "reverses_payment_id": null,
        "source": "manual",
        "status": "reversed",
        "version": 2
      }
    ],
    "total": 3
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-39 生成已过到期日的第二户账单

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "fixed_amount": "900.00",
  "pricing_method": "fixed",
  "room_id": "<generated-uuid-13>"
}
```

### 响应内容

```json
{
  "data": {
    "batch_id": "<generated-uuid-42>",
    "created_count": 1,
    "idempotency_replayed": false,
    "items": [
      {
        "amount_due": "900.00",
        "amount_paid": "0.00",
        "amount_payable": "900.00",
        "bill_id": "<generated-uuid-43>",
        "billing_period_end": "2026-01-31",
        "billing_period_start": "2026-01-01",
        "billing_year": 2026,
        "discount_amount": "0.00",
        "due_date": "2026-01-31",
        "is_overdue": true,
        "issued_at": "2026-10-20T17:23:13.017960Z",
        "outstanding_amount": "900.00",
        "pricing_snapshot": {
          "discount_amount": "0",
          "fixed_amount": "900.00",
          "method": "fixed",
          "monthly": true,
          "months": 1,
          "version": 1
        },
        "room_id": "<generated-uuid-13>",
        "status": "issued",
        "version": 1
      }
    ]
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-40 户号网格和楼栋列表使用同一欠费口径

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/ffb9913a-8255-46a7-96ac-4b2fb2bc3d16/rooms`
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
    "building_id": "<generated-uuid-09>",
    "items": [
      {
        "billing_status": "partially_paid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": true,
        "living_status": "unknown",
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "01",
        "status": "active",
        "version": 2
      },
      {
        "billing_status": "unpaid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-02",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": true,
        "living_status": "unknown",
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-13>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-41 解除业主后账单事实仍保持逾期

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/ffb9913a-8255-46a7-96ac-4b2fb2bc3d16/rooms`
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
    "building_id": "<generated-uuid-09>",
    "items": [
      {
        "billing_status": "partially_paid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-01",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": true,
        "living_status": "unknown",
        "owner_registration_status": "registered",
        "room_id": "<generated-uuid-12>",
        "room_no": "01",
        "status": "active",
        "version": 2
      },
      {
        "billing_status": "unpaid",
        "billing_year": 2026,
        "customer_nature_score": null,
        "customer_type": null,
        "display_name": "1-02",
        "feature_extra_count": 0,
        "feature_summary": null,
        "floor_no": 1,
        "is_overdue": true,
        "living_status": "unknown",
        "owner_registration_status": "not_registered",
        "room_id": "<generated-uuid-13>",
        "room_no": "02",
        "status": "active",
        "version": 1
      }
    ],
    "total": 2,
    "unit_id": "<generated-uuid-11>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-42 楼栋列表聚合当前年度欠费户数

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings`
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
    "has_more": false,
    "items": [
      {
        "building_id": "<generated-uuid-09>",
        "completeness_status": "incomplete",
        "name": "物业费验收楼",
        "overdue_count": 2,
        "room_count": 2,
        "status": "active",
        "unit_count": 1,
        "version": 1
      }
    ],
    "next_cursor": null
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-43 无缴费账单可带原因作废

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/bills/eae6ecb8-c9a9-44ff-acaf-8933c80fc7d5/actions/void`
- 响应状态码：`200`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-45>"
}
```

### 请求内容

```json
{
  "reason": "计费年度选择错误",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "amount_due": "900.00",
    "amount_paid": "0.00",
    "amount_payable": "900.00",
    "bill_id": "<generated-uuid-43>",
    "billing_period_end": "2026-01-31",
    "billing_period_start": "2026-01-01",
    "billing_year": 2026,
    "discount_amount": "0.00",
    "due_date": "2026-01-31",
    "is_overdue": false,
    "issued_at": "2026-10-20T17:23:13.017960Z",
    "outstanding_amount": "900.00",
    "pricing_snapshot": {
      "discount_amount": "0",
      "fixed_amount": "900.00",
      "method": "fixed",
      "monthly": true,
      "months": 1,
      "version": 1
    },
    "room_id": "<generated-uuid-13>",
    "status": "void",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-44 作废后同户号同年度可以重新生成

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/billing/property-bills/actions/generate`
- 响应状态码：`201`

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
  "billing_period_end": "2026-01-01",
  "billing_period_start": "2026-01-01",
  "custom_amounts": [
    {
      "amount_due": "950.00",
      "discount_amount": "50.00",
      "room_id": "<generated-uuid-13>"
    }
  ],
  "pricing_method": "custom"
}
```

### 响应内容

```json
{
  "data": {
    "batch_id": "<generated-uuid-46>",
    "created_count": 1,
    "idempotency_replayed": false,
    "items": [
      {
        "amount_due": "950.00",
        "amount_paid": "0.00",
        "amount_payable": "900.00",
        "bill_id": "<generated-uuid-47>",
        "billing_period_end": "2026-01-31",
        "billing_period_start": "2026-01-01",
        "billing_year": 2026,
        "discount_amount": "50.00",
        "due_date": "2026-01-31",
        "is_overdue": true,
        "issued_at": "2026-10-20T17:23:13.280393Z",
        "outstanding_amount": "900.00",
        "pricing_snapshot": {
          "amount_due": "950.00",
          "discount_amount": "50.00",
          "method": "custom",
          "monthly": true,
          "months": 1,
          "version": 1
        },
        "room_id": "<generated-uuid-13>",
        "status": "issued",
        "version": 1
      }
    ]
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-45 另一个物业负责人登录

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
      "id": "<generated-uuid-49>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-46 创建另一个独立物业作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
- 响应状态码：`201`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-55>"
}
```

### 请求内容

```json
{
  "community_name": "虚构跨租户账单小区",
  "tenant_name": "虚构跨租户账单物业"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-51>",
    "group_id": "<generated-uuid-52>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-53>",
    "subscription_id": "<generated-uuid-54>",
    "tenant_id": "<generated-uuid-50>",
    "trial_ends_at": "2026-11-19T17:23:13.398380Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:13.398380Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-47 跨租户读取账单按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/bills/34f80d97-4a37-49d1-aaab-ebca86b8ef5e`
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
    "message": "当前小区中不存在该账单或缴费记录",
    "request_id": "<request-id>"
  }
}
```

## API-48 跨租户读取缴费凭证按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/billing/payment-proofs/23b81ef5-c2ca-4126-9200-95b399e7bfbb/content`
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
    "message": "当前小区中不存在该账单或缴费记录",
    "request_id": "<request-id>"
  }
}
```

## API-49 有账单和缴费的楼栋禁止物理删除

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/buildings/9c6a6ae7-5cae-4a10-91b9-a9eb346bfe88`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-56>"
}
```

### 请求内容

```json
{
  "reason": "整栋资产下线",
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
