# 生产化 Excel 基础数据导入 API 自动化验收记录

> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID 与过期时间均已脱敏或稳定化。

## 执行方式

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_import_api.py
```

共记录 **14** 次 API 请求。

## API-01 第一物业负责人登录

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

## API-02 创建虚构导入物业甲导入作用域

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
  "community_name": "虚构导入小区甲",
  "tenant_name": "虚构导入物业甲"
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
    "trial_ends_at": "2026-11-19T17:23:48.399490Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:48.399490Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-03 下载官方 Excel 导入模板

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/imports/template`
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
  "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "sha256": "5f47160aeb1f801ff382fef8a500b4cbe38c8d4fa19fe160ad1668b1a546e191",
  "size_bytes": 13037
}
```

## API-04 上传存在重复主业主的工作簿并逐行预检

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/preflight`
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
  "file": {
    "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "filename": "错误基础数据.xlsx",
    "size_bytes": 13490
  }
}
```

### 响应内容

```json
{
  "data": {
    "can_confirm": false,
    "errors": [
      {
        "column": "整行",
        "message": "同一户号只能有一位主业主",
        "row": 503,
        "sheet": "人员"
      }
    ],
    "expires_at": "<timestamp>",
    "import_id": "<generated-uuid-08>",
    "original_name": "错误基础数据.xlsx",
    "size_bytes": 13490,
    "status": "invalid",
    "summary": {
      "building_count": 1,
      "error_count": 1,
      "person_binding_count": 1,
      "person_count": 1,
      "room_count": 4,
      "vehicle_binding_count": 1,
      "vehicle_count": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-05 下载不回显敏感原值的 Excel 错误报告

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/imports/8bdee9ea-3910-45d9-b1ff-82a3107ef96c/errors`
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
  "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "sha256": "fdf055488a3d453d74632160fd1dc1487b615e8d025aa7e5901ec838a746be9f",
  "size_bytes": 5184
}
```

## API-06 无效预检禁止确认且不产生业务数据

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/8bdee9ea-3910-45d9-b1ff-82a3107ef96c/actions/confirm`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-09>"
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
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "import preflight is not confirmable",
    "request_id": "<request-id>"
  }
}
```

## API-07 上传有效楼栋人员车辆工作簿并完成预检

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/preflight`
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
  "file": {
    "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "filename": "有效基础数据.xlsx",
    "size_bytes": 13419
  }
}
```

### 响应内容

```json
{
  "data": {
    "can_confirm": true,
    "errors": [],
    "expires_at": "<timestamp>",
    "import_id": "<generated-uuid-10>",
    "original_name": "有效基础数据.xlsx",
    "size_bytes": 13419,
    "status": "preflight_ready",
    "summary": {
      "building_count": 1,
      "error_count": 0,
      "person_binding_count": 1,
      "person_count": 1,
      "room_count": 4,
      "vehicle_binding_count": 1,
      "vehicle_count": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-08 幂等确认并在单事务中导入全部基础数据

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/77292cf9-34e3-4ee6-9637-8b990b95dd30/actions/confirm`
- 响应状态码：`200`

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
  "data": {
    "idempotency_replayed": false,
    "import_id": "<generated-uuid-10>",
    "imported_at": "2026-10-20T17:23:49.754522Z",
    "status": "completed",
    "summary": {
      "building_count": 1,
      "error_count": 0,
      "person_binding_count": 1,
      "person_count": 1,
      "room_count": 4,
      "vehicle_binding_count": 1,
      "vehicle_count": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-09 相同幂等键重放不重复导入

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/77292cf9-34e3-4ee6-9637-8b990b95dd30/actions/confirm`
- 响应状态码：`200`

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
  "data": {
    "idempotency_replayed": true,
    "import_id": "<generated-uuid-10>",
    "imported_at": "2026-10-20T17:23:49.754522Z",
    "status": "completed",
    "summary": {
      "building_count": 1,
      "error_count": 0,
      "person_binding_count": 1,
      "person_count": 1,
      "room_count": 4,
      "vehicle_binding_count": 1,
      "vehicle_count": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-10 上传用于过期边界验收的有效工作簿

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/preflight`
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
  "file": {
    "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "filename": "过期边界基础数据.xlsx",
    "size_bytes": 13424
  }
}
```

### 响应内容

```json
{
  "data": {
    "can_confirm": false,
    "errors": [
      {
        "column": "楼栋名称",
        "message": "当前小区已存在同名楼栋",
        "row": 2,
        "sheet": "楼栋户号"
      },
      {
        "column": "车牌号",
        "message": "当前物业已存在相同车辆，请在导入后使用车辆搜索绑定",
        "row": 502,
        "sheet": "车辆"
      }
    ],
    "expires_at": "<timestamp>",
    "import_id": "<generated-uuid-12>",
    "original_name": "过期边界基础数据.xlsx",
    "size_bytes": 13424,
    "status": "invalid",
    "summary": {
      "building_count": 1,
      "error_count": 2,
      "person_binding_count": 1,
      "person_count": 1,
      "room_count": 4,
      "vehicle_binding_count": 1,
      "vehicle_count": 1
    }
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-11 过期预检禁止确认

- 请求方法：`POST`
- 接口地址：`http://testserver/api/v1/imports/5cace411-f0fa-4570-8c06-bbf1caa2e996/actions/confirm`
- 响应状态码：`409`

### 请求头

```json
{
  "Authorization": "<redacted:authorization>",
  "Idempotency-Key": "<generated-uuid-13>"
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
    "code": "STATE_CONFLICT",
    "details": {},
    "message": "import preflight has expired",
    "request_id": "<request-id>"
  }
}
```

## API-12 第二物业负责人登录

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

## API-13 创建虚构导入物业乙导入作用域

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
  "community_name": "虚构导入小区乙",
  "tenant_name": "虚构导入物业乙"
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
    "trial_ends_at": "2026-11-19T17:23:50.414801Z",
    "trial_plan_code": "TRIAL",
    "trial_starts_at": "2026-10-20T17:23:50.414801Z"
  },
  "meta": {
    "request_id": "<request-id>"
  }
}
```

## API-14 其他租户不能读取第一物业导入错误报告

- 请求方法：`GET`
- 接口地址：`http://testserver/api/v1/imports/8bdee9ea-3910-45d9-b1ff-82a3107ef96c/errors`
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
    "message": "当前小区中不存在该导入任务",
    "request_id": "<request-id>"
  }
}
```
