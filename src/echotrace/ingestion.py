"""High-level event ingestion service."""
from typing import Any, Mapping
from .ledger import EvidenceLedger
from .normalization import normalize_event


def ingest_mapping(ledger: EvidenceLedger, raw_event: Mapping[str, Any]) -> bool:
    """Normalize and append an event; return True only for a new ledger row."""
    return ledger.append(normalize_event(raw_event))
