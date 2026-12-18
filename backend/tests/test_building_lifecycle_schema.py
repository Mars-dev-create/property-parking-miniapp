import importlib.util
from pathlib import Path


def load_revision():
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260811_0006_building_lifecycle_room_details.py"
    )
    spec = importlib.util.spec_from_file_location("building_lifecycle_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_building_lifecycle_revision_extends_building_schema_linearly() -> None:
    revision = load_revision()

    assert revision.revision == "20260811_0006"
    assert revision.down_revision == "20260810_0005"
