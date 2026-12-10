from __future__ import annotations

from dataclasses import dataclass

KNOWN_DIRECTIVES = frozenset(
    {
        "map",
        "map!",
        "run",
        "run!",
        "mapKey",
        "mapkey",
        "unmap",
        "unmap!",
        "unmapAll",
        "unmapall",
        "shortcut",
        "env",
        "command",
    }
)
VALID_MODIFIERS = frozenset({"a", "c", "m", "s"})
MODIFIER_ORDER = {"a": 0, "c": 1, "m": 2, "s": 3}
MODIFIER_ALIASES = {
    "ctrl": "c",
    "control": "c",
    "alt": "a",
    "option": "a",
    "meta": "m",
    "cmd": "m",
    "command": "m",
    "win": "m",
    "shift": "s",
}
VALID_MODE_SUFFIXES = frozenset({"i", "v", "o", "f", "l", "m", "n", "e", "s"})
MAP_ALLOWED_MODE_SUFFIXES = frozenset({"i"})
SPECIAL_KEYS = frozenset(
    {
        "enter",
        "cr",
        "esc",
        "space",
        "tab",
        "backspace",
        "delete",
        "up",
        "down",
        "left",
        "right",
        "home",
        "end",
        "pageup",
        "pagedown",
        "insert",
        "left-mouse",
        "right-mouse",
        "lt",
        "gt",
        "minus",
        "colon",
        "slash",
        *(f"f{i}" for i in range(1, 13)),
    }
)


@dataclass(frozen=True)
class KeyToken:
    raw: str
    canonical: str
    is_virtual: bool
    mode_suffix: str | None


@dataclass(frozen=True)
class ParseIssue:
    line: int
    code: str
    message: str
    suggestion: str | None = None


@dataclass(frozen=True)
class MappingDirective:
    line: int
    directive: str
    raw_line: str
    args: tuple[str, ...]
    key_tokens: tuple[KeyToken, ...]
    target: str | None
    options: dict[str, str | bool]


@dataclass(frozen=True)
class ParsedMappings:
    directives: tuple[MappingDirective, ...]
    issues: tuple[ParseIssue, ...]


def _join_logical_lines(text: str) -> list[tuple[int, str]]:
    """Join backslash-continued lines while preserving the starting 1-based line number."""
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


def _strip_comment(line: str) -> str:
    """Strip full-line (# or \") and inline (# preceded and followed by whitespace outside quotes) comments."""
    stripped = line.lstrip()
    if not stripped or stripped.startswith("#") or stripped.startswith('"'):
        return ""

    in_quote: str | None = None
    escaped = False
    n = len(line)
    for idx, ch in enumerate(line):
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
            # Do not enter quote mode for a standalone single-char key token like `map ' ...` or `mapKey э '`
            prev_ws = idx == 0 or line[idx - 1].isspace()
            next_ws = idx + 1 == n or line[idx + 1].isspace()
            if prev_ws and next_ws:
                continue
            in_quote = ch
            continue
        if ch == "#" and idx > 0 and line[idx - 1].isspace():
            if idx + 1 == n or line[idx + 1].isspace() or line[idx + 1] == "#":
                return line[:idx].rstrip()
    return line.rstrip()


def _split_shell_like(line: str, line_no: int) -> tuple[list[str], list[ParseIssue]]:
    """Split a directive line into whitespace-separated tokens, respecting quotes."""
    tokens: list[str] = []
    issues: list[ParseIssue] = []
    buf: list[str] = []
    in_quote: str | None = None
    escaped = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\" and in_quote is not None:
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if in_quote is not None:
            buf.append(ch)
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            if not buf and (i + 1 == n or line[i + 1].isspace()):
                buf.append(ch)
                i += 1
                continue
            in_quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch.isspace():
            if buf:
                tokens.append("".join(buf))
                buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1

    if in_quote is not None:
        issues.append(
            ParseIssue(
                line=line_no,
                code="UNCLOSED_QUOTE",
                message=f"Unclosed {in_quote} quote in line",
            )
        )
    if buf:
        tokens.append("".join(buf))
    return tokens, issues


def _parse_angle_token(
    raw_token: str, line: int, allow_mode_suffix: bool
) -> tuple[KeyToken | None, list[ParseIssue]]:
    issues: list[ParseIssue] = []
    body = raw_token[1:-1]
    if not body:
        issues.append(
            ParseIssue(line=line, code="EMPTY_KEY_BRACKET", message="Empty key token '<>'")
        )
        return None, issues

    mode_suffix: str | None = None
    # Detect :mode suffix unless ':' itself is the key (e.g. '<:>' or '<c-:>')
    if ":" in body and not body.endswith(":"):
        prefix, maybe_mode = body.rsplit(":", 1)
        if prefix and not prefix.endswith("-"):
            if allow_mode_suffix:
                if maybe_mode in VALID_MODE_SUFFIXES:
                    mode_suffix = maybe_mode
                    body = prefix
                else:
                    issues.append(
                        ParseIssue(
                            line=line,
                            code="INVALID_MODE_SUFFIX",
                            message=(
                                f"Invalid mode suffix ':{maybe_mode}' in '{raw_token}'. "
                                f"Valid modes: {', '.join(sorted(VALID_MODE_SUFFIXES))}"
                            ),
                        )
                    )
                    return None, issues
            elif maybe_mode in MAP_ALLOWED_MODE_SUFFIXES:
                mode_suffix = maybe_mode
                body = prefix
            else:
                issues.append(
                    ParseIssue(
                        line=line,
                        code="UNEXPECTED_MODE_SUFFIX",
                        message=f"Mode suffix ':{maybe_mode}' is only supported in mapKey (map/run only allow ':i'), not '{raw_token}'",
                    )
                )
                return None, issues

    # Virtual key: <v-...>
    if body.lower().startswith("v-") and len(body) > 2:
        canonical_body = body.lower()
        canonical = f"<{canonical_body}:{mode_suffix}>" if mode_suffix else f"<{canonical_body}>"
        return KeyToken(raw=raw_token, canonical=canonical, is_virtual=True, mode_suffix=mode_suffix), issues

    # Split modifier prefix(es) from key name.
    # Handle hyphen as the actual key, e.g. '<c-->' or '<->'.
    if body == "-":
        parts: list[str] = ["-"]
    elif body.endswith("--"):
        parts = body[:-2].split("-") + ["-"]
    elif body.lower() in ("left-mouse", "right-mouse"):
        parts = [body.lower()]
    else:
        parts = body.split("-")

    mod_parts = parts[:-1]
    key_part = parts[-1]

    normalized_mods: list[str] = []
    for mod in mod_parts:
        low = mod.lower()
        if low in VALID_MODIFIERS:
            if low not in normalized_mods:
                normalized_mods.append(low)
        elif low in MODIFIER_ALIASES:
            fixed_mod = MODIFIER_ALIASES[low]
            fixed_mods = sorted(
                set(
                    [
                        MODIFIER_ALIASES.get(m.lower(), m.lower())
                        for m in mod_parts
                    ]
                ),
                key=lambda x: MODIFIER_ORDER.get(x, 99),
            )
            suggested = "<" + "-".join([*fixed_mods, key_part]) + (f":{mode_suffix}" if mode_suffix else "") + ">"
            issues.append(
                ParseIssue(
                    line=line,
                    code="INVALID_MODIFIER",
                    message=f"Invalid modifier '{mod}' in '{raw_token}'; Vimium C uses single-letter modifiers (a, c, m, s)",
                    suggestion=suggested,
                )
            )
            return None, issues
        else:
            issues.append(
                ParseIssue(
                    line=line,
                    code="INVALID_MODIFIER",
                    message=f"Unknown modifier '{mod}' in '{raw_token}'",
                )
            )
            return None, issues

    # Validate key_part
    if len(key_part) == 1:
        canonical_key = key_part
    elif key_part.lower() in SPECIAL_KEYS:
        canonical_key = key_part.lower()
    else:
        issues.append(
            ParseIssue(
                line=line,
                code="INVALID_SPECIAL_KEY",
                message=f"Unknown special key '{key_part}' in '{raw_token}'",
            )
        )
        return None, issues

    normalized_mods.sort(key=lambda m: MODIFIER_ORDER[m])
    inner = "-".join([*normalized_mods, canonical_key])
    canonical = f"<{inner}:{mode_suffix}>" if mode_suffix else f"<{inner}>"
    return KeyToken(raw=raw_token, canonical=canonical, is_virtual=False, mode_suffix=mode_suffix), issues


def tokenize_key_sequence(
    seq: str, allow_mode_suffix: bool = False, line: int = 1
) -> tuple[list[KeyToken], list[ParseIssue]]:
    """Tokenize a Vimium C key sequence like 'gg', '<c-a><a-s-f>', or '<a:i>'."""
    tokens: list[KeyToken] = []
    issues: list[ParseIssue] = []
    i = 0
    while i < len(seq):
        ch = seq[i]
        if ch == "<":
            # Literal '<' when standalone or doubled (e.g., '<<' for moveTabLeft, '<<left>')
            if i + 1 == len(seq) or seq[i + 1] == "<":
                tokens.append(KeyToken(raw="<", canonical="<", is_virtual=False, mode_suffix=None))
                i += 1
                continue
            end = seq.find(">", i + 1)
            if end == -1:
                issues.append(
                    ParseIssue(
                        line=line,
                        code="UNCLOSED_KEY_BRACKET",
                        message=f"Unclosed '<' in key sequence '{seq}'",
                    )
                )
                break
            raw_tok = seq[i : end + 1]
            tok, tok_issues = _parse_angle_token(raw_tok, line=line, allow_mode_suffix=allow_mode_suffix)
            issues.extend(tok_issues)
            if tok is not None:
                tokens.append(tok)
            i = end + 1
        else:
            tokens.append(KeyToken(raw=ch, canonical=ch, is_virtual=False, mode_suffix=None))
            i += 1
    return tokens, issues


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        inner = value[1:-1]
        quote = value[0]
        return inner.replace(f"\\{quote}", quote).replace("\\\\", "\\")
    return value


def parse_command_options(
    tokens: list[str], line: int
) -> tuple[dict[str, str | bool], list[ParseIssue]]:
    """Parse trailing command options like count=2 url=\"https://...\" mask."""
    options: dict[str, str | bool] = {}
    issues: list[ParseIssue] = []
    for tok in tokens:
        if "=" in tok:
            key, val = tok.split("=", 1)
            if not key:
                issues.append(
                    ParseIssue(
                        line=line,
                        code="INVALID_OPTION",
                        message=f"Malformed option '{tok}' with empty key",
                    )
                )
                continue
            options[key] = _unquote(val)
        else:
            options[tok] = True
    return options, issues


def parse_key_mappings(text: str) -> ParsedMappings:
    """Parse Vimium C keyMappings text into structured directives and parse issues."""
    directives: list[MappingDirective] = []
    issues: list[ParseIssue] = []

    for line_no, raw_line in _join_logical_lines(text):
        cleaned = _strip_comment(raw_line)
        if not cleaned:
            continue

        parts, split_issues = _split_shell_like(cleaned, line_no)
        issues.extend(split_issues)
        if not parts:
            continue

        directive = parts[0]
        if directive not in KNOWN_DIRECTIVES:
            issues.append(
                ParseIssue(
                    line=line_no,
                    code="UNKNOWN_DIRECTIVE",
                    message=f"Unknown directive '{directive}'. Expected one of: {', '.join(sorted(KNOWN_DIRECTIVES))}",
                )
            )
            continue

        rest = parts[1:]

        if directive in ("unmapAll", "unmapall"):
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive="unmapAll",
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=(),
                    target=None,
                    options={},
                )
            )
            continue

        if directive in ("unmap", "unmap!"):
            if len(rest) < 1:
                issues.append(
                    ParseIssue(line=line_no, code="MISSING_ARGUMENT", message=f"'{directive}' requires a key sequence")
                )
                continue
            key_tokens, key_issues = tokenize_key_sequence(rest[0], allow_mode_suffix=False, line=line_no)
            issues.extend(key_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive="unmap",
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=tuple(key_tokens),
                    target=None,
                    options={},
                )
            )
            continue

        if directive in ("map", "map!"):
            if len(rest) < 2:
                issues.append(
                    ParseIssue(
                        line=line_no,
                        code="MISSING_ARGUMENT",
                        message=f"'{directive}' requires <key> <command> [options...]",
                    )
                )
                continue
            key_tokens, key_issues = tokenize_key_sequence(rest[0], allow_mode_suffix=False, line=line_no)
            issues.extend(key_issues)
            opts, opt_issues = parse_command_options(rest[2:], line=line_no)
            issues.extend(opt_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive="map",
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=tuple(key_tokens),
                    target=rest[1],
                    options=opts,
                )
            )
            continue

        if directive in ("run", "run!"):
            if len(rest) < 2:
                issues.append(
                    ParseIssue(
                        line=line_no,
                        code="MISSING_ARGUMENT",
                        message=f"'{directive}' requires <key> <targetKeysOrCommand> [options...]",
                    )
                )
                continue
            key_tokens, key_issues = tokenize_key_sequence(rest[0], allow_mode_suffix=False, line=line_no)
            issues.extend(key_issues)
            opts, opt_issues = parse_command_options(rest[2:], line=line_no)
            issues.extend(opt_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive="run",
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=tuple(key_tokens),
                    target=rest[1],
                    options=opts,
                )
            )
            continue

        if directive in ("mapKey", "mapkey"):
            if len(rest) < 2:
                issues.append(
                    ParseIssue(
                        line=line_no,
                        code="MISSING_ARGUMENT",
                        message=f"'{directive}' requires <fromKey> <toKey>",
                    )
                )
                continue
            from_tokens, from_issues = tokenize_key_sequence(rest[0], allow_mode_suffix=True, line=line_no)
            to_tokens, to_issues = tokenize_key_sequence(rest[1], allow_mode_suffix=True, line=line_no)
            issues.extend(from_issues)
            issues.extend(to_issues)
            opts, opt_issues = parse_command_options(rest[2:], line=line_no)
            issues.extend(opt_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive="mapKey",
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=tuple(from_tokens),
                    target="".join(t.canonical for t in to_tokens) if to_tokens else rest[1],
                    options=opts,
                )
            )
            continue

        if directive == "command":
            if len(rest) < 2:
                issues.append(
                    ParseIssue(
                        line=line_no,
                        code="MISSING_ARGUMENT",
                        message="'command' requires <name> <targetCommand> [options...]",
                    )
                )
                continue
            opts, opt_issues = parse_command_options(rest[2:], line=line_no)
            issues.extend(opt_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive="command",
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=(),
                    target=rest[1],
                    options=opts,
                )
            )
            continue

        if directive == "shortcut":
            if len(rest) < 1:
                issues.append(
                    ParseIssue(
                        line=line_no,
                        code="MISSING_ARGUMENT",
                        message="'shortcut' requires <shortcutName> [options...]",
                    )
                )
                continue
            opts, opt_issues = parse_command_options(rest[1:], line=line_no)
            issues.extend(opt_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive=directive,
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=(),
                    target=rest[0],
                    options=opts,
                )
            )
            continue

        if directive == "env":
            if len(rest) < 2:
                issues.append(
                    ParseIssue(
                        line=line_no,
                        code="MISSING_ARGUMENT",
                        message="'env' requires <name> <option=value...>",
                    )
                )
                continue
            opts, opt_issues = parse_command_options(rest[1:], line=line_no)
            issues.extend(opt_issues)
            directives.append(
                MappingDirective(
                    line=line_no,
                    directive=directive,
                    raw_line=raw_line,
                    args=tuple(rest),
                    key_tokens=(),
                    target=rest[0],
                    options=opts,
                )
            )

    return ParsedMappings(directives=tuple(directives), issues=tuple(issues))
