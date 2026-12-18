import os

from app.core.worker_liveness import touch_worker_heartbeat, worker_heartbeat_is_fresh


def test_worker_heartbeat_reports_fresh_then_stale(tmp_path) -> None:
    heartbeat = tmp_path / "worker.heartbeat"
    touch_worker_heartbeat(heartbeat, now_epoch_seconds=1_000.0)

    assert worker_heartbeat_is_fresh(
        heartbeat,
        max_age_seconds=20.0,
        now_epoch_seconds=1_020.0,
    )
    assert not worker_heartbeat_is_fresh(
        heartbeat,
        max_age_seconds=20.0,
        now_epoch_seconds=1_020.1,
    )


def test_worker_heartbeat_fails_closed_when_file_is_missing(tmp_path) -> None:
    heartbeat = tmp_path / "missing.heartbeat"

    assert not worker_heartbeat_is_fresh(
        heartbeat,
        max_age_seconds=20.0,
        now_epoch_seconds=1_000.0,
    )


def test_worker_heartbeat_touch_does_not_change_file_contents(tmp_path) -> None:
    heartbeat = tmp_path / "worker.heartbeat"
    heartbeat.write_text("local-worker-only", encoding="utf-8")

    touch_worker_heartbeat(heartbeat, now_epoch_seconds=1_000.0)

    assert heartbeat.read_text(encoding="utf-8") == "local-worker-only"
    assert os.stat(heartbeat).st_mtime == 1_000.0
