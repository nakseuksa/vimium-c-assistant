from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class DataLoadError(RuntimeError):
    """Raised when skill data files are missing or malformed."""


@dataclass(frozen=True)
class CommandInfo:
    name: str
    category: str
    default_keys: tuple[str, ...]
    zh_desc: str
    en_desc: str
    aliases: tuple[str, ...]
    source_file: str


@dataclass(frozen=True)
class OptionInfo:
    key: str
    default_type: str
    default_value: object
    zh_desc: str
    en_desc: str


@dataclass(frozen=True)
class WikiSection:
    page: str
    heading: str
    line_start: int
    line_end: int
    tokens: tuple[str, ...]
    preview: str


@dataclass(frozen=True)
class DataStore:
    data_dir: Path
    metadata: dict[str, Any]
    commands: dict[str, CommandInfo]
    alias_to_command: dict[str, str]
    default_mappings: dict[str, str]
    directives: tuple[str, ...]
    options: dict[str, OptionInfo]
    wiki_sections: tuple[WikiSection, ...]


def skill_root() -> Path:
    """Return the root directory of the vimium-c skill, independent of CWD."""
    return Path(__file__).resolve().parents[2]


def _read_json(path: Path) -> Any:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DataLoadError(f"Failed to read data file {path}: {exc}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Malformed JSON in {path}: {exc}") from exc


def load_data(data_dir: Path | None = None) -> DataStore:
    """Load the offline Vimium C snapshot from data_dir (default: <skill_root>/data)."""
    resolved_dir = (data_dir if data_dir is not None else skill_root() / "data").resolve()
    if not resolved_dir.is_dir():
        raise DataLoadError(f"Data directory does not exist: {resolved_dir}")

    metadata = _read_json(resolved_dir / "metadata.json")
    commands_raw = _read_json(resolved_dir / "commands.json")
    options_raw = _read_json(resolved_dir / "options.json")
    wiki_raw = _read_json(resolved_dir / "wiki_index.json")

    try:
        commands: dict[str, CommandInfo] = {}
        alias_to_command: dict[str, str] = {}
        for cmd_name, info in commands_raw["commands"].items():
            aliases = tuple(info.get("aliases", ()))
            cmd = CommandInfo(
                name=info.get("name", cmd_name),
                category=info.get("category", "misc"),
                default_keys=tuple(info.get("default_keys", ())),
                zh_desc=info.get("zh_desc", ""),
                en_desc=info.get("en_desc", ""),
                aliases=aliases,
                source_file=info.get("source_file", ""),
            )
            commands[cmd.name] = cmd
            alias_to_command[cmd.name] = cmd.name
            for alias in aliases:
                alias_to_command[alias] = cmd.name

        default_mappings = dict(commands_raw.get("default_mappings", {}))
        directives = tuple(commands_raw["directives"])

        options: dict[str, OptionInfo] = {}
        for opt_key, info in options_raw["options"].items():
            options[opt_key] = OptionInfo(
                key=info.get("key", opt_key),
                default_type=info.get("default_type", "unknown"),
                default_value=info.get("default_value"),
                zh_desc=info.get("zh_desc", ""),
                en_desc=info.get("en_desc", ""),
            )

        wiki_sections = tuple(
            WikiSection(
                page=sec["page"],
                heading=sec.get("heading", ""),
                line_start=int(sec["line_start"]),
                line_end=int(sec["line_end"]),
                tokens=tuple(sec.get("tokens", ())),
                preview=sec.get("preview", ""),
            )
            for sec in wiki_raw["sections"]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise DataLoadError(f"Invalid schema in {resolved_dir}: {exc}") from exc

    return DataStore(
        data_dir=resolved_dir,
        metadata=metadata,
        commands=commands,
        alias_to_command=alias_to_command,
        default_mappings=default_mappings,
        directives=directives,
        options=options,
        wiki_sections=wiki_sections,
    )
