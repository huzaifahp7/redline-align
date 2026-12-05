import pytest

from redline_align.artifacts import write_json
from redline_align.data.transport_recovery import transport_only_caches


def cache(root, name, rid, statuses, *, received=False):
    directory = root / "api_cache" / name
    write_json(directory / "request.json", {"request_id": rid})
    for i, status in enumerate(statuses, 1):
        write_json(directory / f"attempt-{i}.json", {"status": status})
    if received:
        write_json(directory / "response.json", {"content": "malformed but received"})
    return directory


def test_only_unreturned_transport_attempts_can_be_requeued(tmp_path):
    cache(tmp_path, "failed-three", "case-c1/pass-1", ["transport_failure"] * 3)
    cache(tmp_path, "failed-partial", "case-c2/pass-1", ["transport_failure"])
    cache(tmp_path, "not-dispatched", "case-c3/pass-1", [])
    cache(tmp_path, "returned-invalid", "case-c4/pass-1", ["received"], received=True)
    chosen = transport_only_caches(tmp_path)
    assert set(chosen) == {"case-c1/pass-1", "case-c2/pass-1"}
    assert chosen["case-c1/pass-1"]["prior_attempts"] == 3
    assert len(chosen["case-c1/pass-1"]["original_files_sha256"]) == 4


@pytest.mark.parametrize(
    "rid,status",
    [
        ("case-c1/pass-2", "transport_failure"),
        ("case-c1/pass-1", "received"),
        ("case-c1", "transport_failure"),
    ],
)
def test_recovery_does_not_reselect_received_or_calibration_outcomes(tmp_path, rid, status):
    cache(tmp_path, "blocked", rid, [status])
    with pytest.raises(ValueError, match="restricted"):
        transport_only_caches(tmp_path)
