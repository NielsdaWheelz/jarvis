"""JSON inputs that require unambiguous object names and standard literals."""

import json
from collections.abc import Callable
from decimal import Decimal
from typing import cast


def decode_json(
    data: str | bytes,
    *,
    duplicate: str = "duplicate field",
    constant: str = "non-JSON constant",
    parse_float: Callable[[str], object] = float,
) -> object:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError(duplicate)
        return fields

    def reject_constant(_: str) -> object:
        raise ValueError(constant)

    return json.loads(
        data,
        object_pairs_hook=unique,
        parse_constant=reject_constant,
        parse_float=parse_float,
    )


def exact_json(value: object) -> str:
    """Render provider JSON with sorted keys and unrounded decimal values."""
    if isinstance(value, dict):
        items = cast(dict[str, object], value)
        return (
            "{"
            + ",".join(
                exact_json(key) + ":" + exact_json(items[key]) for key in sorted(items)
            )
            + "}"
        )
    if isinstance(value, list):
        return (
            "[" + ",".join(exact_json(item) for item in cast(list[object], value)) + "]"
        )
    if isinstance(value, Decimal):
        return str(value)
    return (
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
