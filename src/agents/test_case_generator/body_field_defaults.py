"""Body field defaults: deterministic overrides for generated request bodies.

Users can provide fixed values for specific body fields (e.g. providerId,
webServices) so generated curls/Newman runs have valid domain data. Rules are
loaded from a JSON file and applied during Step 4 postman generation.
"""

from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_BODY_FIELD_DEFAULTS_PATH = Path("data/body_field_defaults.json")
_VALID_CASE_TYPES = {"positive", "negative", "boundary", "state_transition"}


@dataclass(frozen=True)
class BodyFieldRule:
    field: str
    value: Any
    apply_to: frozenset[str] = field(default_factory=lambda: frozenset({"positive"}))
    enabled: bool = True


@dataclass(frozen=True)
class BodyFieldDefaults:
    rules: tuple[BodyFieldRule, ...] = ()
    source_path: Path | None = None

    def rules_for(self, case_type: str) -> tuple[BodyFieldRule, ...]:
        normalized = str(case_type or "positive").strip().lower()
        return tuple(
            rule
            for rule in self.rules
            if rule.enabled and normalized in rule.apply_to
        )


_CACHE: dict[str, tuple[float, int, BodyFieldDefaults]] = {}


def _coerce_apply_to(raw: Any) -> frozenset[str]:
    if raw is None:
        return frozenset({"positive"})
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return frozenset({"positive"})
    values = {
        str(item).strip().lower()
        for item in raw
        if str(item).strip().lower() in _VALID_CASE_TYPES
    }
    return frozenset(values) or frozenset({"positive"})


def load_body_field_defaults(path: str | Path | None = None) -> BodyFieldDefaults:
    """Load rules from JSON. Missing/invalid file => empty defaults (no crash)."""

    resolved = Path(path) if path is not None else DEFAULT_BODY_FIELD_DEFAULTS_PATH
    key = str(resolved)
    try:
        stat = resolved.stat()
    except FileNotFoundError:
        defaults = BodyFieldDefaults(rules=(), source_path=resolved)
        _CACHE[key] = (-1.0, -1, defaults)
        return defaults
    except OSError as exc:
        logger.warning("body field defaults stat failed: %s: %s", resolved, exc)
        return BodyFieldDefaults(rules=(), source_path=resolved)

    stamp = (stat.st_mtime, stat.st_size)
    cached = _CACHE.get(key)
    if cached and cached[0] == stamp[0] and cached[1] == stamp[1]:
        return cached[2]

    try:
        raw = json.loads(resolved.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("body field defaults load failed: %s: %s", resolved, exc)
        defaults = BodyFieldDefaults(rules=(), source_path=resolved)
        _CACHE[key] = (stamp[0], stamp[1], defaults)
        return defaults

    rules_raw = raw.get("rules") if isinstance(raw, dict) else None
    if not isinstance(rules_raw, list):
        defaults = BodyFieldDefaults(rules=(), source_path=resolved)
        _CACHE[key] = (stamp[0], stamp[1], defaults)
        return defaults

    rules: list[BodyFieldRule] = []
    for item in rules_raw:
        if not isinstance(item, dict):
            continue
        field_name = str(item.get("field") or "").strip()
        if not field_name:
            continue
        enabled = bool(item.get("enabled", True))
        rules.append(
            BodyFieldRule(
                field=field_name,
                value=copy.deepcopy(item.get("value")),
                apply_to=_coerce_apply_to(item.get("apply_to")),
                enabled=enabled,
            )
        )

    defaults = BodyFieldDefaults(rules=tuple(rules), source_path=resolved)
    _CACHE[key] = (stamp[0], stamp[1], defaults)
    return defaults


def clear_body_field_defaults_cache() -> None:
    _CACHE.clear()


def _path_str(parts: list[str]) -> str:
    return ".".join(parts)


def _apply_rules(
    node: Any,
    *,
    rules: tuple[BodyFieldRule, ...],
    protected_paths: set[str],
    path: list[str],
) -> int:
    replaced = 0
    if isinstance(node, dict):
        for key in list(node.keys()):
            child_path = [*path, str(key)]
            child_path_str = _path_str(child_path)
            matched_rule = None
            for rule in rules:
                if rule.field == key:
                    matched_rule = rule
                    break
            if matched_rule is not None and child_path_str not in protected_paths:
                node[key] = copy.deepcopy(matched_rule.value)
                replaced += 1
                continue
            replaced += _apply_rules(
                node[key],
                rules=rules,
                protected_paths=protected_paths,
                path=child_path,
            )
    elif isinstance(node, list):
        for index, item in enumerate(node):
            child_path = [*path, str(index)]
            replaced += _apply_rules(
                item,
                rules=rules,
                protected_paths=protected_paths,
                path=child_path,
            )
    return replaced


def apply_body_field_defaults(
    body: dict | None,
    *,
    case_type: str,
    protected_paths: set[str] | None = None,
    defaults: BodyFieldDefaults | None = None,
) -> int:
    """Apply matching rules in-place. Returns number of replacements.

    Only replaces fields that already exist. Protected paths (exact dot paths,
    typically data-dependency targets) are never overwritten.
    """

    if not isinstance(body, dict):
        return 0
    active_defaults = defaults if defaults is not None else load_body_field_defaults()
    rules = active_defaults.rules_for(case_type)
    if not rules:
        return 0
    return _apply_rules(
        body,
        rules=rules,
        protected_paths=protected_paths or set(),
        path=[],
    )
