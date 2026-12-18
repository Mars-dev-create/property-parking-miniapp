from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from app.domains.parking.schemas import (
    CreateParkingLedgerRequest,
    ExplicitParkingSpaceInput,
    ParkingIntersectionOverride,
    ParkingLedgerPreviewData,
    ParkingPreviewGroupData,
    ParkingPreviewIssueData,
    ParkingPreviewSpaceData,
    ParkingRulesInput,
    ParkingSpaceAttributeOverride,
    ParkingSpaceAttributes,
    PreviewParkingLedgerRequest,
)

MAX_PARKING_SPACES = 1000


class ParkingPreviewConflictError(RuntimeError):
    pass


class ParkingPreviewInvalidError(RuntimeError):
    pass


class ParkingStateConflictError(RuntimeError):
    pass


class ParkingSpaceNotFoundError(RuntimeError):
    pass


class ParkingRelationshipNotFoundError(RuntimeError):
    pass


class ParkingRelationshipDuplicateError(RuntimeError):
    pass


class ParkingPrimaryRelationshipConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class _PreviewSpace:
    space_no: str
    floor_label: str
    zone_name: str
    position_order: int
    space_type: str
    charging_enabled: bool
    mechanical_level: str | None
    parent_space_no: str | None = None

    def response(self) -> ParkingPreviewSpaceData:
        return ParkingPreviewSpaceData(**self.__dict__)


def _apply_attributes(
    current: ParkingSpaceAttributes,
    override: ParkingSpaceAttributeOverride,
) -> ParkingSpaceAttributes:
    values = current.model_dump()
    changed = {
        field: getattr(override, field)
        for field in ("space_type", "charging_enabled", "mechanical_level")
        if field in override.model_fields_set
    }
    if changed.get("space_type") not in {None, "mechanical"}:
        changed.setdefault("mechanical_level", None)
    values.update(changed)
    return ParkingSpaceAttributes.model_validate(values)


def _rule_lookup[RuleT](
    items: list[RuleT],
    key: Callable[[RuleT], object],
) -> dict[object, RuleT]:
    return {key(item): item for item in items}


def _rules_spaces(rules: ParkingRulesInput) -> list[_PreviewSpace]:
    floor_overrides = _rule_lookup(rules.floor_overrides, lambda item: item.floor_label)
    zone_overrides = _rule_lookup(rules.zone_overrides, lambda item: item.zone_name)
    intersection_overrides = _rule_lookup(
        rules.intersection_overrides,
        lambda item: (item.floor_label, item.zone_name),
    )
    spaces: list[_PreviewSpace] = []
    for segment in rules.segments:
        attributes = rules.defaults
        floor_override = floor_overrides.get(segment.floor_label)
        if floor_override is not None:
            attributes = _apply_attributes(attributes, floor_override)
        zone_override = zone_overrides.get(segment.zone_name)
        if zone_override is not None:
            attributes = _apply_attributes(attributes, zone_override)
        intersection_override: ParkingIntersectionOverride | None = intersection_overrides.get(
            (segment.floor_label, segment.zone_name)
        )
        if intersection_override is not None:
            attributes = _apply_attributes(attributes, intersection_override)
        for offset in range(segment.count):
            number = str(segment.start_number + offset).zfill(segment.number_width)
            spaces.append(
                _PreviewSpace(
                    space_no=f"{segment.number_prefix}{number}",
                    floor_label=segment.floor_label,
                    zone_name=segment.zone_name,
                    position_order=offset + 1,
                    space_type=attributes.space_type,
                    charging_enabled=attributes.charging_enabled,
                    mechanical_level=attributes.mechanical_level,
                )
            )
    return spaces


def _explicit_space(item: ExplicitParkingSpaceInput) -> _PreviewSpace:
    return _PreviewSpace(
        space_no=item.space_no,
        floor_label=item.floor_label,
        zone_name=item.zone_name,
        position_order=item.position_order,
        space_type=item.space_type,
        charging_enabled=item.charging_enabled,
        mechanical_level=item.mechanical_level,
        parent_space_no=item.parent_space_no,
    )


def _issue(
    severity: str,
    code: str,
    message: str,
    space_nos: list[str] | None = None,
) -> ParkingPreviewIssueData:
    return ParkingPreviewIssueData(
        severity=severity,
        code=code,
        message=message,
        space_nos=space_nos or [],
    )


def _duplicate_conflicts(spaces: list[_PreviewSpace]) -> list[ParkingPreviewIssueData]:
    conflicts: list[ParkingPreviewIssueData] = []
    number_counts = Counter(space.space_no for space in spaces)
    duplicate_numbers = sorted(number for number, count in number_counts.items() if count > 1)
    if duplicate_numbers:
        conflicts.append(
            _issue(
                "conflict",
                "DUPLICATE_SPACE_NUMBER",
                "台账内存在重复车位编号",
                duplicate_numbers,
            )
        )
    position_groups: defaultdict[tuple[str, str, int], list[str]] = defaultdict(list)
    for space in spaces:
        position_groups[(space.floor_label, space.zone_name, space.position_order)].append(
            space.space_no
        )
    duplicate_positions = sorted(
        number for numbers in position_groups.values() if len(numbers) > 1 for number in numbers
    )
    if duplicate_positions:
        conflicts.append(
            _issue(
                "conflict",
                "DUPLICATE_LAYOUT_POSITION",
                "同一楼层和分区内存在重复顺序",
                duplicate_positions,
            )
        )
    return conflicts


def _relationship_issues(
    spaces: list[_PreviewSpace],
) -> tuple[list[ParkingPreviewIssueData], list[ParkingPreviewIssueData]]:
    conflicts: list[ParkingPreviewIssueData] = []
    warnings: list[ParkingPreviewIssueData] = []
    by_number = {space.space_no: space for space in spaces}
    missing: list[str] = []
    invalid_scope: list[str] = []
    invalid_type: list[str] = []
    invalid_mechanical_group: list[str] = []
    for space in spaces:
        if space.parent_space_no is None:
            if space.space_type in {"tandem", "mechanical"}:
                warnings.append(
                    _issue(
                        "warning",
                        "RELATION_NOT_SET",
                        f"{space.space_no} 尚未设置父车位关系，可在显式清单中补充",
                        [space.space_no],
                    )
                )
            continue
        parent = by_number.get(space.parent_space_no)
        if parent is None:
            missing.append(space.space_no)
            continue
        if parent.floor_label != space.floor_label or parent.zone_name != space.zone_name:
            invalid_scope.append(space.space_no)
        if parent.space_type != space.space_type:
            invalid_type.append(space.space_no)
        if space.space_type == "mechanical" and parent.mechanical_level == space.mechanical_level:
            invalid_mechanical_group.append(space.space_no)
    for code, message, values in (
        ("PARENT_NOT_FOUND", "父车位编号不存在", missing),
        ("PARENT_SCOPE_MISMATCH", "父子车位必须位于同一楼层和分区", invalid_scope),
        ("PARENT_TYPE_MISMATCH", "父子车位类型必须一致", invalid_type),
        (
            "MECHANICAL_LEVEL_CONFLICT",
            "机械父子车位不能使用相同层位",
            invalid_mechanical_group,
        ),
    ):
        if values:
            conflicts.append(_issue("conflict", code, message, sorted(values)))

    visiting: set[str] = set()
    visited: set[str] = set()
    cycle_nodes: set[str] = set()

    def visit(number: str) -> None:
        if number in visited:
            return
        if number in visiting:
            cycle_nodes.add(number)
            return
        visiting.add(number)
        parent_number = by_number[number].parent_space_no
        if parent_number in by_number:
            visit(parent_number)
            if parent_number in cycle_nodes:
                cycle_nodes.add(number)
        visiting.remove(number)
        visited.add(number)

    for number in by_number:
        visit(number)
    if cycle_nodes:
        conflicts.append(
            _issue(
                "conflict",
                "PARENT_RELATION_CYCLE",
                "父子车位关系不能形成循环",
                sorted(cycle_nodes),
            )
        )
    return conflicts, warnings


def _canonical_space(space: _PreviewSpace) -> dict[str, object]:
    return {
        "space_no": space.space_no,
        "floor_label": space.floor_label,
        "zone_name": space.zone_name,
        "position_order": space.position_order,
        "space_type": space.space_type,
        "charging_enabled": space.charging_enabled,
        "mechanical_level": space.mechanical_level,
        "parent_space_no": space.parent_space_no,
    }


def _fingerprint(payload: PreviewParkingLedgerRequest, spaces: list[_PreviewSpace]) -> str:
    canonical = {
        "input": payload.model_dump(mode="json", exclude_none=True),
        "spaces": [_canonical_space(space) for space in spaces],
    }
    encoded = json.dumps(
        canonical,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def preview_parking_ledger(payload: PreviewParkingLedgerRequest) -> ParkingLedgerPreviewData:
    if payload.generation_mode == "rules":
        assert payload.rules is not None
        spaces = _rules_spaces(payload.rules)
    else:
        assert payload.explicit_spaces is not None
        spaces = [_explicit_space(item) for item in payload.explicit_spaces]
    spaces.sort(
        key=lambda item: (
            item.floor_label,
            item.zone_name,
            item.position_order,
            item.space_no,
        )
    )
    conflicts = _duplicate_conflicts(spaces)
    relationship_conflicts, warnings = _relationship_issues(spaces)
    conflicts.extend(relationship_conflicts)
    if len(spaces) > MAX_PARKING_SPACES:
        conflicts.append(
            _issue(
                "conflict",
                "SPACE_LIMIT_EXCEEDED",
                "单个台账最多允许 1000 个车位",
            )
        )
    elif len(spaces) >= 500:
        warnings.append(
            _issue(
                "warning",
                "LARGE_LEDGER",
                "当前预览车位较多，创建前请重点核对编号范围",
            )
        )
    grouped: defaultdict[tuple[str, str], list[ParkingPreviewSpaceData]] = defaultdict(list)
    for space in spaces:
        grouped[(space.floor_label, space.zone_name)].append(space.response())
    groups = [
        ParkingPreviewGroupData(floor_label=floor, zone_name=zone, spaces=items)
        for (floor, zone), items in grouped.items()
    ]
    valid = not conflicts
    return ParkingLedgerPreviewData(
        ledger_name=payload.ledger_name,
        generation_mode=payload.generation_mode,
        total_spaces=len(spaces),
        valid=valid,
        fingerprint=_fingerprint(payload, spaces) if valid else None,
        conflicts=conflicts,
        warnings=warnings,
        groups=groups,
    )


def assert_parking_preview_fingerprint(
    payload: CreateParkingLedgerRequest,
) -> ParkingLedgerPreviewData:
    preview_payload = PreviewParkingLedgerRequest.model_validate(
        payload.model_dump(mode="json", exclude={"preview_fingerprint", "version"})
    )
    preview = preview_parking_ledger(preview_payload)
    if not preview.valid or preview.fingerprint is None:
        raise ParkingPreviewInvalidError("parking preview contains conflicts")
    if preview.fingerprint != payload.preview_fingerprint:
        raise ParkingPreviewConflictError("parking preview fingerprint changed")
    return preview


def build_parking_action_fingerprint(
    *,
    resource_id: object | None,
    action: str,
    payload: dict[str, object],
) -> str:
    encoded = json.dumps(
        {
            "resource_id": str(resource_id) if resource_id is not None else None,
            "action": action,
            "payload": payload,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()
