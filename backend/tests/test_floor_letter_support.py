"""楼层号归一化与排序的单元测试。

现场楼层不只数字：J 层、Z 层、3A、夹层、设备层都要能录。这里锁定
归一化规则（纯数字校验范围、其余原样大写）、排序规则（数字在前）
以及数据库约束与模型保持一致。
"""

import pytest

from app.domains.buildings.floors import (
    MAX_FLOOR_NO_LENGTH,
    floor_label,
    floor_sort_key,
    is_numeric_floor,
    normalize_floor_no,
    room_display_name,
)


class TestNormalizeNumeric:
    def test_positive(self) -> None:
        assert normalize_floor_no("6") == "6"
        assert normalize_floor_no(18) == "18"

    def test_basement_keeps_sign(self) -> None:
        assert normalize_floor_no("-1") == "-1"
        assert normalize_floor_no("-20") == "-20"

    def test_range_edges_allowed(self) -> None:
        assert normalize_floor_no("200") == "200"
        assert normalize_floor_no("-20") == "-20"

    @pytest.mark.parametrize("value", ["0", "-0", "201", "-21", "1000"])
    def test_out_of_range_rejected(self, value: str) -> None:
        with pytest.raises(ValueError):
            normalize_floor_no(value)


class TestNormalizeLettered:
    def test_single_letter(self) -> None:
        assert normalize_floor_no("J") == "J"
        assert normalize_floor_no("Z") == "Z"

    def test_lowercase_uppercased(self) -> None:
        assert normalize_floor_no("j") == "J"
        assert normalize_floor_no("3a") == "3A"

    def test_digit_letter_mix(self) -> None:
        assert normalize_floor_no("3A") == "3A"
        assert normalize_floor_no("B1") == "B1"
        assert normalize_floor_no("3A1") == "3A1"

    def test_chinese_allowed(self) -> None:
        assert normalize_floor_no("夹层") == "夹层"
        assert normalize_floor_no("设备层") == "设备层"

    def test_surrounding_space_trimmed(self) -> None:
        assert normalize_floor_no("  J  ") == "J"

    def test_empty_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_floor_no("   ")

    def test_too_long_rejected(self) -> None:
        with pytest.raises(ValueError):
            normalize_floor_no("层" * (MAX_FLOOR_NO_LENGTH + 1))


class TestSortKey:
    def test_numeric_before_letter(self) -> None:
        values = ["J", "1", "3A", "2"]
        assert sorted(values, key=floor_sort_key) == ["1", "2", "3A", "J"]

    def test_numeric_sorted_by_value_not_text(self) -> None:
        values = ["10", "2", "1"]
        assert sorted(values, key=floor_sort_key) == ["1", "2", "10"]

    def test_basement_first(self) -> None:
        values = ["1", "-1", "-2"]
        assert sorted(values, key=floor_sort_key) == ["-2", "-1", "1"]

    def test_chinese_after_ascii(self) -> None:
        values = ["夹层", "J"]
        assert sorted(values, key=floor_sort_key) == ["J", "夹层"]


class TestHelpers:
    def test_is_numeric_floor(self) -> None:
        assert is_numeric_floor("12")
        assert is_numeric_floor("-3")
        assert not is_numeric_floor("J")
        assert not is_numeric_floor("3A")

    def test_floor_label_basement(self) -> None:
        assert floor_label("-1") == "B1"
        assert floor_label("-20") == "B20"

    def test_floor_label_others_unchanged(self) -> None:
        assert floor_label("6") == "6"
        assert floor_label("J") == "J"
        assert floor_label("夹层") == "夹层"

    def test_room_display_name(self) -> None:
        assert room_display_name("-1", "S01") == "B1-S01"
        assert room_display_name("J", "J01") == "J-J01"


class TestSchemaAcceptsLetteredFloors:
    def test_create_room_accepts_lettered(self) -> None:
        from app.domains.buildings.schemas import CreateUnitRoomRequest

        for value in ("J", "3A", "夹层", "-1", "200"):
            payload = CreateUnitRoomRequest(
                floor_no=value, room_no="601", version=1
            )
            assert payload.floor_no == normalize_floor_no(value)

    def test_create_room_rejects_zero(self) -> None:
        from app.domains.buildings.schemas import CreateUnitRoomRequest

        with pytest.raises(ValueError):
            CreateUnitRoomRequest(floor_no="0", room_no="601", version=1)

class TestOutputTypeCompatibility:
    """服务端输出：纯数字楼层 int、其余 str，兼容未升级的旧版小程序。"""

    def _grid(self, floor: str):
        import uuid

        from app.domains.buildings.schemas import RoomGridItemData

        return RoomGridItemData(
            room_id=uuid.uuid4(),
            floor_no=floor,
            room_no="01",
            display_name="x",
            status="active",
            living_status="long_stay",
            owner_registration_status="registered",
            billing_year=2026,
            billing_status="unpaid",
            version=1,
        )

    def test_numeric_floor_outputs_int(self) -> None:
        for value in ("12", "-1", "200", "-20"):
            assert self._grid(value).floor_no == int(value)

    def test_lettered_floor_outputs_str(self) -> None:
        for value in ("J", "3A", "夹层", "B1"):
            assert self._grid(value).floor_no == value

    def test_json_payload_types(self) -> None:
        numeric = self._grid("12").model_dump(mode="json")["floor_no"]
        lettered = self._grid("J").model_dump(mode="json")["floor_no"]
        assert isinstance(numeric, int)
        assert isinstance(lettered, str)
