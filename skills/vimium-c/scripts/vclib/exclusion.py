from __future__ import annotations

import json
import re
from dataclasses import dataclass

JS_UNICODE_PROP_RE = re.compile(r"\\[pP]\{[^}]+\}")
REGEX_META_HINT_RE = re.compile(r"(\\\.|https\?://|\.\*|\[[^\]]+\]|\([^)]*\|[^)]*\))")


@dataclass(frozen=True)
class ExclusionRule:
    pattern: str
    pass_keys: str = ""
    index: int = 0


@dataclass(frozen=True)
class ExclusionWarning:
    rule_index: int
    code: str
    message: str


@dataclass(frozen=True)
class ExclusionMatch:
    url: str
    matched: bool
    matched_rules: tuple[ExclusionRule, ...]
    mode: str  # "none" | "disable_all" | "pass_keys" | "allow_only"
    effective_pass_keys: tuple[str, ...]
    warnings: tuple[ExclusionWarning, ...]


def parse_exclusion_rules_text(text: str) -> list[ExclusionRule]:
    """Parse exclusion rules from JSON array or line-based '<pattern> [passKeys]' text."""
    stripped = text.strip()
    if not stripped:
        return []

    if stripped.startswith("["):
        data = json.loads(stripped)
        if not isinstance(data, list):
            raise ValueError("JSON exclusion rules must be a list of objects")
        rules: list[ExclusionRule] = []
        for idx, item in enumerate(data):
            if not isinstance(item, dict) or "pattern" not in item:
                raise ValueError(f"Exclusion rule at index {idx} must be an object with 'pattern'")
            raw_pk = item.get("passKeys") if "passKeys" in item else item.get("pass_keys")
            rules.append(
                ExclusionRule(
                    pattern="" if item["pattern"] is None else str(item["pattern"]),
                    pass_keys="" if raw_pk is None else str(raw_pk),
                    index=idx,
                )
            )
        return rules

    rules = []
    idx = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        pattern = parts[0]
        pass_keys = parts[1].strip() if len(parts) > 1 else ""
        rules.append(ExclusionRule(pattern=pattern, pass_keys=pass_keys, index=idx))
        idx += 1
    return rules


def _compile_rule_regex(
    rule: ExclusionRule,
) -> tuple[re.Pattern[str] | None, list[ExclusionWarning]]:
    warnings: list[ExclusionWarning] = []
    pat = rule.pattern
    if JS_UNICODE_PROP_RE.search(pat):
        warnings.append(
            ExclusionWarning(
                rule_index=rule.index,
                code="JS_REGEX_UNSUPPORTED",
                message=(
                    f"Rule #{rule.index} ('{pat}') uses JS Unicode property escapes (\\p{{...}}) "
                    "which Python's stdlib re cannot evaluate identically"
                ),
            )
        )
        return None, warnings
    try:
        compiled = re.compile(pat)
    except re.error as exc:
        warnings.append(
            ExclusionWarning(
                rule_index=rule.index,
                code="INVALID_REGEX",
                message=f"Rule #{rule.index} ('{pat}') has invalid regular expression: {exc}",
            )
        )
        return None, warnings
    return compiled, warnings


def validate_exclusion_rules(rules: list[ExclusionRule]) -> list[ExclusionWarning]:
    """Validate exclusion rule patterns for empty patterns, duplicates, and regex issues."""
    warnings: list[ExclusionWarning] = []
    seen_patterns: dict[str, int] = {}
    for rule in rules:
        pat = rule.pattern.strip()
        if not pat:
            warnings.append(
                ExclusionWarning(
                    rule_index=rule.index,
                    code="EMPTY_PATTERN",
                    message=f"Rule #{rule.index} has an empty pattern",
                )
            )
            continue

        if pat in seen_patterns:
            warnings.append(
                ExclusionWarning(
                    rule_index=rule.index,
                    code="DUPLICATE_PATTERN",
                    message=f"Rule #{rule.index} duplicates pattern '{pat}' from rule #{seen_patterns[pat]}",
                )
            )
        else:
            seen_patterns[pat] = rule.index

        if pat.startswith("^"):
            _, rx_warnings = _compile_rule_regex(rule)
            warnings.extend(rx_warnings)
        elif not pat.startswith(":") and REGEX_META_HINT_RE.search(pat):
            warnings.append(
                ExclusionWarning(
                    rule_index=rule.index,
                    code="POSSIBLE_MISSING_CARET",
                    message=(
                        f"Rule #{rule.index} ('{pat}') looks like a regex but does not start with '^'; "
                        "Vimium C treats patterns without '^' or ':' as plain substring matches"
                    ),
                )
            )
    return warnings


def _tokenize_pass_keys(pass_keys: str) -> tuple[bool, list[str]]:
    """Return (is_allow_list, tokens) for a passKeys string."""
    stripped = pass_keys.strip()
    if not stripped:
        return False, []
    is_allow = stripped.startswith("^")
    body = stripped[1:].strip() if is_allow else stripped
    tokens = [tok for tok in body.split() if tok]
    return is_allow, tokens


def evaluate_exclusion(rules: list[ExclusionRule], url: str) -> ExclusionMatch:
    """Evaluate Vimium C exclusion rules against a URL."""
    matched: list[ExclusionRule] = []
    warnings: list[ExclusionWarning] = []

    for rule in rules:
        pat = rule.pattern
        if not pat:
            continue
        if pat.startswith("^"):
            compiled, rx_warnings = _compile_rule_regex(rule)
            warnings.extend(rx_warnings)
            if compiled is not None and compiled.search(url) is not None:
                matched.append(rule)
        elif pat.startswith(":"):
            if url.startswith(pat[1:]):
                matched.append(rule)
        else:
            if pat in url:
                matched.append(rule)

    if not matched:
        return ExclusionMatch(
            url=url,
            matched=False,
            matched_rules=(),
            mode="none",
            effective_pass_keys=(),
            warnings=tuple(warnings),
        )

    # Empty passKeys on any matched rule disables all Vimium C keys on this URL.
    for rule in matched:
        if not rule.pass_keys.strip():
            return ExclusionMatch(
                url=url,
                matched=True,
                matched_rules=tuple(matched),
                mode="disable_all",
                effective_pass_keys=(),
                warnings=tuple(warnings),
            )

    allow_sets: list[list[str]] = []
    pass_keys_ordered: list[str] = []
    pass_keys_seen: set[str] = set()

    for rule in matched:
        is_allow, tokens = _tokenize_pass_keys(rule.pass_keys)
        if is_allow:
            allow_sets.append(tokens)
        else:
            for tok in tokens:
                if tok not in pass_keys_seen:
                    pass_keys_seen.add(tok)
                    pass_keys_ordered.append(tok)

    if allow_sets:
        # Intersect multiple allow lists while preserving order from the first allow list,
        # and exclude any explicitly passed-through keys.
        common = list(dict.fromkeys(allow_sets[0]))
        for other in allow_sets[1:]:
            other_set = set(other)
            common = [k for k in common if k in other_set]
        effective = tuple(k for k in common if k not in pass_keys_seen)
        mode = "allow_only" if effective else "disable_all"
        return ExclusionMatch(
            url=url,
            matched=True,
            matched_rules=tuple(matched),
            mode=mode,
            effective_pass_keys=effective,
            warnings=tuple(warnings),
        )

    return ExclusionMatch(
        url=url,
        matched=True,
        matched_rules=tuple(matched),
        mode="pass_keys",
        effective_pass_keys=tuple(pass_keys_ordered),
        warnings=tuple(warnings),
    )
