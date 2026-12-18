from app.schemas.envelope import ErrorResponse

COMMON_ERROR_RESPONSES = {
    400: {"model": ErrorResponse, "description": "请求参数或格式错误"},
    401: {"model": ErrorResponse, "description": "未登录或会话失效"},
    403: {"model": ErrorResponse, "description": "权限或套餐权益不足"},
    404: {"model": ErrorResponse, "description": "资源不存在或不可见"},
    409: {"model": ErrorResponse, "description": "状态、版本或唯一性冲突"},
    422: {"model": ErrorResponse, "description": "业务规则不允许"},
    429: {"model": ErrorResponse, "description": "请求频率受限"},
    500: {"model": ErrorResponse, "description": "服务内部错误"},
    502: {"model": ErrorResponse, "description": "上游服务不可用"},
    503: {"model": ErrorResponse, "description": "派生服务尚未完成初始化或暂不可用"},
}
