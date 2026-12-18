# Phase 1L-A 楼栋单元户号 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_buildings_api.py
```

共记录 **14** 次 API 请求。

## API-01 未登录查询楼栋被拒绝

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings`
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
    "consented_at": "2026-08-10T09:00:00+08:00",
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

## API-03 创建楼栋验收用物业作用域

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
  "community_name": "虚构楼栋验收小区",
  "tenant_name": "虚构楼栋验收物业"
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
    "trial_ends_at": "2026-11-19T17:23:22.186973Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:22.186973Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-04 只有查看权限的成员不能创建楼栋

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
- 响应状态码：`403`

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
  "default_rooms_per_floor": 1,
  "floor_overrides": [],
  "highest_floor": 1,
  "name": "不应创建的楼栋",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "0000000000000000000000000000000000000000000000000000000000000000",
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

## API-05 预览两个单元和特殊楼层最终房号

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
  "default_rooms_per_floor": 4,
  "floor_overrides": [
    {
      "end_floor": 4,
      "rooms_per_floor": 3,
      "start_floor": 4,
      "unit_no": 1,
      "usage": "residential"
    }
  ],
  "highest_floor": 10,
  "name": "  1号   楼  ",
  "numbering_style": "floor_dash_sequence",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    },
    {
      "name": "2单元",
      "unit_no": 2
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "floor_count": 10,
    "non_residential_space_count": 0,
    "preview_fingerprint": "6524f17eace33800bbd6708fa86cf4376a7ccfb0c663c1547f1ee4a277b53f0c",
    "residential_room_count": 79,
    "room_count": 79,
    "special_floor_count": 1,
    "unit_count": 2,
    "unit_floor_count": 20,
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
              },
              {
                "display_name": "1-03",
                "room_no": "03"
              },
              {
                "display_name": "1-04",
                "room_no": "04"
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
              },
              {
                "display_name": "2-03",
                "room_no": "03"
              },
              {
                "display_name": "2-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "3",
            "floor_no": 3,
            "rooms": [
              {
                "display_name": "3-01",
                "room_no": "01"
              },
              {
                "display_name": "3-02",
                "room_no": "02"
              },
              {
                "display_name": "3-03",
                "room_no": "03"
              },
              {
                "display_name": "3-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "4",
            "floor_no": 4,
            "rooms": [
              {
                "display_name": "4-01",
                "room_no": "01"
              },
              {
                "display_name": "4-02",
                "room_no": "02"
              },
              {
                "display_name": "4-03",
                "room_no": "03"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "5",
            "floor_no": 5,
            "rooms": [
              {
                "display_name": "5-01",
                "room_no": "01"
              },
              {
                "display_name": "5-02",
                "room_no": "02"
              },
              {
                "display_name": "5-03",
                "room_no": "03"
              },
              {
                "display_name": "5-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "6",
            "floor_no": 6,
            "rooms": [
              {
                "display_name": "6-01",
                "room_no": "01"
              },
              {
                "display_name": "6-02",
                "room_no": "02"
              },
              {
                "display_name": "6-03",
                "room_no": "03"
              },
              {
                "display_name": "6-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "7",
            "floor_no": 7,
            "rooms": [
              {
                "display_name": "7-01",
                "room_no": "01"
              },
              {
                "display_name": "7-02",
                "room_no": "02"
              },
              {
                "display_name": "7-03",
                "room_no": "03"
              },
              {
                "display_name": "7-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "8",
            "floor_no": 8,
            "rooms": [
              {
                "display_name": "8-01",
                "room_no": "01"
              },
              {
                "display_name": "8-02",
                "room_no": "02"
              },
              {
                "display_name": "8-03",
                "room_no": "03"
              },
              {
                "display_name": "8-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "9",
            "floor_no": 9,
            "rooms": [
              {
                "display_name": "9-01",
                "room_no": "01"
              },
              {
                "display_name": "9-02",
                "room_no": "02"
              },
              {
                "display_name": "9-03",
                "room_no": "03"
              },
              {
                "display_name": "9-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "10",
            "floor_no": 10,
            "rooms": [
              {
                "display_name": "10-01",
                "room_no": "01"
              },
              {
                "display_name": "10-02",
                "room_no": "02"
              },
              {
                "display_name": "10-03",
                "room_no": "03"
              },
              {
                "display_name": "10-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          }
        ],
        "name": "1单元",
        "room_count": 39,
        "unit_no": 1
      },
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
              },
              {
                "display_name": "1-03",
                "room_no": "03"
              },
              {
                "display_name": "1-04",
                "room_no": "04"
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
              },
              {
                "display_name": "2-03",
                "room_no": "03"
              },
              {
                "display_name": "2-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "3",
            "floor_no": 3,
            "rooms": [
              {
                "display_name": "3-01",
                "room_no": "01"
              },
              {
                "display_name": "3-02",
                "room_no": "02"
              },
              {
                "display_name": "3-03",
                "room_no": "03"
              },
              {
                "display_name": "3-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "4",
            "floor_no": 4,
            "rooms": [
              {
                "display_name": "4-01",
                "room_no": "01"
              },
              {
                "display_name": "4-02",
                "room_no": "02"
              },
              {
                "display_name": "4-03",
                "room_no": "03"
              },
              {
                "display_name": "4-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "5",
            "floor_no": 5,
            "rooms": [
              {
                "display_name": "5-01",
                "room_no": "01"
              },
              {
                "display_name": "5-02",
                "room_no": "02"
              },
              {
                "display_name": "5-03",
                "room_no": "03"
              },
              {
                "display_name": "5-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "6",
            "floor_no": 6,
            "rooms": [
              {
                "display_name": "6-01",
                "room_no": "01"
              },
              {
                "display_name": "6-02",
                "room_no": "02"
              },
              {
                "display_name": "6-03",
                "room_no": "03"
              },
              {
                "display_name": "6-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "7",
            "floor_no": 7,
            "rooms": [
              {
                "display_name": "7-01",
                "room_no": "01"
              },
              {
                "display_name": "7-02",
                "room_no": "02"
              },
              {
                "display_name": "7-03",
                "room_no": "03"
              },
              {
                "display_name": "7-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "8",
            "floor_no": 8,
            "rooms": [
              {
                "display_name": "8-01",
                "room_no": "01"
              },
              {
                "display_name": "8-02",
                "room_no": "02"
              },
              {
                "display_name": "8-03",
                "room_no": "03"
              },
              {
                "display_name": "8-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "9",
            "floor_no": 9,
            "rooms": [
              {
                "display_name": "9-01",
                "room_no": "01"
              },
              {
                "display_name": "9-02",
                "room_no": "02"
              },
              {
                "display_name": "9-03",
                "room_no": "03"
              },
              {
                "display_name": "9-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          },
          {
            "floor_label": "10",
            "floor_no": 10,
            "rooms": [
              {
                "display_name": "10-01",
                "room_no": "01"
              },
              {
                "display_name": "10-02",
                "room_no": "02"
              },
              {
                "display_name": "10-03",
                "room_no": "03"
              },
              {
                "display_name": "10-04",
                "room_no": "04"
              }
            ],
            "usage": "residential"
          }
        ],
        "name": "2单元",
        "room_count": 40,
        "unit_no": 2
      }
    ],
    "warnings": []
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-06 原子创建楼栋并生成 2 个单元和 79 个户号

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
  "default_rooms_per_floor": 4,
  "floor_overrides": [
    {
      "end_floor": 4,
      "rooms_per_floor": 3,
      "start_floor": 4,
      "unit_no": 1,
      "usage": "residential"
    }
  ],
  "highest_floor": 10,
  "name": "  1号   楼  ",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "6524f17eace33800bbd6708fa86cf4376a7ccfb0c663c1547f1ee4a277b53f0c",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    },
    {
      "name": "2单元",
      "unit_no": 2
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "community_id": "<generated-uuid-03>",
    "floor_count": 10,
    "idempotency_replayed": false,
    "name": "1号 楼",
    "room_count": 79,
    "special_floor_count": 1,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-07 相同幂等键重放且不重复生成户号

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
  "default_rooms_per_floor": 4,
  "floor_overrides": [
    {
      "end_floor": 4,
      "rooms_per_floor": 3,
      "start_floor": 4,
      "unit_no": 1,
      "usage": "residential"
    }
  ],
  "highest_floor": 10,
  "name": "  1号   楼  ",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "6524f17eace33800bbd6708fa86cf4376a7ccfb0c663c1547f1ee4a277b53f0c",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    },
    {
      "name": "2单元",
      "unit_no": 2
    }
  ]
}
```

### 响应内容

```json
{
  "data": {
    "building_id": "<generated-uuid-09>",
    "community_id": "<generated-uuid-03>",
    "floor_count": 10,
    "idempotency_replayed": true,
    "name": "1号 楼",
    "room_count": 79,
    "special_floor_count": 1,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 2
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 相同幂等键更换请求体被拒绝

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
- 响应状态码：`409`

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
  "default_rooms_per_floor": 4,
  "floor_overrides": [
    {
      "end_floor": 4,
      "rooms_per_floor": 3,
      "start_floor": 4,
      "unit_no": 1,
      "usage": "residential"
    }
  ],
  "highest_floor": 10,
  "name": "2号楼",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "6524f17eace33800bbd6708fa86cf4376a7ccfb0c663c1547f1ee4a277b53f0c",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    },
    {
      "name": "2单元",
      "unit_no": 2
    }
  ]
}
```

### 响应内容

```json
{
  "error": {
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "楼栋结构已变化，请重新预览后再提交",
    "request_id": "<request-id>"
  }
}
```

## API-09 不同幂等键创建同名楼栋返回冲突明细

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/buildings`
- 响应状态码：`409`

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
  "default_rooms_per_floor": 4,
  "floor_overrides": [
    {
      "end_floor": 4,
      "rooms_per_floor": 3,
      "start_floor": 4,
      "unit_no": 1,
      "usage": "residential"
    }
  ],
  "highest_floor": 10,
  "name": "  1号   楼  ",
  "numbering_style": "floor_dash_sequence",
  "preview_fingerprint": "6524f17eace33800bbd6708fa86cf4376a7ccfb0c663c1547f1ee4a277b53f0c",
  "skipped_floors": [],
  "start_floor": 1,
  "units": [
    {
      "name": "1单元",
      "unit_no": 1
    },
    {
      "name": "2单元",
      "unit_no": 2
    }
  ]
}
```

### 响应内容

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "details": {
      "conflicts": [
        "name"
      ]
    },
    "message": "当前小区已存在同名楼栋",
    "request_id": "<request-id>"
  }
}
```

## API-10 楼栋列表返回服务端生成数量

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
        "name": "1号 楼",
        "overdue_count": 0,
        "room_count": 79,
        "status": "active",
        "unit_count": 2,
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

## API-11 楼栋详情返回两个单元和生成配置

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/2dec5339-ace1-4e07-90ec-8ae247e894d8`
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
    "community_id": "<generated-uuid-03>",
    "floor_count": 10,
    "generation": {
      "default_rooms_per_floor": 4,
      "excluded_room_numbers": [],
      "floor_overrides": [
        {
          "end_floor": 4,
          "numbering_style": null,
          "room_numbers": [],
          "rooms_per_floor": 3,
          "start_floor": 4,
          "unit_no": 1,
          "usage": "residential"
        }
      ],
      "highest_floor": 10,
      "mode": "rules",
      "numbering_style": "floor_dash_sequence",
      "skipped_floors": [],
      "start_floor": 1,
      "units": [
        {
          "default_rooms_per_floor": null,
          "name": "1单元",
          "unit_no": 1
        },
        {
          "default_rooms_per_floor": null,
          "name": "2单元",
          "unit_no": 2
        }
      ],
      "version": 2
    },
    "name": "1号 楼",
    "room_count": 79,
    "status": "active",
    "tenant_id": "<generated-uuid-02>",
    "unit_count": 2,
    "units": [
      {
        "name": "1单元",
        "room_count": 39,
        "status": "active",
        "unit_id": "<generated-uuid-12>",
        "unit_no": 1
      },
      {
        "name": "2单元",
        "room_count": 40,
        "status": "active",
        "unit_id": "<generated-uuid-13>",
        "unit_no": 2
      }
    ],
    "version": 1
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-12 另一个物业负责人登录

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
    "consented_at": "2026-08-10T09:00:00+08:00",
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
      "id": "<generated-uuid-14>",
      "requires_onboarding": true,
      "status": "active"
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-13 创建第二个独立物业作用域

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/tenants`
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
  "community_name": "虚构跨租户小区",
  "tenant_name": "虚构跨租户物业"
}
```

### 响应内容

```json
{
  "data": {
    "community_id": "<generated-uuid-16>",
    "group_id": "<generated-uuid-17>",
    "idempotency_replayed": false,
    "membership_id": "<generated-uuid-18>",
    "subscription_id": "<generated-uuid-19>",
    "tenant_id": "<generated-uuid-15>",
    "trial_ends_at": "2026-11-19T17:23:22.861721Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:22.861721Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 跨租户读取楼栋按不存在处理

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/buildings/2dec5339-ace1-4e07-90ec-8ae247e894d8`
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
