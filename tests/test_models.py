from datetime import datetime, timezone
import pytest
from echotrace.models import EventValidationError, SecurityEvent, parse_timestamp
from echotrace.normalization import normalize_event


def test_timestamp_normalized_to_utc():
    assert parse_timestamp("2026-01-01T12:00:00+05:30") == datetime(2026,1,1,6,30,tzinfo=timezone.utc)


def test_naive_timestamp_rejected():
    with pytest.raises(EventValidationError, match="timezone"):
        parse_timestamp("2026-01-01T12:00:00")


def test_event_type_normalized():
    event = normalize_event({"timestamp":"2026-01-01T00:00:00Z","source":"host","subject":"p","object":"f","event_type":"FILE.WRITE"})
    assert event.event_type == "file.write"


def test_generated_id_is_deterministic():
    raw = {"timestamp":"2026-01-01T00:00:00Z","source":"host","subject":"p","object":"f","event_type":"file.write","attributes":{"bytes":5}}
    assert normalize_event(raw).event_id == normalize_event(raw).event_id


def test_non_json_attribute_rejected():
    with pytest.raises(EventValidationError, match="non-JSON"):
        SecurityEvent("e1", parse_timestamp("2026-01-01T00:00:00Z"), "s", "p", "f", "file.write", {"bad": object()})
