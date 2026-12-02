"""Helpers for regex-based artifact and filename matching."""

from __future__ import annotations

import re


def common_pattern_exists(first_str: str, second_str: str, pattern: str) -> bool:
    """
    Check if pattern exists in first string and second string and if they match exactly the same string

    Example:
        first_str = "mfs-eas8_20150101_grid_T.nc"
        second_str = "my-simu_20150101_grid_T.nc"
        pattern = "\\d{8}"

    Args:
        first_str: First string
        second_str: Second string
        pattern: regex pattern

    Returns:
        True if pattern match both first_str and second_str and the matched string is the same.
    """
    first_key = common_pattern_key(first_str, pattern)
    return first_key is not None and first_key == common_pattern_key(second_str, pattern)


def validate_common_pattern(pattern: str | None) -> None:
    """Raise ``ValueError`` unless ``pattern`` is a usable ``--common-pattern``.

    It must compile, and must not match an empty string: ``re.findall`` would then also
    return empty matches, so the pairing key would depend on the length of the name or on
    where the matches fall rather than on what the pattern finds.
    """
    if pattern is None:
        return
    try:
        compiled = re.compile(pattern)
    except (re.error, OverflowError, RecursionError) as exc:
        # OverflowError: a repeat count too large ("a{4294967295}"); RecursionError: too
        # many nested groups.
        raise ValueError(f"invalid regular expression '{pattern}': {exc}") from exc
    if compiled.search("") is not None:
        raise ValueError(_empty_match_message(pattern))


def _empty_match_message(pattern: str) -> str:
    return (
        f"'{pattern}' can match an empty string, so files would not be paired by what it finds; "
        "make it match at least one character (for example \\d+ instead of \\d*)"
    )


def common_pattern_key(name: str, pattern: str | None) -> tuple | None:
    """Return what ``pattern`` finds in ``name``, sorted, or ``None`` when it finds nothing.

    Two names share a common pattern exactly when their keys are equal and not ``None``.
    Raises ``ValueError`` when the pattern matches an empty string in ``name``, which
    ``validate_common_pattern`` cannot see for patterns such as ``\\b`` or ``(?=\\d)``.
    """
    if pattern is None:
        return None

    if any(match.start() == match.end() for match in re.finditer(pattern, name)):
        raise ValueError(_empty_match_message(pattern))
    found = re.findall(pattern, name)
    return tuple(sorted(found)) if found else None
