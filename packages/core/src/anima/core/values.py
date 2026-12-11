"""Recursive freezing for immutable, JSON-ish payloads.

The core stores event payloads, world values, and memory data as immutable
structures. ``freeze_value`` converts mutable containers once, at construction
time, so callers cannot mutate shared state through a nested reference.
"""

from __future__ import annotations

from collections.abc import Mapping
from math import isfinite
from types import MappingProxyType

_ATOMIC_TYPES = (type(None), bool, int, float, str, bytes)


def freeze_value(value: object) -> object:
    """Return a recursively immutable copy of ``value``.

    Mappings become read-only mappings with string keys, lists and tuples
    become tuples, and sets become frozensets. Atomic JSON-ish types are
    returned unchanged. Unsupported objects and cycles raise TypeError/ValueError.
    """
    return _freeze(value, active=set())


def _freeze(value: object, active: set[int]) -> object:
    if isinstance(value, float):
        if not isfinite(value):
            raise ValueError("non-finite floats cannot be frozen")
        return value
    if isinstance(value, _ATOMIC_TYPES):
        return value

    if isinstance(value, Mapping):
        marker = id(value)
        if marker in active:
            raise ValueError("cyclic mapping cannot be frozen")
        active.add(marker)
        try:
            frozen: dict[str, object] = {}
            for key, item in value.items():
                if not isinstance(key, str):
                    raise TypeError("mapping keys must be strings")
                frozen[key] = _freeze(item, active)
        finally:
            active.remove(marker)
        return MappingProxyType(frozen)

    if isinstance(value, (list, tuple)):
        marker = id(value)
        if marker in active:
            raise ValueError("cyclic sequence cannot be frozen")
        active.add(marker)
        try:
            return tuple(_freeze(item, active) for item in value)
        finally:
            active.remove(marker)

    if isinstance(value, (set, frozenset)):
        marker = id(value)
        if marker in active:
            raise ValueError("cyclic set cannot be frozen")
        active.add(marker)
        try:
            try:
                return frozenset(_freeze(item, active) for item in value)
            except TypeError as exc:
                raise TypeError("set elements must be hashable after freezing") from exc
        finally:
            active.remove(marker)

    raise TypeError(f"unsupported mutable or custom value: {type(value).__name__}")
