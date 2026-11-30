"""Strict host configuration."""

from __future__ import annotations

from jarvis._json import decode_json


class StartupDefect(RuntimeError):
    """The configured runtime layout or database role is unsafe or incomplete."""


class ConfigurationError(ValueError):
    """A required setting is missing or malformed."""


def decode_config_json(encoded: bytes) -> object:
    """Decode a UTF-8 configuration declaration."""
    return decode_json(encoded.decode("utf-8"))
