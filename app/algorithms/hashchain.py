"""Pure canonical JSON serialization and SHA-256 hash-chain verification."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, is_dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

GENESIS_HASH = "0" * 64


def _normalize_for_json(obj: Any) -> Any:
    if obj is None or isinstance(obj, bool | int | str):
        return obj
    if isinstance(obj, float):
        return obj
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, datetime):
        dt = obj.replace(tzinfo=UTC) if obj.tzinfo is None else obj.astimezone(UTC)
        return dt.isoformat()
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, UUID):
        return str(obj)
    if is_dataclass(obj) and not isinstance(obj, type):
        return _normalize_for_json(asdict(obj))
    if isinstance(obj, Mapping):
        return {
            str(k): _normalize_for_json(v)
            for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))
        }
    if isinstance(obj, set | frozenset):
        normed = [_normalize_for_json(v) for v in obj]
        return sorted(normed, key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(obj, Sequence):
        return [_normalize_for_json(v) for v in obj]
    return str(obj)


def canonical_json(obj: Any) -> str:
    """Serialize ``obj`` deterministically with sorted keys and zero whitespace.

    Complexity: O(N log K) time where N is total serialized elements and K max dict keys.
    """
    return json.dumps(
        _normalize_for_json(obj),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def sha256_hex(data: bytes | str) -> str:
    """Return lowercase 64-char SHA-256 hex digest. Complexity: O(len(data))."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def chain_hash(prev_hash: str, payload: Any) -> str:
    """Compute ``SHA256(prev_hash + canonical_json(payload))``.

    Complexity: O(S) where S is the serialized payload length.
    """
    return sha256_hex(prev_hash + canonical_json(payload))


def verify_chain(entries: Sequence[Mapping[str, Any]]) -> tuple[bool, int | None]:
    """Verify a hash chain ordered by sequence/index.

    Each entry mapping must expose ``prev_hash``, ``hash``, and ``payload``.
    Returns ``(True, None)`` when valid, or ``(False, first_broken_index)``.

    Complexity: O(N * S) time, O(S) extra space where N is chain length.
    """
    expected_prev = GENESIS_HASH
    for idx, entry in enumerate(entries):
        prev_h = entry["prev_hash"]
        cur_h = entry["hash"]
        payload = entry["payload"]
        if prev_h != expected_prev:
            return False, idx
        if chain_hash(prev_h, payload) != cur_h:
            return False, idx
        expected_prev = cur_h
    return True, None
