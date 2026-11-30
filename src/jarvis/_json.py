"""JSON inputs that require unambiguous object names and standard literals."""

import json


def decode_json(
    data: str | bytes,
    *,
    duplicate: str = "duplicate field",
    constant: str = "non-JSON constant",
) -> object:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError(duplicate)
        return fields

    def reject_constant(_: str) -> object:
        raise ValueError(constant)

    return json.loads(data, object_pairs_hook=unique, parse_constant=reject_constant)
