import math
from typing import Literal

from app.domains.parking_map.schemas import ParkingMapValidationIssueData

EXPECTED_LAYERS = {"building", "traffic", "parking", "facility", "annotation"}


def _issue(
    code: str,
    path: str,
    message: str,
    severity: Literal["error", "warning"] = "error",
    *,
    element_ids: list[str] | None = None,
) -> ParkingMapValidationIssueData:
    return ParkingMapValidationIssueData(
        code=code,
        path=path,
        message=message,
        severity=severity,
        element_ids=element_ids or [],
    )


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    numeric = float(value)
    return numeric if math.isfinite(numeric) else None


def _point(value: object) -> tuple[float, float] | None:
    if not isinstance(value, dict):
        return None
    x = _number(value.get("x"))
    y = _number(value.get("y"))
    return (x, y) if x is not None and y is not None else None


def _rotated_rectangle(
    center: tuple[float, float],
    width: float,
    height: float,
    rotation: float,
) -> list[tuple[float, float]]:
    radians = math.radians(rotation)
    cosine = math.cos(radians)
    sine = math.sin(radians)
    half_width = width / 2
    half_height = height / 2
    corners: list[tuple[float, float]] = []
    for local_x, local_y in (
        (-half_width, -half_height),
        (half_width, -half_height),
        (half_width, half_height),
        (-half_width, half_height),
    ):
        corners.append(
            (
                center[0] + local_x * cosine - local_y * sine,
                center[1] + local_x * sine + local_y * cosine,
            )
        )
    return corners


def _polygons_overlap(
    left: list[tuple[float, float]],
    right: list[tuple[float, float]],
    tolerance: float = 0.05,
) -> bool:
    for polygon in (left, right):
        for index, point in enumerate(polygon):
            following = polygon[(index + 1) % len(polygon)]
            axis = (-(following[1] - point[1]), following[0] - point[0])
            length = math.hypot(*axis)
            if length == 0:
                continue
            normal = (axis[0] / length, axis[1] / length)
            left_projection = [x * normal[0] + y * normal[1] for x, y in left]
            right_projection = [x * normal[0] + y * normal[1] for x, y in right]
            if (
                max(left_projection) <= min(right_projection) + tolerance
                or max(right_projection) <= min(left_projection) + tolerance
            ):
                return False
    return True


def _inside_bounds(
    points: list[tuple[float, float]],
    bounds: tuple[float, float, float, float],
) -> bool:
    min_x, min_y, max_x, max_y = bounds
    return all(min_x <= x <= max_x and min_y <= y <= max_y for x, y in points)


def _element_points(element: dict[str, object]) -> list[tuple[float, float]] | None:
    element_type = element.get("type")
    if element_type == "parking-space":
        center = _point(element.get("center"))
        width = _number(element.get("width"))
        length = _number(element.get("length"))
        rotation = _number(element.get("rotation"))
        if center is None or width is None or length is None or rotation is None:
            return None
        if width <= 0 or length <= 0:
            return None
        return _rotated_rectangle(center, width, length, rotation)
    if element_type == "road":
        center_line = element.get("centerLine")
        width = _number(element.get("width"))
        if not isinstance(center_line, list) or len(center_line) < 2 or width is None or width <= 0:
            return None
        points = [_point(item) for item in center_line]
        return (
            None if any(point is None for point in points) else [point for point in points if point]
        )
    if element_type == "column":
        geometry = element.get("geometry")
        if not isinstance(geometry, dict):
            return None
        shape = geometry.get("shape")
        if shape == "circle":
            center = _point(geometry.get("center"))
            radius = _number(geometry.get("radius"))
            if center is None or radius is None or radius <= 0:
                return None
            return [
                (center[0] - radius, center[1] - radius),
                (center[0] + radius, center[1] + radius),
            ]
        if shape == "rectangle":
            center = _point(geometry.get("center"))
            width = _number(geometry.get("width"))
            height = _number(geometry.get("height"))
            rotation = _number(geometry.get("rotation"))
            if (
                center is None
                or width is None
                or height is None
                or rotation is None
                or width <= 0
                or height <= 0
            ):
                return None
            return _rotated_rectangle(center, width, height, rotation)
        if shape == "polygon":
            points = geometry.get("points")
            if not isinstance(points, list) or len(points) < 3:
                return None
            parsed = [_point(item) for item in points]
            return (
                None
                if any(point is None for point in parsed)
                else [point for point in parsed if point]
            )
        return None
    position = _point(element.get("position"))
    rotation = _number(element.get("rotation"))
    if position is None or rotation is None:
        return None
    size = element.get("size")
    if not isinstance(size, dict):
        return [position]
    width = _number(size.get("width"))
    height = _number(size.get("height"))
    if width is None or height is None or width <= 0 or height <= 0:
        return None
    return _rotated_rectangle(position, width, height, rotation)


def validate_professional_document(
    document: dict[str, object],
    *,
    phase: Literal["edit", "publish"],
) -> list[ParkingMapValidationIssueData]:
    issues: list[ParkingMapValidationIssueData] = []
    extension = document.get("editorV2")
    if not isinstance(extension, dict) or extension.get("schemaVersion") != 2:
        return [
            _issue(
                "EDITOR_V2_REQUIRED",
                "editorV2",
                "地图必须先迁移为专业编辑器 V2 文档",
            )
        ]

    layers = extension.get("layers")
    layer_ids = (
        [item.get("id") for item in layers if isinstance(item, dict)]
        if isinstance(layers, list)
        else []
    )
    if set(layer_ids) != EXPECTED_LAYERS or len(layer_ids) != len(EXPECTED_LAYERS):
        issues.append(
            _issue(
                "EDITOR_LAYERS_INVALID",
                "editorV2.layers",
                "地图必须且只能包含建筑、交通、车位、设施和标注五个固定图层",
            )
        )
    grid = extension.get("grid")
    spacing = _number(grid.get("spacing")) if isinstance(grid, dict) else None
    if spacing is None or spacing <= 0:
        issues.append(
            _issue(
                "EDITOR_GRID_INVALID",
                "editorV2.grid.spacing",
                "网格间距必须大于 0 米",
            )
        )

    elements = document.get("elements")
    if not isinstance(elements, list):
        return issues
    if len(elements) > 500:
        issues.append(
            _issue("EDITOR_ELEMENT_LIMIT_EXCEEDED", "elements", "单张地图最多允许 500 个图元")
        )
    bounds_value = document.get("bounds")
    bounds: tuple[float, float, float, float] | None = None
    if isinstance(bounds_value, dict):
        parsed = (
            _number(bounds_value.get("minX")),
            _number(bounds_value.get("minY")),
            _number(bounds_value.get("maxX")),
            _number(bounds_value.get("maxY")),
        )
        if all(value is not None for value in parsed):
            bounds = tuple(float(value) for value in parsed if value is not None)  # type: ignore[assignment]

    parking_polygons: list[tuple[str, list[tuple[float, float]]]] = []
    out_of_bounds: list[str] = []
    for index, raw_element in enumerate(elements):
        if not isinstance(raw_element, dict):
            continue
        element_id = str(raw_element.get("id", ""))
        points = _element_points(raw_element)
        if points is None:
            issues.append(
                _issue(
                    "ELEMENT_GEOMETRY_INVALID",
                    f"elements[{index}]",
                    f"图元 {element_id or index} 的坐标、尺寸或旋转值不合法",
                    element_ids=[element_id] if element_id else [],
                )
            )
            continue
        if bounds is not None and not _inside_bounds(points, bounds):
            out_of_bounds.append(element_id)
        if raw_element.get("type") == "parking-space" and len(points) == 4:
            parking_polygons.append((element_id, points))
    if out_of_bounds:
        issues.append(
            _issue(
                "ELEMENT_OUT_OF_BOUNDS",
                "elements",
                f"{len(out_of_bounds)} 个图元超出地图范围",
                element_ids=out_of_bounds[:20],
            )
        )

    if phase == "publish":
        for left_index, (left_id, left) in enumerate(parking_polygons):
            for right_id, right in parking_polygons[left_index + 1 :]:
                if _polygons_overlap(left, right):
                    issues.append(
                        _issue(
                            "PARKING_SPACES_OVERLAP",
                            "elements",
                            f"车位 {left_id} 与 {right_id} 存在明显重叠",
                            element_ids=[left_id, right_id],
                        )
                    )
        editor = extension.get("editor")
        scene_type = editor.get("sceneType") if isinstance(editor, dict) else None
        types = {item.get("type") for item in elements if isinstance(item, dict)}
        missing = [
            label
            for required_type, label in (
                ("entrance", "入口"),
                ("exit", "出口"),
                ("road", "主要道路"),
            )
            if required_type not in types
        ]
        if missing:
            issues.append(
                _issue(
                    "TRAFFIC_FACILITIES_MISSING",
                    "elements",
                    f"地图缺少{'、'.join(missing)}",
                    "error" if scene_type == "underground" else "warning",
                )
            )
        calibrated = editor.get("calibrated") if isinstance(editor, dict) else False
        if not calibrated:
            issues.append(
                _issue(
                    "MAP_NOT_CALIBRATED",
                    "editorV2.editor.calibrated",
                    "当前地图尚未完成真实距离校准，将按示意图发布",
                    "warning",
                )
            )
    return issues
