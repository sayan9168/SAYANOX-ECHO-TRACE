"""Validated event model and deterministic serialization."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from typing import Any, Mapping


class EventValidationError(ValueError):
    """Invalid or ambiguous security event input."""


def parse_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        candidate = value.strip()
        if candidate.endswith("Z"):
            candidate = candidate[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise EventValidationError(f"invalid ISO-8601 timestamp: {value!r}") from exc
    else:
        raise EventValidationError("timestamp must be an ISO-8601 string or datetime")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise EventValidationError("timestamp must include a timezone offset")
    return parsed.astimezone(timezone.utc)


def _text(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EventValidationError(f"{name} must be a non-empty string")
    value = value.strip()
    if len(value) > 512:
        raise EventValidationError(f"{name} exceeds 512 characters")
    return value


def _validate_json(value: Any, path: str = "attributes") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EventValidationError(f"{path} must not contain NaN or infinity")
        return
    if isinstance(value, list):
        for i, item in enumerate(value):
            _validate_json(item, f"{path}[{i}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise EventValidationError(f"{path} keys must be strings")
            _validate_json(item, f"{path}.{key}")
        return
    raise EventValidationError(f"{path} contains non-JSON value {type(value).__name__}")


@dataclass(frozen=True, slots=True)
class SecurityEvent:
    event_id: str
    timestamp: datetime
    source: str
    subject: str
    object: str
    event_type: str
    attributes: Mapping[str, Any]

    def __post_init__(self) -> None:
        for field in ("event_id", "source", "subject", "object"):
            object.__setattr__(self, field, _text(field, getattr(self, field)))
        kind = _text("event_type", self.event_type).lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.:-]{0,127}", kind):
            raise EventValidationError("event_type contains unsupported characters")
        object.__setattr__(self, "event_type", kind)
        object.__setattr__(self, "timestamp", parse_timestamp(self.timestamp))
        if not isinstance(self.attributes, Mapping):
            raise EventValidationError("attributes must be a JSON object")
        attrs = dict(self.attributes)
        _validate_json(attrs)
        object.__setattr__(self, "attributes", attrs)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "event_id": self.event_id,
            "timestamp": self.timestamp.isoformat(timespec="microseconds").replace("+00:00", "Z"),
            "source": self.source,
            "subject": self.subject,
            "object": self.object,
            "event_type": self.event_type,
            "attributes": dict(self.attributes),
        }

    def canonical_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

    def digest(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()
