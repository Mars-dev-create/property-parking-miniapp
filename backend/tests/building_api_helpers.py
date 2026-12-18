from uuid import uuid4

from httpx import AsyncClient, Response

from tests.api_evidence import ApiEvidenceRecorder


def building_plan(
    name: str,
    *,
    room_count: int = 1,
    start_floor: int = 1,
    highest_floor: int = 1,
) -> dict[str, object]:
    return {
        "name": name,
        "start_floor": start_floor,
        "highest_floor": highest_floor,
        "default_rooms_per_floor": room_count,
        "numbering_style": "floor_dash_sequence",
        "skipped_floors": [],
        "units": [{"unit_no": 1, "name": "1单元"}],
        "floor_overrides": [],
    }


async def preview_and_create_building(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
    title: str,
    plan: dict[str, object],
) -> Response:
    preview = await recorder.request(
        client,
        title=f"预览{title}最终结构",
        method="POST",
        path="/api/v1/buildings/actions/preview",
        headers=auth,
        json_body=plan,
    )
    assert preview.status_code == 200
    return await recorder.request(
        client,
        title=title,
        method="POST",
        path="/api/v1/buildings",
        headers={**auth, "Idempotency-Key": str(uuid4())},
        json_body={
            **plan,
            "preview_fingerprint": preview.json()["data"]["preview_fingerprint"],
        },
    )
