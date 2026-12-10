#!/usr/bin/env python3
"""Unified offline CLI for the Vimium C Agent Skill."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from vclib.data_loader import DataLoadError, DataStore, load_data
from vclib.exclusion import ExclusionRule, evaluate_exclusion, parse_exclusion_rules_text
from vclib.json_ops import PatchRequest, inspect_vimium_json, patch_vimium_json
from vclib.search import lookup_command, read_wiki_slice, search_knowledge
from vclib.validator import validate_key_mappings


def _emit(payload: dict[str, Any], text_lines: list[str], fmt: str) -> None:
    if fmt == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("\n".join(text_lines))


def _handle_search(args: argparse.Namespace, data: DataStore, fmt: str) -> int:
    hits = search_knowledge(args.query, data, scope=args.scope, limit=args.limit)
    payload = {
        "query": args.query,
        "scope": args.scope,
        "hits": [asdict(h) for h in hits],
    }
    if not hits:
        lines = [f"No matches found for '{args.query}' (scope={args.scope})."]
    else:
        lines = [f"Search results for '{args.query}' ({len(hits)} hit(s)):"]
        for i, h in enumerate(hits, start=1):
            lines.append(f"  {i}. [{h.kind}] {h.title} ({h.location}) — {h.summary}")
    _emit(payload, lines, fmt)
    return 0


def _handle_command(args: argparse.Namespace, data: DataStore, fmt: str) -> int:
    res = lookup_command(args.name_or_key, data)
    if res is None:
        payload = {"found": False, "query": args.name_or_key}
        _emit(payload, [f"Command or default key not found: '{args.name_or_key}'"], fmt)
        return 1
    cmd = res.command
    payload = {
        "found": True,
        "matched_via": res.matched_via,
        "command": asdict(cmd),
        "related_wiki": [asdict(h) for h in res.related_wiki],
    }
    keys = ", ".join(cmd.default_keys) if cmd.default_keys else "(unbound)"
    lines = [
        f"Command: {cmd.name} (matched via {res.matched_via})",
        f"  Category: {cmd.category}",
        f"  Default keys: {keys}",
    ]
    if cmd.aliases:
        lines.append(f"  Aliases: {', '.join(cmd.aliases)}")
    if cmd.zh_desc:
        lines.append(f"  中文描述: {cmd.zh_desc}")
    if cmd.en_desc:
        lines.append(f"  English: {cmd.en_desc}")
    if res.related_wiki:
        lines.append("  Related wiki:")
        for w in res.related_wiki:
            lines.append(f"    - {w.title} ({w.location})")
    _emit(payload, lines, fmt)
    return 0


def _handle_wiki(args: argparse.Namespace, data: DataStore, fmt: str) -> int:
    line_range: tuple[int, int] | None = None
    if args.lines:
        if ":" not in args.lines:
            _emit({"error": "Invalid --lines format; expected START:END"}, ["Invalid --lines format; expected START:END"], fmt)
            return 1
        a, b = args.lines.split(":", 1)
        try:
            line_range = (int(a), int(b))
        except ValueError:
            _emit({"error": "Invalid --lines integers"}, ["Invalid --lines integers"], fmt)
            return 1
    try:
        content = read_wiki_slice(data, args.page, section=args.section, lines=line_range)
    except (ValueError, FileNotFoundError) as exc:
        _emit({"error": str(exc)}, [f"Error: {exc}"], fmt)
        return 1

    payload = {
        "page": args.page,
        "section": args.section,
        "lines": list(line_range) if line_range else None,
        "content": content,
    }
    _emit(payload, [content], fmt)
    return 0


def _handle_validate(args: argparse.Namespace, data: DataStore, fmt: str) -> int:
    if args.text is not None:
        text = args.text
    elif args.file is not None:
        text = Path(args.file).read_text(encoding="utf-8-sig")
    elif args.stdin:
        text = sys.stdin.read()
    else:
        _emit({"error": "Provide --text, --file, or --stdin"}, ["Error: provide --text, --file, or --stdin"], fmt)
        return 1

    res = validate_key_mappings(text, data, strict=args.strict)
    payload = {
        "ok": res.ok,
        "error_count": res.error_count,
        "warning_count": res.warning_count,
        "diagnostics": [asdict(d) for d in res.diagnostics],
    }
    lines = [
        f"Validation {'PASSED' if res.ok else 'FAILED'}: "
        f"{res.error_count} error(s), {res.warning_count} warning(s)."
    ]
    for d in res.diagnostics:
        sug = f" (did you mean: {d.suggestion}?)" if d.suggestion else ""
        lines.append(f"  [{d.severity.upper()}] line {d.line} ({d.code}): {d.message}{sug}")
    _emit(payload, lines, fmt)
    return 0 if res.ok else 1


def _handle_test_exclusion(args: argparse.Namespace, _data: DataStore, fmt: str) -> int:
    rules: list[ExclusionRule] = []
    try:
        if args.rules_file:
            rules = parse_exclusion_rules_text(Path(args.rules_file).read_text(encoding="utf-8-sig"))
        elif args.json_file:
            raw = json.loads(Path(args.json_file).read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError("Expected JSON object in Vimium C config file")
            raw_ex = raw.get("exclusionRules")
            if raw_ex is None:
                raw_ex = []
            elif not isinstance(raw_ex, list):
                raise ValueError(f"Expected 'exclusionRules' to be a list or null, got {type(raw_ex).__name__}")
            for idx, item in enumerate(raw_ex):
                if isinstance(item, dict) and "pattern" in item:
                    raw_pat = item["pattern"]
                    raw_pk = item.get("passKeys")
                    rules.append(
                        ExclusionRule(
                            pattern="" if raw_pat is None else str(raw_pat),
                            pass_keys="" if raw_pk is None else str(raw_pk),
                            index=idx,
                        )
                    )
        elif args.pattern is not None:
            rules = [ExclusionRule(pattern=args.pattern, pass_keys=args.pass_keys or "", index=0)]
        else:
            _emit(
                {"error": "Provide --rules-file, --json, or --pattern"},
                ["Error: provide --rules-file, --json, or --pattern"],
                fmt,
            )
            return 1
    except (ValueError, json.JSONDecodeError) as exc:
        _emit({"error": str(exc)}, [f"Error: {exc}"], fmt)
        return 1

    match = evaluate_exclusion(rules, args.url)
    payload = {
        "url": match.url,
        "matched": match.matched,
        "mode": match.mode,
        "effective_pass_keys": list(match.effective_pass_keys),
        "matched_rules": [asdict(r) for r in match.matched_rules],
        "warnings": [asdict(w) for w in match.warnings],
    }
    lines = [
        f"URL: {match.url}",
        f"Matched: {match.matched} (mode={match.mode})",
    ]
    if match.effective_pass_keys:
        lines.append(f"Effective keys: {' '.join(match.effective_pass_keys)}")
    for r in match.matched_rules:
        lines.append(f"  Rule #{r.index}: pattern={r.pattern!r} passKeys={r.pass_keys!r}")
    for w in match.warnings:
        lines.append(f"  [WARNING] ({w.code}): {w.message}")
    _emit(payload, lines, fmt)
    return 0


def _handle_inspect_json(args: argparse.Namespace, data: DataStore, fmt: str) -> int:
    try:
        report = inspect_vimium_json(Path(args.path), data)
    except (ValueError, json.JSONDecodeError) as exc:
        _emit({"error": str(exc)}, [f"Error: {exc}"], fmt)
        return 1

    payload = {
        "path": report.path,
        "ok": report.ok,
        "metadata": report.metadata,
        "section_counts": report.section_counts,
        "diagnostics": [asdict(d) for d in report.diagnostics],
    }
    lines = [
        f"Inspect {report.path}: {'OK' if report.ok else 'ERRORS FOUND'}",
        f"  Metadata: {report.metadata}",
        f"  Counts: {report.section_counts}",
    ]
    for d in report.diagnostics:
        sug = f" (suggestion: {d.suggestion})" if d.suggestion else ""
        lines.append(f"  [{d.severity.upper()}] line {d.line} ({d.code}): {d.message}{sug}")
    _emit(payload, lines, fmt)
    return 0 if report.ok else 1


def _handle_patch_json(args: argparse.Namespace, data: DataStore, fmt: str) -> int:
    set_km: str | None = None
    if args.set_key_mappings_file:
        set_km = Path(args.set_key_mappings_file).read_text(encoding="utf-8-sig")

    add_ex: list[tuple[str, str]] = []
    if args.add_exclusion:
        for idx, pat in enumerate(args.add_exclusion):
            pk = args.pass_keys[idx] if args.pass_keys and idx < len(args.pass_keys) else ""
            add_ex.append((pat, pk))

    set_opts: list[tuple[str, object]] = []
    for raw_opt in args.set_option or []:
        if "=" not in raw_opt:
            _emit(
                {"error": f"Invalid --set-option '{raw_opt}'; expected KEY=JSON_VALUE"},
                [f"Error: invalid --set-option '{raw_opt}'; expected KEY=JSON_VALUE"],
                fmt,
            )
            return 1
        k, raw_v = raw_opt.split("=", 1)
        try:
            v = json.loads(raw_v)
        except json.JSONDecodeError:
            v = raw_v
        set_opts.append((k, v))

    req = PatchRequest(
        set_key_mappings=set_km,
        append_key_mappings=args.append_key_mappings,
        add_exclusions=tuple(add_ex),
        remove_exclusions=tuple(args.remove_exclusion or ()),
        set_options=tuple(set_opts),
        output_path=Path(args.output) if args.output else None,
        in_place=args.in_place,
        dry_run=args.dry_run,
        force=args.force,
    )
    try:
        res = patch_vimium_json(Path(args.path), req, data)
    except (ValueError, json.JSONDecodeError) as exc:
        _emit({"error": str(exc)}, [f"Error: {exc}"], fmt)
        return 1

    payload = {
        "ok": res.ok,
        "applied": res.applied,
        "written_path": res.written_path,
        "backup_path": res.backup_path,
        "diff": res.diff,
        "diagnostics": [asdict(d) for d in res.diagnostics],
    }
    lines = [
        f"Patch {'APPLIED' if res.applied else 'PREVIEW / NOT WRITTEN'} (ok={res.ok})"
    ]
    if res.written_path:
        lines.append(f"  Written: {res.written_path}")
    if res.backup_path:
        lines.append(f"  Backup: {res.backup_path}")
    for d in res.diagnostics:
        lines.append(f"  [{d.severity.upper()}] line {d.line} ({d.code}): {d.message}")
    if res.diff:
        lines.append(res.diff.rstrip("\n"))
    _emit(payload, lines, fmt)
    return 0 if res.ok else 1


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--format", choices=("text", "json"), default=argparse.SUPPRESS)
    common.add_argument("--data-dir", default=argparse.SUPPRESS)

    parser = argparse.ArgumentParser(
        prog="vimium_cli.py",
        description="Offline knowledge search, validation, and JSON patch CLI for Vimium C.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_search = sub.add_parser("search", parents=[common], help="Search commands, options, and wiki")
    p_search.add_argument("query")
    p_search.add_argument("--scope", choices=("all", "commands", "options", "wiki"), default="all")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.set_defaults(handler=_handle_search, needs_data=True)

    p_cmd = sub.add_parser("command", parents=[common], help="Look up a command by name, alias, or default key")
    p_cmd.add_argument("name_or_key")
    p_cmd.set_defaults(handler=_handle_command, needs_data=True)

    p_wiki = sub.add_parser("wiki", parents=[common], help="Read a wiki page or section")
    p_wiki.add_argument("page")
    p_wiki.add_argument("--section", default=None)
    p_wiki.add_argument("--lines", default=None, help="1-based inclusive range START:END")
    p_wiki.set_defaults(handler=_handle_wiki, needs_data=True)

    p_val = sub.add_parser("validate", parents=[common], help="Validate Vimium C keyMappings")
    p_val.add_argument("--text", default=None)
    p_val.add_argument("--file", default=None)
    p_val.add_argument("--stdin", action="store_true")
    p_val.add_argument("--strict", action="store_true")
    p_val.set_defaults(handler=_handle_validate, needs_data=True)

    p_ex = sub.add_parser("test-exclusion", parents=[common], help="Test exclusion rules against a URL")
    p_ex.add_argument("--rules-file", default=None)
    p_ex.add_argument("--json", dest="json_file", default=None)
    p_ex.add_argument("--pattern", default=None)
    p_ex.add_argument("--pass-keys", default="")
    p_ex.add_argument("--url", required=True)
    p_ex.set_defaults(handler=_handle_test_exclusion, needs_data=False)

    p_ins = sub.add_parser("inspect-json", parents=[common], help="Audit an exported vimium_c-*.json file")
    p_ins.add_argument("path")
    p_ins.set_defaults(handler=_handle_inspect_json, needs_data=True)

    p_patch = sub.add_parser("patch-json", parents=[common], help="Safely patch an exported vimium_c-*.json file")
    p_patch.add_argument("path")
    p_patch.add_argument("--set-key-mappings-file", default=None)
    p_patch.add_argument("--append-key-mappings", default=None)
    p_patch.add_argument("--add-exclusion", action="append", default=[])
    p_patch.add_argument("--pass-keys", action="append", default=[])
    p_patch.add_argument("--remove-exclusion", action="append", default=[])
    p_patch.add_argument("--set-option", action="append", default=[])
    p_patch.add_argument("--output", default=None)
    p_patch.add_argument("--in-place", action="store_true")
    p_patch.add_argument("--dry-run", action="store_true")
    p_patch.add_argument("--force", action="store_true")
    p_patch.set_defaults(handler=_handle_patch_json, needs_data=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    fmt: str = getattr(args, "format", "text")
    data_dir: str | None = getattr(args, "data_dir", None)
    try:
        data: DataStore | None = None
        if args.needs_data:
            data = load_data(Path(data_dir) if data_dir else None)
        return int(args.handler(args, data, fmt))
    except DataLoadError as exc:
        print(f"DataLoadError: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"IOError: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover
        print(f"InternalError: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
