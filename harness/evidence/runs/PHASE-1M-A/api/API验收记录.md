# Phase 1M-A Subject、手机号保护与户号主体关系 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_subjects_api.py
```

共记录 **34** 次 API 请求。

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
    "consented_at": "2026-08-11T12:00:00+08:00",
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

## API-02 创建主体关系验收物业作用域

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
  "community_name": "虚构主体关系小区",
  "tenant_name": "虚构主体关系物业"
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
    "trial_ends_at": "2026-11-19T17:24:17.292648Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:24:17.292648Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-03 预览创建主体关系验收楼栋最终结构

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
  "name": "主体关系验收楼",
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
    "preview_fingerprint": "3d553fe7edc4bb4cc6c998802ea5e693c8a86fd42f85381a3f86e983a86adea7",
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

## API-04 创建主体关系验收楼栋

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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "主体关系验收楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "3d553fe7edc4bb4cc6c998802ea5e693c8a86fd42f85381a3f86e983a86adea7",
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
    "name": "主体关系验收楼",
    "room_count": 1,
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

## API-05 读取楼栋取得真实单元

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/6aa839cf-2447-4e79-92af-841269ba923f`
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
    "name": "主体关系验收楼",
    "room_count": 1,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 1,
    "units": [
      {
        "name": "1单元",
        "room_count": 1,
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

## API-06 读取单元取得真实户号

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/units/5dea6bd7-3d37-4e24-8b71-c04afd5be322/rooms`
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
      }
    ],
    "total": 1,
    "unit_id": "<generated-uuid-10>",
    "unit_name": "1单元",
    "unit_no": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-07 原子创建 Subject 并绑定首位主业主

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
    "individual_name": "虚构业主甲",
    "note": "<redacted:note>",
    "subject_type": "individual"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-12>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "primary_owner",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:24:18.719913Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-14>",
          "contact_type": "phone",
          "display_value": "+8613****1234",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "mobile"
        }
      ],
      "display_credit_code": null,
      "display_name": "虚构业主甲",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": true,
      "idempotency_replayed": false,
      "individual_name": "虚构业主甲",
      "note": "<redacted:note>",
      "organization_name": null,
      "status": "active",
      "subject_id": "<generated-uuid-13>",
      "subject_type": "individual",
      "tenant_id": "<generated-uuid-02>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 创建绑定相同幂等键重放不重复写入

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
    "individual_name": "虚构业主甲",
    "note": "<redacted:note>",
    "subject_type": "individual"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-12>",
    "ended_at": null,
    "idempotency_replayed": true,
    "relation_type": "primary_owner",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:24:18.719913Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-14>",
          "contact_type": "phone",
          "display_value": "+8613****1234",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "mobile"
        }
      ],
      "display_credit_code": null,
      "display_name": "虚构业主甲",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": true,
      "idempotency_replayed": false,
      "individual_name": "虚构业主甲",
      "note": "<redacted:note>",
      "organization_name": null,
      "status": "active",
      "subject_id": "<generated-uuid-13>",
      "subject_type": "individual",
      "tenant_id": "<generated-uuid-02>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-09 已有主体历史的楼栋草稿禁止物理删除

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/buildings/6aa839cf-2447-4e79-92af-841269ba923f`
- 响应状态码：`409`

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
  "reason": "验证主体依赖删除保护",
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

## API-10 不同 Subject 允许共用规范化手机号

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
- 响应状态码：`201`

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
  "relation_type": "contact",
  "subject": {
    "contacts": [
      {
        "is_primary": true,
        "label": "mobile",
        "value": "<redacted:value>"
      }
    ],
    "individual_name": "虚构联系人乙",
    "subject_type": "individual"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-17>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "contact",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:24:18.916094Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-19>",
          "contact_type": "phone",
          "display_value": "+8613****1234",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "mobile"
        }
      ],
      "display_credit_code": null,
      "display_name": "虚构联系人乙",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": false,
      "idempotency_replayed": false,
      "individual_name": "虚构联系人乙",
      "note": "<redacted:note>",
      "organization_name": null,
      "status": "active",
      "subject_id": "<generated-uuid-18>",
      "subject_type": "individual",
      "tenant_id": "<generated-uuid-02>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-11 绑定新主业主并原子降级旧主业主

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
  "relation_type": "primary_owner",
  "subject": {
    "contacts": [
      {
        "is_primary": true,
        "label": "mobile",
        "value": "<redacted:value>"
      }
    ],
    "individual_name": "虚构业主丙",
    "subject_type": "individual"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-21>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "primary_owner",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:24:18.990142Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-23>",
          "contact_type": "phone",
          "display_value": "+8613****5678",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "mobile"
        }
      ],
      "display_credit_code": null,
      "display_name": "虚构业主丙",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": false,
      "idempotency_replayed": false,
      "individual_name": "虚构业主丙",
      "note": "<redacted:note>",
      "organization_name": null,
      "status": "active",
      "subject_id": "<generated-uuid-22>",
      "subject_type": "individual",
      "tenant_id": "<generated-uuid-02>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-12 查询户号主体关系默认只返回脱敏电话

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
        "binding_id": "<generated-uuid-17>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "contact",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:24:18.916094Z",
        "status": "active",
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-19>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构联系人乙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构联系人乙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-18>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        },
        "version": 1
      },
      {
        "binding_id": "<generated-uuid-12>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "co_owner",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:24:18.719913Z",
        "status": "active",
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-14>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主甲",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": true,
          "idempotency_replayed": false,
          "individual_name": "虚构业主甲",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-13>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        },
        "version": 2
      },
      {
        "binding_id": "<generated-uuid-21>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "primary_owner",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:24:18.990142Z",
        "status": "active",
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-23>",
              "contact_type": "phone",
              "display_value": "+8613****5678",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主丙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构业主丙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-22>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        },
        "version": 1
      }
    ],
    "room_id": "<generated-uuid-11>",
    "total": 3
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-13 有写权限时户号主体列表返回明文电话

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects?include_sensitive=true`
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
        "binding_id": "<generated-uuid-17>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "contact",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:24:18.916094Z",
        "status": "active",
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-19>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构联系人乙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构联系人乙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-18>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        },
        "version": 1
      },
      {
        "binding_id": "<generated-uuid-12>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "co_owner",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:24:18.719913Z",
        "status": "active",
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-14>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主甲",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": true,
          "idempotency_replayed": false,
          "individual_name": "虚构业主甲",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-13>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        },
        "version": 2
      },
      {
        "binding_id": "<generated-uuid-21>",
        "ended_at": null,
        "idempotency_replayed": false,
        "relation_type": "primary_owner",
        "room_id": "<generated-uuid-11>",
        "source": "manual",
        "started_at": "2026-10-20T17:24:18.990142Z",
        "status": "active",
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-23>",
              "contact_type": "phone",
              "display_value": "+8613****5678",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主丙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构业主丙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-22>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        },
        "version": 1
      }
    ],
    "room_id": "<generated-uuid-11>",
    "total": 3
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 按姓名搜索当前小区主体并返回脱敏结果

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/subjects/actions/search`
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
  "name": "虚构业主",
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
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-14>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主甲",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": true,
          "idempotency_replayed": false,
          "individual_name": "虚构业主甲",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-13>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        }
      },
      {
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-23>",
              "contact_type": "phone",
              "display_value": "+8613****5678",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主丙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构业主丙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-22>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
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

## API-15 有写权限时按受保护手机号精确搜索主体

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/subjects/actions/search`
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
  "phone": "<redacted:phone>"
}
```

### 响应内容

```json
{
  "data": {
    "has_more": false,
    "items": [
      {
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-19>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构联系人乙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构联系人乙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-18>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        }
      },
      {
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-14>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主甲",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": true,
          "idempotency_replayed": false,
          "individual_name": "虚构业主甲",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-13>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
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

## API-16 创建企业经营主体且不自动成为产权人

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
  "relation_type": "operator",
  "subject": {
    "contacts": [
      {
        "is_primary": true,
        "label": "work",
        "value": "<redacted:value>"
      }
    ],
    "credit_code": "<redacted:credit_code>",
    "organization_name": "虚构蓝海商业运营有限公司",
    "subject_type": "organization"
  }
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-25>",
    "ended_at": null,
    "idempotency_replayed": false,
    "relation_type": "operator",
    "room_id": "<generated-uuid-11>",
    "source": "manual",
    "started_at": "2026-10-20T17:24:19.345326Z",
    "status": "active",
    "subject": {
      "assets": [],
      "contacts": [
        {
          "contact_id": "<generated-uuid-27>",
          "contact_type": "phone",
          "display_value": "+8613****4567",
          "full_value": "<redacted:full_value>",
          "is_primary": true,
          "label": "work"
        }
      ],
      "display_credit_code": "9111**********WT2X",
      "display_name": "虚构蓝海商业运营有限公司",
      "full_credit_code": "<redacted:full_credit_code>",
      "has_note": false,
      "idempotency_replayed": false,
      "individual_name": null,
      "note": "<redacted:note>",
      "organization_name": "虚构蓝海商业运营有限公司",
      "status": "active",
      "subject_id": "<generated-uuid-26>",
      "subject_type": "organization",
      "tenant_id": "<generated-uuid-02>",
      "version": 1
    },
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-17 按受保护统一信用代码精确搜索企业主体

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/subjects/actions/search`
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
  "credit_code": "<redacted:credit_code>"
}
```

### 响应内容

```json
{
  "data": {
    "has_more": false,
    "items": [
      {
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-27>",
              "contact_type": "phone",
              "display_value": "+8613****4567",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "work"
            }
          ],
          "display_credit_code": "9111**********WT2X",
          "display_name": "虚构蓝海商业运营有限公司",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": null,
          "note": "<redacted:note>",
          "organization_name": "虚构蓝海商业运营有限公司",
          "status": "active",
          "subject_id": "<generated-uuid-26>",
          "subject_type": "organization",
          "tenant_id": "<generated-uuid-02>",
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

## API-18 有写权限时显式读取企业完整敏感标识

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/subjects/3f24f8a8-c46c-4ce5-83e4-9d5d66f2fa25?include_sensitive=true`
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
    "assets": [
      {
        "asset_id": "<generated-uuid-11>",
        "asset_label": "主体关系验收楼 · 1单元 · 1-01",
        "asset_type": "room",
        "binding_id": "<generated-uuid-25>",
        "ended_at": null,
        "relation_type": "operator",
        "started_at": "2026-10-20T17:24:19.345326Z",
        "status": "active"
      }
    ],
    "contacts": [
      {
        "contact_id": "<generated-uuid-27>",
        "contact_type": "phone",
        "display_value": "+8613****4567",
        "full_value": "<redacted:full_value>",
        "is_primary": true,
        "label": "work"
      }
    ],
    "display_credit_code": "9111**********WT2X",
    "display_name": "虚构蓝海商业运营有限公司",
    "full_credit_code": "<redacted:full_credit_code>",
    "has_note": false,
    "idempotency_replayed": false,
    "individual_name": null,
    "note": "<redacted:note>",
    "organization_name": "虚构蓝海商业运营有限公司",
    "status": "active",
    "subject_id": "<generated-uuid-26>",
    "subject_type": "organization",
    "tenant_id": "<generated-uuid-02>",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-19 有写权限时显式读取完整电话和备注

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024?include_sensitive=true`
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
    "assets": [
      {
        "asset_id": "<generated-uuid-11>",
        "asset_label": "主体关系验收楼 · 1单元 · 1-01",
        "asset_type": "room",
        "binding_id": "<generated-uuid-12>",
        "ended_at": null,
        "relation_type": "co_owner",
        "started_at": "2026-10-20T17:24:18.719913Z",
        "status": "active"
      }
    ],
    "contacts": [
      {
        "contact_id": "<generated-uuid-14>",
        "contact_type": "phone",
        "display_value": "+8613****1234",
        "full_value": "<redacted:full_value>",
        "is_primary": true,
        "label": "mobile"
      }
    ],
    "display_credit_code": null,
    "display_name": "虚构业主甲",
    "full_credit_code": "<redacted:full_credit_code>",
    "has_note": true,
    "idempotency_replayed": false,
    "individual_name": "虚构业主甲",
    "note": "<redacted:note>",
    "organization_name": null,
    "status": "active",
    "subject_id": "<generated-uuid-13>",
    "subject_type": "individual",
    "tenant_id": "<generated-uuid-02>",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-20 只读成员不能读取完整电话和备注

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024?include_sensitive=true`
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
    "message": "当前角色没有主体资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-21 只读成员不能使用完整手机号精确检索

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/subjects/actions/search`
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
  "phone": "<redacted:phone>"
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
    "message": "当前角色没有主体资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-22 只读成员不能使用统一信用代码精确检索

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/subjects/actions/search`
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
  "credit_code": "<redacted:credit_code>"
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
    "message": "当前角色没有主体资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-23 只读成员只能读取脱敏企业标识

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/subjects/3f24f8a8-c46c-4ce5-83e4-9d5d66f2fa25`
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
    "assets": [
      {
        "asset_id": "<generated-uuid-11>",
        "asset_label": "主体关系验收楼 · 1单元 · 1-01",
        "asset_type": "room",
        "binding_id": "<generated-uuid-25>",
        "ended_at": null,
        "relation_type": "operator",
        "started_at": "2026-10-20T17:24:19.345326Z",
        "status": "active"
      }
    ],
    "contacts": [
      {
        "contact_id": "<generated-uuid-27>",
        "contact_type": "phone",
        "display_value": "+8613****4567",
        "full_value": "<redacted:full_value>",
        "is_primary": true,
        "label": "work"
      }
    ],
    "display_credit_code": "9111**********WT2X",
    "display_name": "虚构蓝海商业运营有限公司",
    "full_credit_code": "<redacted:full_credit_code>",
    "has_note": false,
    "idempotency_replayed": false,
    "individual_name": null,
    "note": "<redacted:note>",
    "organization_name": "虚构蓝海商业运营有限公司",
    "status": "active",
    "subject_id": "<generated-uuid-26>",
    "subject_type": "organization",
    "tenant_id": "<generated-uuid-02>",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-24 只读成员仍可按姓名检索脱敏主体

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/subjects/actions/search`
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
  "name": "虚构业主"
}
```

### 响应内容

```json
{
  "data": {
    "has_more": false,
    "items": [
      {
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-14>",
              "contact_type": "phone",
              "display_value": "+8613****1234",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主甲",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": true,
          "idempotency_replayed": false,
          "individual_name": "虚构业主甲",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-13>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
          "version": 1
        }
      },
      {
        "asset_labels": [
          "主体关系验收楼 · 1单元 · 1-01"
        ],
        "subject": {
          "assets": [],
          "contacts": [
            {
              "contact_id": "<generated-uuid-23>",
              "contact_type": "phone",
              "display_value": "+8613****5678",
              "full_value": "<redacted:full_value>",
              "is_primary": true,
              "label": "mobile"
            }
          ],
          "display_credit_code": null,
          "display_name": "虚构业主丙",
          "full_credit_code": "<redacted:full_credit_code>",
          "has_note": false,
          "idempotency_replayed": false,
          "individual_name": "虚构业主丙",
          "note": "<redacted:note>",
          "organization_name": null,
          "status": "active",
          "subject_id": "<generated-uuid-22>",
          "subject_type": "individual",
          "tenant_id": "<generated-uuid-02>",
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

## API-25 只读成员仍可读取脱敏主体资料

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024`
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
    "assets": [
      {
        "asset_id": "<generated-uuid-11>",
        "asset_label": "主体关系验收楼 · 1单元 · 1-01",
        "asset_type": "room",
        "binding_id": "<generated-uuid-12>",
        "ended_at": null,
        "relation_type": "co_owner",
        "started_at": "2026-10-20T17:24:18.719913Z",
        "status": "active"
      }
    ],
    "contacts": [
      {
        "contact_id": "<generated-uuid-14>",
        "contact_type": "phone",
        "display_value": "+8613****1234",
        "full_value": "<redacted:full_value>",
        "is_primary": true,
        "label": "mobile"
      }
    ],
    "display_credit_code": null,
    "display_name": "虚构业主甲",
    "full_credit_code": "<redacted:full_credit_code>",
    "has_note": true,
    "idempotency_replayed": false,
    "individual_name": "虚构业主甲",
    "note": "<redacted:note>",
    "organization_name": null,
    "status": "active",
    "subject_id": "<generated-uuid-13>",
    "subject_type": "individual",
    "tenant_id": "<generated-uuid-02>",
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-26 只读成员不能编辑 Subject

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024`
- 响应状态码：`403`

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
  "individual_name": "无权修改",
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
    "message": "当前角色没有主体资料操作权限",
    "request_id": "<request-id>"
  }
}
```

## API-27 编辑 Subject 并替换受保护电话列表

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024`
- 响应状态码：`200`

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
  "contacts": [
    {
      "is_primary": true,
      "label": "home",
      "value": "<redacted:value>"
    }
  ],
  "individual_name": "虚构业主甲（更新）",
  "note": "<redacted:note>",
  "version": 1
}
```

### 响应内容

```json
{
  "data": {
    "assets": [],
    "contacts": [
      {
        "contact_id": "<generated-uuid-30>",
        "contact_type": "phone",
        "display_value": "+8613****1234",
        "full_value": "<redacted:full_value>",
        "is_primary": true,
        "label": "home"
      }
    ],
    "display_credit_code": null,
    "display_name": "虚构业主甲（更新）",
    "full_credit_code": "<redacted:full_credit_code>",
    "has_note": true,
    "idempotency_replayed": false,
    "individual_name": "虚构业主甲（更新）",
    "note": "<redacted:note>",
    "organization_name": null,
    "status": "active",
    "subject_id": "<generated-uuid-13>",
    "subject_type": "individual",
    "tenant_id": "<generated-uuid-02>",
    "version": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-28 旧 Subject 版本返回稳定版本冲突

- 请求方法：`PATCH`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024`
- 响应状态码：`409`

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
  "individual_name": "过期修改",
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

## API-29 同一户号不能重复绑定同一 Subject

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
  "relation_type": "co_owner",
  "subject_id": "<generated-uuid-13>"
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "subject_id",
        "relation_type"
      ]
    },
    "message": "当前户号已存在冲突的主体关系",
    "request_id": "<request-id>"
  }
}
```

## API-30 填写原因后停用旧主业主关系并保留历史

- 请求方法：`DELETE`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects/f298582f-6f5f-4f56-abe0-9af52bbed376`
- 响应状态码：`200`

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
  "reason": "产权关系已核验变更",
  "version": 2
}
```

### 响应内容

```json
{
  "data": {
    "binding_id": "<generated-uuid-12>",
    "ended_at": "2026-10-20T17:24:20.083978Z",
    "idempotency_replayed": false,
    "room_id": "<generated-uuid-11>",
    "status": "inactive",
    "subject_id": "<generated-uuid-13>",
    "version": 3
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-31 另一物业负责人登录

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
    "consented_at": "2026-08-11T12:00:00+08:00",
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
      "id": "<generated-uuid-35>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-32 创建第二个独立主体作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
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
  "community_name": "虚构第二主体小区",
  "tenant_name": "虚构第二主体物业"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-37>",
    "group_id": "<generated-uuid-38>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-39>",
    "subscription_id": "<generated-uuid-40>",
    "tenant_id": "<generated-uuid-36>",
    "trial_ends_at": "2026-11-19T17:24:20.259818Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:24:20.259818Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-33 跨租户主体读取按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/subjects/879840eb-e532-4a54-a0a0-e619ff9c4024`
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
    "message": "当前小区中不存在该主体或户号关系",
    "request_id": "<request-id>"
  }
}
```

## API-34 跨租户户号主体列表按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/rooms/68953797-3d6e-4d81-851d-7eba4973301a/subjects`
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
    "message": "当前小区中不存在该主体或户号关系",
    "request_id": "<request-id>"
  }
}
```
