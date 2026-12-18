"""批次改造的回归测试：锁定已修复的具体缺陷。

这些用例针对实际修过的 bug，防止后续改动把问题带回来：
1. settle_arrears 不能写 PropertyFeeBill 上不存在的 paid_at 列
2. 预览模式保存沟通记录必须追加到 communicationLogs（模板渲染的数据源）
3. 底部「保存」不再用 owner_voice 长度拦截住户资料保存
4. openCreate 必须把 conflictPolicy 复位成 abort
"""

from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_ROOT = BACKEND_ROOT.parent / "frontend"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---- 1. 账单状态更新不能碰 paid_at ----


def test_settle_arrears_does_not_set_bill_paid_at() -> None:
    """PropertyFeeBill 只有 issued_at / voided_at，没有 paid_at。

    写 bill.paid_at 会在运行时抛 AttributeError，必须改用 settlement_status 派生状态。
    """

    source = _read(BACKEND_ROOT / "app/domains/billing/postgres_repository.py")
    start = source.index("async def settle_room_arrears")
    end = source.index("async def list_payments", start)
    body = source[start:end]

    assert "bill.paid_at" not in body, "settle_room_arrears 不得写 PropertyFeeBill.paid_at"
    assert "settlement_status(" in body, "账单状态必须由 settlement_status 派生"


def test_property_fee_bill_has_no_paid_at_column() -> None:
    """模型层面确认：这条约束是真实的，不是测试臆造。"""

    model_source = _read(BACKEND_ROOT / "app/models/billing.py")
    start = model_source.index("class PropertyFeeBill(")
    end = model_source.index("class ", start + 10)
    body = model_source[start:end]

    assert "voided_at" in body
    assert "issued_at" in body
    assert "paid_at: Mapped" not in body


# ---- 2/3. 前端沟通记录与保存拦截 ----


def test_preview_mode_appends_to_communication_logs() -> None:
    """模板渲染的是 communicationLogs；只写 communicationHistory 用户看不到变化。"""

    page = _read(FRONTEND_ROOT / "src/pages/building-extra/room-resident/index.vue")
    start = page.index("async function saveCommunicationRecord")
    end = page.index("async function removeCommunicationRecord", start)
    body = page[start:end]

    preview_block = body[body.index("if (previewMode.value)") : body.index("if (!room.value)")]
    assert "communicationLogs.value = [" in preview_block, "预览模式必须追加到 communicationLogs"
    assert "createCommunicationRecord" not in body, "死代码 createCommunicationRecord 应已删除"


def test_resident_save_no_longer_blocks_on_owner_voice_length() -> None:
    """沟通记录已独立成表，底部保存不再提交 owner_voice，不能用它的长度拦截。"""

    page = _read(FRONTEND_ROOT / "src/pages/building-extra/room-resident/index.vue")
    assert "现有沟通字段最多支持 500 字" not in page
    # 提交体里不能再有 owner_voice 赋值（注释里提到该字段是允许的）
    submit_start = page.index("if (!previewMode.value) {")
    submit_end = page.index("}", page.index("resident_count: residentCountValue", submit_start))
    submit_body = page[submit_start:submit_end]
    assert "owner_voice:" not in submit_body, "底部保存不得再提交 owner_voice"


# ---- 4. conflictPolicy 复位 ----


def test_open_create_resets_conflict_policy() -> None:
    """上一次选的 skip/overwrite 不能带到下一次生成，否则会静默作废别人的账单。"""

    page = _read(FRONTEND_ROOT / "src/pages/building-extra/room-fee/index.vue")
    start = page.index("function openCreate(")
    end = page.index("function openCreateWholeYear", start)
    body = page[start:end]

    assert 'conflictPolicy.value = "abort"' in body, "openCreate 必须复位 conflictPolicy"
    assert "conflictPolicy.value = policy" not in body, "openCreate 不应直接采用外部策略"
