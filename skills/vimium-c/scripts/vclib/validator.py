from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from .data_loader import DataStore
from .key_parser import MappingDirective, parse_key_mappings, tokenize_key_sequence

VIRTUAL_KEY_RE = re.compile(r"<v-[^>\s:]+>", re.IGNORECASE)
RUNKEY_TARGET_KEYS = frozenset({"keys", "expect", "$then", "$else"})
BUILTIN_SHORTCUTS = frozenset(
    {
        *(f"userCustomized{i}" for i in range(1, 33)),
        "createTab",
        "openCopiedUrlInCurrentTab",
        "openCopiedUrlInNewTab",
        "closeOtherTabs",
        "duplicateTab",
        "goNext",
        "goPrevious",
    }
)


@dataclass(frozen=True)
class Diagnostic:
    severity: str  # "error" | "warning"
    code: str
    line: int
    message: str
    suggestion: str | None = None


@dataclass(frozen=True)
class ValidationResult:
    diagnostics: tuple[Diagnostic, ...]
    ok: bool
    error_count: int
    warning_count: int


def _is_strict_prefix(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    return len(a) < len(b) and b[: len(a)] == a


def _format_seq(seq: tuple[str, ...]) -> str:
    return "".join(seq)


def _detect_mapkey_cycles(
    edges: dict[str, list[tuple[str, str, int]]], diagnostics: list[Diagnostic]
) -> None:
    """Detect self-mappings and cycles in mapKey graphs per mode."""
    for mode, mode_edges in edges.items():
        adj: dict[str, tuple[str, int]] = {}
        for src, dst, line in mode_edges:
            if src == dst:
                diagnostics.append(
                    Diagnostic(
                        severity="warning",
                        code="MAPKEY_SELF",
                        line=line,
                        message=f"mapKey maps '{src}' to itself (mode '{mode}')",
                    )
                )
                continue
            adj[src] = (dst, line)

        visited: set[str] = set()
        reported_cycles: set[frozenset[str]] = set()
        for start in adj:
            if start in visited:
                continue
            path: list[str] = []
            path_index: dict[str, int] = {}
            curr: str | None = start
            while curr is not None and curr in adj:
                if curr in path_index:
                    cycle_nodes = path[path_index[curr] :]
                    cycle_key = frozenset(cycle_nodes)
                    if cycle_key not in reported_cycles:
                        reported_cycles.add(cycle_key)
                        cycle_line = adj[cycle_nodes[0]][1]
                        chain = " -> ".join([*cycle_nodes, cycle_nodes[0]])
                        diagnostics.append(
                            Diagnostic(
                                severity="warning",
                                code="MAPKEY_CYCLE",
                                line=cycle_line,
                                message=f"Cyclic mapKey chain detected (mode '{mode}'): {chain}",
                            )
                        )
                    break
                if curr in visited:
                    break
                path_index[curr] = len(path)
                path.append(curr)
                visited.add(curr)
                curr = adj[curr][0]


def validate_key_mappings(
    text: str, data: DataStore, strict: bool = False
) -> ValidationResult:
    """Validate Vimium C keyMappings syntax, commands, runKey refs, and key conflicts."""
    parsed = parse_key_mappings(text)
    diagnostics: list[Diagnostic] = [
        Diagnostic(
            severity="error",
            code=issue.code,
            line=issue.line,
            message=issue.message,
            suggestion=issue.suggestion,
        )
        for issue in parsed.issues
    ]

    all_command_names = sorted(data.alias_to_command.keys())

    # Pre-scan declared envs, custom command aliases, and virtual keys so forward references are valid.
    defined_envs: set[str] = set()
    defined_commands: set[str] = set()
    defined_virtual_keys: set[str] = set()
    for d in parsed.directives:
        if d.directive == "env" and d.target:
            defined_envs.add(d.target)
        elif d.directive == "command" and d.args:
            defined_commands.add(d.args[0])
        elif d.directive in ("map", "run") and len(d.key_tokens) == 1 and d.key_tokens[0].is_virtual:
            defined_virtual_keys.add(d.key_tokens[0].canonical.lower())

    # Active built-in defaults (key sequence tuple -> default command name).
    active_defaults: dict[tuple[str, ...], str] = {}
    for def_key, def_cmd in data.default_mappings.items():
        toks, tok_issues = tokenize_key_sequence(def_key, allow_mode_suffix=False)
        if not tok_issues and toks:
            active_defaults[tuple(t.canonical for t in toks)] = def_cmd

    custom_maps: dict[tuple[str, ...], MappingDirective] = {}
    mapkey_edges: dict[str, list[tuple[str, str, int]]] = {}

    for d in parsed.directives:
        if d.directive == "unmapAll":
            active_defaults.clear()
            continue

        if d.directive == "unmap":
            if d.key_tokens:
                seq = tuple(t.canonical for t in d.key_tokens)
                active_defaults.pop(seq, None)
                custom_maps.pop(seq, None)
            continue

        if d.directive == "shortcut":
            if d.target and d.target not in BUILTIN_SHORTCUTS and d.target not in data.alias_to_command:
                close = difflib.get_close_matches(
                    d.target, sorted(BUILTIN_SHORTCUTS | set(all_command_names)), n=3, cutoff=0.6
                )
                diagnostics.append(
                    Diagnostic(
                        severity="warning",
                        code="UNKNOWN_SHORTCUT",
                        line=d.line,
                        message=f"Unrecognized shortcut target '{d.target}'",
                        suggestion=", ".join(close) if close else None,
                    )
                )
            continue

        if d.directive == "mapKey":
            if d.key_tokens and d.target:
                src = "".join(t.canonical for t in d.key_tokens)
                mode = d.key_tokens[0].mode_suffix or "n"
                mapkey_edges.setdefault(mode, []).append((src, d.target, d.line))
            continue

        if d.directive == "command":
            if d.target and d.target not in data.alias_to_command and d.target not in defined_commands:
                close = difflib.get_close_matches(d.target, all_command_names, n=3, cutoff=0.6)
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        code="UNKNOWN_COMMAND",
                        line=d.line,
                        message=f"Unknown Vimium C command '{d.target}' in 'command' directive",
                        suggestion=", ".join(close) if close else None,
                    )
                )
            continue

        if d.directive not in ("map", "run"):
            continue

        # Validate command name for `map` (for `run`, target is a key/command-tree expression)
        canonical_cmd: str | None = None
        if d.directive == "map" and d.target:
            if d.target in data.alias_to_command:
                canonical_cmd = data.alias_to_command[d.target]
            elif d.target in defined_commands:
                canonical_cmd = d.target
            else:
                close = difflib.get_close_matches(d.target, all_command_names, n=3, cutoff=0.6)
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        code="UNKNOWN_COMMAND",
                        line=d.line,
                        message=f"Unknown Vimium C command '{d.target}'",
                        suggestion=", ".join(close) if close else None,
                    )
                )
        elif d.directive == "run":
            canonical_cmd = "runKey"

        # Validate env reference option
        env_ref = d.options.get("env")
        if isinstance(env_ref, str) and env_ref and env_ref not in defined_envs:
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    code="UNDEFINED_ENV",
                    line=d.line,
                    message=f"Option env='{env_ref}' is not declared by an 'env' directive in this config",
                )
            )

        # Validate runKey / run options and virtual-key references
        if canonical_cmd == "runKey":
            if d.directive == "map" and not any(k in d.options for k in RUNKEY_TARGET_KEYS):
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        code="RUNKEY_MISSING_TARGET",
                        line=d.line,
                        message="'runKey' requires at least one of keys=, expect=, $then=, or $else=",
                    )
                )
            vkey_sources: list[str] = []
            if d.directive == "run" and d.target:
                vkey_sources.append(d.target)
            for opt_key in ("keys", "$then", "$else", "expect"):
                val = d.options.get(opt_key)
                if isinstance(val, str):
                    vkey_sources.append(val)
            for src_val in vkey_sources:
                for vkey in VIRTUAL_KEY_RE.findall(src_val):
                    if vkey.lower() not in defined_virtual_keys:
                        diagnostics.append(
                            Diagnostic(
                                severity="warning",
                                code="UNDEFINED_VIRTUAL_KEY",
                                line=d.line,
                                message=f"runKey references virtual key '{vkey}' which is not mapped in this config",
                            )
                        )

        if not d.key_tokens:
            continue

        seq = tuple(t.canonical for t in d.key_tokens)
        is_virtual = len(d.key_tokens) == 1 and d.key_tokens[0].is_virtual

        if seq in custom_maps:
            prev = custom_maps[seq]
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    code="DUPLICATE_MAPPING",
                    line=d.line,
                    message=f"Duplicate mapping for '{_format_seq(seq)}' (previously mapped at line {prev.line})",
                )
            )
        elif not is_virtual:
            # Check prefix shadowing among custom mappings
            for other_seq, other_dir in custom_maps.items():
                if len(other_dir.key_tokens) == 1 and other_dir.key_tokens[0].is_virtual:
                    continue
                if _is_strict_prefix(seq, other_seq):
                    diagnostics.append(
                        Diagnostic(
                            severity="warning",
                            code="PREFIX_SHADOWING",
                            line=d.line,
                            message=(
                                f"Key '{_format_seq(seq)}' is a prefix of custom mapping "
                                f"'{_format_seq(other_seq)}' (line {other_dir.line}) and will shadow it"
                            ),
                        )
                    )
                elif _is_strict_prefix(other_seq, seq):
                    diagnostics.append(
                        Diagnostic(
                            severity="warning",
                            code="PREFIX_SHADOWING",
                            line=d.line,
                            message=(
                                f"Key '{_format_seq(seq)}' is shadowed by shorter custom mapping "
                                f"'{_format_seq(other_seq)}' (line {other_dir.line})"
                            ),
                        )
                    )

            # Check built-in default overrides and prefix shadowing
            if seq in active_defaults:
                def_cmd = active_defaults[seq]
                diagnostics.append(
                    Diagnostic(
                        severity="warning",
                        code="OVERRIDES_DEFAULT",
                        line=d.line,
                        message=(
                            f"Key '{_format_seq(seq)}' overrides built-in default '{def_cmd}' "
                            f"(add 'unmap {_format_seq(seq)}' beforehand if intentional)"
                        ),
                    )
                )
            else:
                for def_seq, def_cmd in active_defaults.items():
                    if _is_strict_prefix(seq, def_seq):
                        diagnostics.append(
                            Diagnostic(
                                severity="warning",
                                code="PREFIX_SHADOWING",
                                line=d.line,
                                message=(
                                    f"Key '{_format_seq(seq)}' shadows built-in default "
                                    f"'{_format_seq(def_seq)}' ({def_cmd})"
                                ),
                            )
                        )
                        break
                    if _is_strict_prefix(def_seq, seq):
                        diagnostics.append(
                            Diagnostic(
                                severity="warning",
                                code="PREFIX_SHADOWING",
                                line=d.line,
                                message=(
                                    f"Key '{_format_seq(seq)}' is shadowed by built-in default "
                                    f"'{_format_seq(def_seq)}' ({def_cmd}); unmap '{_format_seq(def_seq)}' first"
                                ),
                            )
                        )
                        break

        custom_maps[seq] = d

    _detect_mapkey_cycles(mapkey_edges, diagnostics)

    diagnostics.sort(key=lambda item: (item.line, 0 if item.severity == "error" else 1, item.code))
    error_count = sum(1 for item in diagnostics if item.severity == "error")
    warning_count = sum(1 for item in diagnostics if item.severity == "warning")
    ok = (error_count == 0) and (not strict or warning_count == 0)
    return ValidationResult(
        diagnostics=tuple(diagnostics),
        ok=ok,
        error_count=error_count,
        warning_count=warning_count,
    )
