# Vimium C Assistant — Agent Skill

An offline, zero-dependency Agent Skill (`skills/vimium-c/`) for generating, explaining, validating, and troubleshooting **Vimium C** (`gdh1995/vimium-c`) configurations inside AI coding agents (Antigravity, Claude Code, Codex, Cursor, etc.).

## Features

- **Dual-Source Offline Knowledge Snapshot**: Pre-bundled snapshot extracted from both [`gdh1995/vimium-c.wiki`](https://github.com/gdh1995/vimium-c/wiki) (23 pages / 83 sections) and [`gdh1995/vimium-c`](https://github.com/gdh1995/vimium-c) source definitions (145 canonical commands, 36 aliases, 77 default key mappings, 41 options, and official Chinese + English i18n descriptions).
- **Zero-Dependency Python 3 CLI (`vimium_cli.py`)**:
  - `search`: Bilingual (Chinese + English) search over commands, options, and Wiki sections.
  - `command`: Exact/fuzzy lookup by command name, alias, or default key.
  - `wiki`: Safe section/line reader for bundled Wiki Markdown pages.
  - `validate`: Full `keyMappings` lexer/validator covering directives (`map`, `map!`, `run`, `run!`, `mapKey`, `unmap`, `unmapAll`, `shortcut`, `env`, `command`), modifier & key notation, mode suffixes (`:i`, `:o`, `:v`, `:f`, `:l`, `:m`, `:n`, `:e`, `:s`), command whitelist with typo suggestions, `runKey` options & `<v-...>` virtual key references, duplicate mappings, custom/default prefix shadowing (aware of `unmap`/`unmapAll`), and `mapKey` cycle detection.
  - `test-exclusion`: Simulates Vimium C URL exclusion rules (`:prefix`, `^regex`, plain substring, `passKeys` block-list / `^` allow-list / disable-all) against any target URL.
  - `inspect-json`: Audits full exported `vimium_c-*.json` backup files across `keyMappings`, `exclusionRules`, `searchEngines`, `userDefinedCss`, and option keys.
  - `patch-json`: Non-destructive JSON patcher with unified diff preview (`--dry-run`), `--output`, validation gate, and safe `--in-place` atomic replacement with non-clobbering `.bak` backups.
- **Portable Self-Contained Skill Package**: `skills/vimium-c/` works standalone whether symlinked or copied anywhere.

## Repository Structure

```text
vimium-c/
├── skills/vimium-c/           # 100% self-contained Agent Skill
│   ├── SKILL.md               # Agent workflow & anti-hallucination SOP
│   ├── references/            # Concise 80/20 Vimium C cheat sheets
│   ├── data/                  # Pre-bundled dual-source offline snapshot
│   └── scripts/
│       ├── vimium_cli.py      # Unified CLI (Python 3.10+ stdlib only)
│       └── vclib/             # Modular parser, validator, exclusion, json_ops, search
├── tools/
│   ├── sync_upstream.py       # Refresh skills/vimium-c/data/ from GitHub
│   └── install.py             # Install/uninstall symlink or copy to agent clients
└── tests/                     # Pure-stdlib unittest suite
```

## Installation

Install into your AI client's skills directory (defaults to symlink):

```bash
# Antigravity (~/.gemini/skills/vimium-c)
python3 tools/install.py --target antigravity

# Claude Code (~/.claude/skills/vimium-c)
python3 tools/install.py --target claude

# Shared .agents (~/.agents/skills/vimium-c)
python3 tools/install.py --target agents

# All presets at once (or use --dest <custom-dir>, --copy, --uninstall)
python3 tools/install.py --target all
```

## CLI Usage Examples

```bash
# Search in Chinese or English
python3 skills/vimium-c/scripts/vimium_cli.py search "关闭标签页"
python3 skills/vimium-c/scripts/vimium_cli.py command f

# Validate custom key mappings
python3 skills/vimium-c/scripts/vimium_cli.py validate --text "map ,x removeTab"
python3 skills/vimium-c/scripts/vimium_cli.py validate --format json --text "map ,x removTab"

# Test exclusion rules against a URL
python3 skills/vimium-c/scripts/vimium_cli.py test-exclusion \
  --pattern ":https://mail.google.com/" --pass-keys "j k" \
  --url "https://mail.google.com/mail/u/0/"

# Audit & safely preview a patch to an exported backup JSON
python3 skills/vimium-c/scripts/vimium_cli.py inspect-json vimium_c-backup.json
python3 skills/vimium-c/scripts/vimium_cli.py patch-json vimium_c-backup.json \
  --append-key-mappings "map ,x removeTab" --dry-run
```

## Refreshing the Upstream Snapshot

The repo ships with a ready-to-use offline snapshot in `skills/vimium-c/data/`. To pull newer upstream Vimium C changes from GitHub:

```bash
python3 tools/sync_upstream.py
```

The sync script clones `vimium-c.wiki` and sparse-checks-out `vimium-c` into a temporary directory, verifies minimum sanity thresholds, and swaps `skills/vimium-c/data/` atomically so existing data is never corrupted on failure.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE). Upstream Vimium C docs & command definitions belong to [`gdh1995/vimium-c`](https://github.com/gdh1995/vimium-c).
