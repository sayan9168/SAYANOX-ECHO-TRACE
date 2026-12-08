"""Normalize external JSON mappings into SecurityEvent objects."""
from __future__ import annotations
import hashlib
import json
from typing import Any, Mapping
from .models import EventValidationError, SecurityEvent, parse_timestamp


def normalize_event(raw: Mapping[str, Any]) -> SecurityEvent:
    if not isinstance(raw, Mapping):
        raise EventValidationError("event must be a JSON object")
    required = ("timestamp", "source", "subject", "object", "event_type")
    missing = [key for key in required if key not in raw]
    if missing:
        raise EventValidationError(f"missing required field(s): {', '.join(missing)}")
    timestamp = parse_timestamp(raw["timestamp"])
    attributes = raw.get("attributes", {})
    if attributes is None:
        attributes = {}
    if not isinstance(attributes, dict):
        raise EventValidationError("attributes must be a JSON object")
    supplied_id = raw.get("event_id")
    if supplied_id is None:
        identity = {
            "timestamp": timestamp.isoformat(timespec="microseconds"),
            "source": raw["source"].strip() if isinstance(raw["source"], str) else raw["source"],
            "subject": raw["subject"].strip() if isinstance(raw["subject"], str) else raw["subject"],
            "object": raw["object"].strip() if isinstance(raw["object"], str) else raw["object"],
            "event_type": raw["event_type"].strip().lower() if isinstance(raw["event_type"], str) else raw["event_type"],
            "attributes": attributes,
        }
        try:
            encoded = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise EventValidationError(f"event cannot be serialized as JSON: {exc}") from exc
        supplied_id = "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return SecurityEvent(
        event_id=supplied_id,
        timestamp=timestamp,
        source=raw["source"],
        subject=raw["subject"],
        object=raw["object"],
        event_type=raw["event_type"],
        attributes=attributes,
    )
