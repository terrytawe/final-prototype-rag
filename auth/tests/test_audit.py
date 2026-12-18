"""The decision log appends one JSON object per line and never stops a decision."""

import json
from datetime import UTC, datetime

from auth.audit import DecisionLog

MOMENT = datetime(2026, 1, 1, tzinfo=UTC)


def test_records_are_appended_as_json_lines(tmp_path):
    log = DecisionLog(tmp_path / "nested" / "log.jsonl", now=lambda: MOMENT)
    log.record("read", "ALICE", passages=2)
    log.record("refresh", "*", tokens_dropped=3)
    lines = [json.loads(line) for line in log.path.read_text().splitlines()]
    assert lines == [
        {"at": MOMENT.isoformat(), "kind": "read", "user": "ALICE", "passages": 2},
        {"at": MOMENT.isoformat(), "kind": "refresh", "user": "*", "tokens_dropped": 3},
    ]


def test_values_json_cannot_hold_are_written_as_text(tmp_path):
    log = DecisionLog(tmp_path / "log.jsonl")
    entry = log.record("read", "ALICE", expires_at=MOMENT)
    assert json.loads(log.path.read_text())["expires_at"] == str(MOMENT)
    assert entry["expires_at"] == MOMENT


def test_without_a_path_only_the_logger_is_written(caplog):
    caplog.set_level("INFO", logger="auth.decisions")
    DecisionLog().record("write", "ADMIN", allowed=False)
    assert '"kind": "write"' in caplog.text


def test_an_unwritable_log_does_not_raise(tmp_path, caplog):
    blocked = tmp_path / "file"
    blocked.write_text("")
    DecisionLog(blocked / "log.jsonl").record("read", "ALICE")
    assert "could not be written" in caplog.text
