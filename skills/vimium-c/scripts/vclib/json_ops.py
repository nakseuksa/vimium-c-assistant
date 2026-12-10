from __future__ import annotations

import copy
import difflib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .data_loader import DataStore
from .exclusion import ExclusionRule, validate_exclusion_rules
from .validator import Diagnostic, validate_key_mappings

EXPORT_METADATA_KEYS = frozenset(
    {
        "name",
        "@time",
        "time",
        "environment",
        "vimiumExtensionInjector",
        "author",
        "description",
    }
)


@dataclass(frozen=True)
class JsonAuditReport:
    path: str
    metadata: dict[str, object]
    section_counts: dict[str, int]
    diagnostics: tuple[Diagnostic, ...]
    ok: bool


@dataclass(frozen=True)
class PatchRequest:
    set_key_mappings: str | None = None
    append_key_mappings: str | None = None
    add_exclusions: tuple[tuple[str, str], ...] = ()
    remove_exclusions: tuple[str, ...] = ()
    set_options: tuple[tuple[str, object], ...] = ()
    output_path: Path | None = None
    in_place: bool = False
    dry_run: bool = False
    force: bool = False


@dataclass(frozen=True)
class PatchResult:
    applied: bool
    written_path: str | None
    backup_path: str | None
    diff: str
    diagnostics: tuple[Diagnostic, ...]
    ok: bool


def _load_json_dict(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8-sig")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected top-level JSON object in {path}, got {type(parsed).__name__}")
    return parsed


def _join_search_engine_lines(text: str) -> list[tuple[int, str]]:
    raw_lines = text.splitlines()
    logical: list[tuple[int, str]] = []
    i = 0
    while i < len(raw_lines):
        start_line = i + 1
        buf = raw_lines[i]
        while buf.endswith("\\") and not buf.endswith("\\\\") and i + 1 < len(raw_lines):
            i += 1
            buf = buf[:-1] + " " + raw_lines[i].lstrip()
        logical.append((start_line, buf))
        i += 1
    return logical


def _inspect_search_engines(text: str) -> tuple[int, list[Diagnostic]]:
    diagnostics: list[Diagnostic] = []
    seen: dict[str, int] = {}
    count = 0
    for idx, raw_line in _join_search_engine_lines(text):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith('"') or line.startswith("!"):
            continue
        if ":" not in line:
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    code="MALFORMED_SEARCH_ENGINE",
                    line=idx,
                    message=f"searchEngines line {idx} is missing ':' separator: '{line}'",
                )
            )
            continue
        key_part, url_part = line.split(":", 1)
        # Vimium C allows alias keys separated by '|'
        keys = [k.strip() for k in key_part.split("|") if k.strip()]
        if not keys:
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    code="MALFORMED_SEARCH_ENGINE",
                    line=idx,
                    message=f"searchEngines line {idx} has empty keyword before ':'",
                )
            )
            continue
        count += 1
        is_re_only = url_part.strip().startswith(".")
        for key in keys:
            if not is_re_only and key in seen:
                diagnostics.append(
                    Diagnostic(
                        severity="warning",
                        code="DUPLICATE_SEARCH_ENGINE",
                        line=idx,
                        message=f"Duplicate searchEngines keyword '{key}' (previously defined at line {seen[key]})",
                    )
                )
            elif not is_re_only:
                seen[key] = idx
        if not url_part.strip():
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    code="EMPTY_SEARCH_ENGINE_URL",
                    line=idx,
                    message=f"searchEngines keyword '{keys[0]}' has empty URL template",
                )
            )
    return count, diagnostics


def _inspect_css_braces(css: str) -> list[Diagnostic]:
    # Strip /* ... */ comments and quoted strings before checking brace balance.
    cleaned = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    depth = 0
    in_quote: str | None = None
    escaped = False
    for ch in cleaned:
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quote is not None:
            escaped = True
            continue
        if in_quote is not None:
            if ch == in_quote:
                in_quote = None
            continue
        if ch in ('"', "'"):
            in_quote = ch
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return [
                    Diagnostic(
                        severity="warning",
                        code="UNBALANCED_CSS_BRACES",
                        line=1,
                        message="userDefinedCss has an unexpected closing '}' brace",
                    )
                ]
    if depth != 0:
        return [
            Diagnostic(
                severity="warning",
                code="UNBALANCED_CSS_BRACES",
                line=1,
                message=f"userDefinedCss has {depth} unclosed '{{' brace(s)",
            )
        ]
    return []


def inspect_vimium_json(path: Path, data: DataStore) -> JsonAuditReport:
    """Inspect a full exported vimium_c-*.json file across all major sections."""
    cfg = _load_json_dict(path)
    diagnostics: list[Diagnostic] = []

    metadata: dict[str, object] = {
        k: cfg[k] for k in ("name", "@time", "time", "environment") if k in cfg
    }

    # Check unknown top-level option keys
    for key in cfg:
        if key in EXPORT_METADATA_KEYS or key in data.options:
            continue
        diagnostics.append(
            Diagnostic(
                severity="warning",
                code="UNKNOWN_OPTION_KEY",
                line=0,
                message=f"Top-level key '{key}' is not in Vimium C options.json",
            )
        )

    section_counts: dict[str, int] = {
        "keyMappings_lines": 0,
        "exclusionRules": 0,
        "searchEngines": 0,
        "userDefinedCss_lines": 0,
    }

    # keyMappings (Vimium C exports string, while templates like settings-template.json may use list[str])
    km = cfg.get("keyMappings")
    if isinstance(km, list) and all(isinstance(item, str) for item in km):
        km_text: str | None = "\n".join(km)
    elif isinstance(km, str):
        km_text = km
    else:
        km_text = None

    if km_text is not None:
        section_counts["keyMappings_lines"] = len([ln for ln in km_text.splitlines() if ln.strip()])
        km_res = validate_key_mappings(km_text, data)
        diagnostics.extend(km_res.diagnostics)
    elif km is not None:
        diagnostics.append(
            Diagnostic(
                severity="error",
                code="INVALID_OPTION_TYPE",
                line=0,
                message=f"Expected 'keyMappings' to be a string or list of strings, got {type(km).__name__}",
            )
        )

    # exclusionRules
    ex = cfg.get("exclusionRules")
    if isinstance(ex, list):
        section_counts["exclusionRules"] = len(ex)
        rules: list[ExclusionRule] = []
        for idx, item in enumerate(ex):
            if not isinstance(item, dict) or "pattern" not in item:
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        code="INVALID_EXCLUSION_RULE",
                        line=idx,
                        message=f"exclusionRules[{idx}] must be an object with a 'pattern' string",
                    )
                )
                continue
            raw_pat = item.get("pattern")
            raw_pk = item.get("passKeys")
            rules.append(
                ExclusionRule(
                    pattern="" if raw_pat is None else str(raw_pat),
                    pass_keys="" if raw_pk is None else str(raw_pk),
                    index=idx,
                )
            )
        for warn in validate_exclusion_rules(rules):
            diagnostics.append(
                Diagnostic(
                    severity="error" if warn.code == "INVALID_REGEX" else "warning",
                    code=warn.code,
                    line=warn.rule_index,
                    message=warn.message,
                )
            )
    elif ex is not None:
        diagnostics.append(
            Diagnostic(
                severity="error",
                code="INVALID_OPTION_TYPE",
                line=0,
                message=f"Expected 'exclusionRules' to be a list, got {type(ex).__name__}",
            )
        )

    # searchEngines
    se = cfg.get("searchEngines")
    if isinstance(se, str):
        se_count, se_diags = _inspect_search_engines(se)
        section_counts["searchEngines"] = se_count
        diagnostics.extend(se_diags)
    elif se is not None:
        diagnostics.append(
            Diagnostic(
                severity="error",
                code="INVALID_OPTION_TYPE",
                line=0,
                message=f"Expected 'searchEngines' to be a string, got {type(se).__name__}",
            )
        )

    # userDefinedCss
    css = cfg.get("userDefinedCss")
    if isinstance(css, str):
        section_counts["userDefinedCss_lines"] = len([ln for ln in css.splitlines() if ln.strip()])
        diagnostics.extend(_inspect_css_braces(css))
    elif css is not None:
        diagnostics.append(
            Diagnostic(
                severity="error",
                code="INVALID_OPTION_TYPE",
                line=0,
                message=f"Expected 'userDefinedCss' to be a string, got {type(css).__name__}",
            )
        )

    has_error = any(d.severity == "error" for d in diagnostics)
    return JsonAuditReport(
        path=str(path),
        metadata=metadata,
        section_counts=section_counts,
        diagnostics=tuple(diagnostics),
        ok=not has_error,
    )


def _allocate_backup_path(target: Path) -> Path:
    base = Path(f"{target}.bak")
    if not base.exists():
        return base
    counter = 1
    while True:
        candidate = Path(f"{target}.bak.{counter}")
        if not candidate.exists():
            return candidate
        counter += 1


def _atomic_write_text(dest: Path, content: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_name, dest)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def patch_vimium_json(
    path: Path, req: PatchRequest, data: DataStore
) -> PatchResult:
    """Safely patch an exported vimium_c-*.json file with validation and diff preview."""
    original_cfg = _load_json_dict(path)
    updated_cfg = copy.deepcopy(original_cfg)

    if req.set_key_mappings is not None:
        if isinstance(updated_cfg.get("keyMappings"), list):
            updated_cfg["keyMappings"] = req.set_key_mappings.splitlines()
        else:
            updated_cfg["keyMappings"] = req.set_key_mappings

    if req.append_key_mappings is not None:
        existing_raw = updated_cfg.get("keyMappings")
        if isinstance(existing_raw, list) and all(isinstance(item, str) for item in existing_raw):
            updated_cfg["keyMappings"] = [*existing_raw, *req.append_key_mappings.splitlines()]
        else:
            existing = "" if existing_raw is None else str(existing_raw)
            sep = "\n" if existing and not existing.endswith("\n") else ""
            addition = req.append_key_mappings
            if addition and not addition.endswith("\n"):
                addition += "\n"
            updated_cfg["keyMappings"] = existing + sep + addition

    if req.add_exclusions or req.remove_exclusions:
        raw_rules = updated_cfg.get("exclusionRules")
        if raw_rules is None:
            rules_list: list[Any] = []
        elif isinstance(raw_rules, list):
            rules_list = list(raw_rules)
        else:
            raise ValueError(f"Expected 'exclusionRules' to be a list or null, got {type(raw_rules).__name__}")
        if req.remove_exclusions:
            remove_set = set(req.remove_exclusions)
            rules_list = [
                r for r in rules_list if not (isinstance(r, dict) and r.get("pattern") in remove_set)
            ]
        for pattern, pass_keys in req.add_exclusions:
            replaced = False
            for r in rules_list:
                if isinstance(r, dict) and r.get("pattern") == pattern:
                    r["passKeys"] = pass_keys
                    replaced = True
                    break
            if not replaced:
                rules_list.append({"pattern": pattern, "passKeys": pass_keys})
        updated_cfg["exclusionRules"] = rules_list

    for opt_key, opt_val in req.set_options:
        updated_cfg[opt_key] = opt_val

    # Validate resulting keyMappings (string or list[str]) before writing
    diagnostics: list[Diagnostic] = []
    resulting_km = updated_cfg.get("keyMappings")
    if isinstance(resulting_km, list) and all(isinstance(item, str) for item in resulting_km):
        km_to_validate: str | None = "\n".join(resulting_km)
    elif isinstance(resulting_km, str):
        km_to_validate = resulting_km
    else:
        km_to_validate = None
        if resulting_km is not None:
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    code="INVALID_OPTION_TYPE",
                    line=0,
                    message=f"Expected 'keyMappings' to be a string or list of strings, got {type(resulting_km).__name__}",
                )
            )
    if km_to_validate is not None:
        km_res = validate_key_mappings(km_to_validate, data)
        diagnostics.extend(km_res.diagnostics)

    has_error = any(d.severity == "error" for d in diagnostics)

    before_str = json.dumps(original_cfg, ensure_ascii=False, indent=2) + "\n"
    after_str = json.dumps(updated_cfg, ensure_ascii=False, indent=2) + "\n"
    diff = "".join(
        difflib.unified_diff(
            before_str.splitlines(keepends=True),
            after_str.splitlines(keepends=True),
            fromfile=f"a/{path.name}",
            tofile=f"b/{path.name}",
        )
    )

    if has_error and not req.force:
        return PatchResult(
            applied=False,
            written_path=None,
            backup_path=None,
            diff=diff,
            diagnostics=tuple(diagnostics),
            ok=False,
        )

    should_write = (not req.dry_run) and (req.output_path is not None or req.in_place)
    if not should_write:
        return PatchResult(
            applied=False,
            written_path=None,
            backup_path=None,
            diff=diff,
            diagnostics=tuple(diagnostics),
            ok=not has_error,
        )

    if req.output_path is not None:
        _atomic_write_text(req.output_path, after_str)
        return PatchResult(
            applied=True,
            written_path=str(req.output_path),
            backup_path=None,
            diff=diff,
            diagnostics=tuple(diagnostics),
            ok=not has_error,
        )

    # in_place write with non-clobbering backup
    backup = _allocate_backup_path(path)
    shutil.copy2(path, backup)
    _atomic_write_text(path, after_str)
    return PatchResult(
        applied=True,
        written_path=str(path),
        backup_path=str(backup),
        diff=diff,
        diagnostics=tuple(diagnostics),
        ok=not has_error,
    )
