from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from pathlib import Path

from .data_loader import CommandInfo, DataStore

ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_.\-<>:]+")
CAMEL_SPLIT_RE = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?=[A-Z][a-z]|\b)")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass(frozen=True)
class SearchHit:
    kind: str  # "command" | "option" | "wiki"
    title: str
    score: float
    summary: str
    location: str


@dataclass(frozen=True)
class CommandLookupResult:
    command: CommandInfo
    matched_via: str
    related_wiki: tuple[SearchHit, ...]


def tokenize_bilingual(text: str) -> list[str]:
    """Tokenize mixed English/code identifiers and CJK text without external dependencies."""
    tokens: list[str] = []
    seen: set[str] = set()

    def _add(tok: str) -> None:
        if tok and tok not in seen:
            seen.add(tok)
            tokens.append(tok)

    for m in ASCII_WORD_RE.finditer(text):
        raw = m.group(0)
        low = raw.lower()
        _add(low)
        for seg in re.split(r"[.\-_:<>/]+", raw):
            if not seg:
                continue
            _add(seg.lower())
            for part in CAMEL_SPLIT_RE.findall(seg):
                _add(part.lower())

    for m in CJK_RUN_RE.finditer(text):
        run = m.group(0)
        for i in range(len(run) - 1):
            _add(run[i : i + 2])
        for ch in run:
            _add(ch)

    return tokens


def _token_overlap_score(query_tokens: list[str], doc_tokens: set[str]) -> float:
    score = 0.0
    for tok in query_tokens:
        if tok in doc_tokens:
            # Weight multi-character tokens (words & CJK bigrams) higher than single chars.
            score += 2.5 if len(tok) >= 2 else 0.8
    return score


def search_knowledge(
    query: str, data: DataStore, scope: str = "all", limit: int = 10
) -> list[SearchHit]:
    """Search commands, options, and wiki sections using bilingual keyword matching."""
    q_clean = query.strip()
    if not q_clean:
        return []
    q_low = q_clean.lower()
    q_tokens = tokenize_bilingual(q_clean)
    hits: list[SearchHit] = []

    if scope in ("all", "commands"):
        for cmd in data.commands.values():
            doc_text = " ".join(
                [cmd.name, *cmd.aliases, *cmd.default_keys, cmd.category, cmd.zh_desc, cmd.en_desc]
            )
            doc_tokens = set(tokenize_bilingual(doc_text))
            score = _token_overlap_score(q_tokens, doc_tokens)
            if q_low == cmd.name.lower() or any(q_low == a.lower() for a in cmd.aliases):
                score += 20.0
            elif q_clean in cmd.default_keys:
                score += 15.0
            elif q_low in cmd.name.lower():
                score += 8.0
            if q_clean in cmd.zh_desc or q_low in cmd.en_desc.lower():
                score += 6.0

            if score > 0:
                keys_str = ", ".join(cmd.default_keys) if cmd.default_keys else "(unbound)"
                desc = " / ".join(p for p in (cmd.zh_desc, cmd.en_desc) if p)
                hits.append(
                    SearchHit(
                        kind="command",
                        title=cmd.name,
                        score=round(score, 2),
                        summary=f"[{keys_str}] {desc}".strip(),
                        location=cmd.source_file or "commands.json",
                    )
                )

    if scope in ("all", "options"):
        for opt in data.options.values():
            doc_text = " ".join([opt.key, opt.zh_desc, opt.en_desc])
            doc_tokens = set(tokenize_bilingual(doc_text))
            score = _token_overlap_score(q_tokens, doc_tokens)
            if q_low == opt.key.lower():
                score += 20.0
            elif q_low in opt.key.lower():
                score += 8.0
            if q_clean in opt.zh_desc or q_low in opt.en_desc.lower():
                score += 5.0

            if score > 0:
                desc = " / ".join(p for p in (opt.zh_desc, opt.en_desc) if p)
                hits.append(
                    SearchHit(
                        kind="option",
                        title=opt.key,
                        score=round(score, 2),
                        summary=f"({opt.default_type}) {desc}".strip(),
                        location="options.json",
                    )
                )

    if scope in ("all", "wiki"):
        for sec in data.wiki_sections:
            doc_tokens = set(sec.tokens) | set(tokenize_bilingual(f"{sec.page} {sec.heading} {sec.preview}"))
            score = _token_overlap_score(q_tokens, doc_tokens)
            if q_low in sec.heading.lower():
                score += 6.0
            if q_low in sec.preview.lower() or q_clean in sec.preview:
                score += 4.0
            if score > 0:
                title = f"{sec.page} § {sec.heading}" if sec.heading else sec.page
                hits.append(
                    SearchHit(
                        kind="wiki",
                        title=title,
                        score=round(score, 2),
                        summary=sec.preview,
                        location=f"{sec.page}:{sec.line_start}-{sec.line_end}",
                    )
                )

    hits.sort(key=lambda h: (-h.score, h.kind, h.title))
    return hits[: max(1, limit)]


def lookup_command(name_or_key: str, data: DataStore) -> CommandLookupResult | None:
    """Look up a Vimium C command by exact name, alias, default key, or case-insensitive match."""
    q = name_or_key.strip()
    if not q:
        return None

    matched_cmd: CommandInfo | None = None
    matched_via = ""

    if q in data.commands:
        matched_cmd = data.commands[q]
        matched_via = "name"
    elif q in data.alias_to_command:
        matched_cmd = data.commands[data.alias_to_command[q]]
        matched_via = "alias"
    elif q in data.default_mappings:
        target = data.default_mappings[q]
        canonical = data.alias_to_command.get(target, target)
        if canonical in data.commands:
            matched_cmd = data.commands[canonical]
            matched_via = "default_key"
    else:
        q_low = q.lower()
        for alias, canon in data.alias_to_command.items():
            if alias.lower() == q_low:
                matched_cmd = data.commands[canon]
                matched_via = "case_insensitive"
                break
        if matched_cmd is None:
            close = difflib.get_close_matches(q, sorted(data.alias_to_command.keys()), n=1, cutoff=0.8)
            if close:
                matched_cmd = data.commands[data.alias_to_command[close[0]]]
                matched_via = "fuzzy"

    if matched_cmd is None:
        return None

    related = tuple(search_knowledge(matched_cmd.name, data, scope="wiki", limit=3))
    return CommandLookupResult(command=matched_cmd, matched_via=matched_via, related_wiki=related)


def read_wiki_slice(
    data: DataStore,
    page: str,
    section: str | None = None,
    lines: tuple[int, int] | None = None,
) -> str:
    """Safely read a wiki Markdown page or section/line slice from data/wiki/."""
    raw_page = page.strip()
    if not raw_page:
        raise ValueError("Wiki page name cannot be empty")
    if raw_page.startswith("/") or "\\" in raw_page or ".." in Path(raw_page).parts:
        raise ValueError(f"Invalid wiki page path: '{page}'")

    wiki_dir = (data.data_dir / "wiki").resolve()
    if not wiki_dir.is_dir():
        raise FileNotFoundError(f"Wiki directory does not exist: {wiki_dir}")

    filename = raw_page if raw_page.endswith(".md") else f"{raw_page}.md"
    candidate = (wiki_dir / filename).resolve()
    if not candidate.is_relative_to(wiki_dir):
        raise ValueError(f"Wiki page escapes wiki directory: '{page}'")

    if not candidate.is_file():
        # Case-insensitive fallback within wiki_dir only
        low = filename.lower()
        found: Path | None = None
        for entry in wiki_dir.iterdir():
            if entry.is_file() and entry.name.lower() == low:
                found = entry
                break
        if found is None:
            raise FileNotFoundError(f"Wiki page not found: '{page}'")
        candidate = found

    all_lines = candidate.read_text(encoding="utf-8").splitlines()

    if section is not None:
        sec_low = section.strip().lower()
        start_idx: int | None = None
        start_level = 7
        in_fence = False
        for idx, ln in enumerate(all_lines):
            stripped = ln.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = HEADING_RE.match(ln)
            if not m:
                continue
            level = len(m.group(1))
            heading_text = m.group(2).strip().lower()
            if start_idx is None:
                if sec_low in heading_text:
                    start_idx = idx
                    start_level = level
            elif level <= start_level:
                return "\n".join(all_lines[start_idx:idx])
        if start_idx is None:
            raise ValueError(f"Section '{section}' not found in '{candidate.name}'")
        return "\n".join(all_lines[start_idx:])

    if lines is not None:
        start, end = lines
        if start < 1 or end < start:
            raise ValueError(f"Invalid line range {start}:{end}")
        return "\n".join(all_lines[start - 1 : end])

    return "\n".join(all_lines)
