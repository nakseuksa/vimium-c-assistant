# Vimium C Assistant Agent Skill — Design Specification

Date: 2026-12-10
Status: Draft (pending review)
Workspace: `/home/wanghaichen/codebase/vimium-c`

---

## 1. Intent & Why

[Vimium C](https://github.com/gdh1995/vimium-c) extends classic Vimium with a rich but dense configuration DSL: `map`, `mapKey`, `unmap`, `unmapAll`, `shortcut`, `env`, mode suffixes (`:i`, `:v`, `:o`, `:f`, `:l`), `runKey` command trees, Vomnibar search engines, URL exclusion rules, custom CSS, and JSON backup exports (`vimium_c-*.json`).

General-purpose LLMs frequently hallucinate Vimium C command names, mix up Vimium vs. Vimium C syntax, miss subtle key-prefix shadowing (e.g., mapping `g` while `gg` remains active), or corrupt exported JSON configs.

This project builds a **reusable, offline-ready Agent Skill** (`vimium-c`) backed by:
1. A curated + auto-synced offline knowledge snapshot sourced from both `gdh1995/vimium-c.wiki` and `gdh1995/vimium-c` source definitions (commands, default key bindings, options, and official Chinese/English i18n descriptions).
2. A zero-dependency Python 3 deterministic CLI suite that lets any coding AI agent (Antigravity, Claude Code, Codex, Cursor, etc.) search docs precisely, validate key mappings, test exclusion rules against URLs, and inspect or safely patch `vimium_c-*.json` backups before presenting configurations to the user.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Accurate generation & explanation**: Enable AI agents to answer Vimium C questions and generate valid configs across `map`/`mapKey`/`unmap`/`unmapAll`/`shortcut`/`env`/`runKey`, Vomnibar/search engines, exclusion rules, `vimium://` URLs, and custom CSS.
- **Deterministic anti-hallucination loop**: Provide CLI tools that verify every command name, key notation, directive syntax, `runKey` structure, key conflict, exclusion rule, and JSON export before output reaches the user.
- **Zero-network, zero-install runtime**: Pre-bundle the cleaned offline snapshot in the repo and use Python 3 standard library only (`>=3.10`, zero pip dependencies) so the skill works immediately after install or clone.
- **Bilingual (Chinese + English) usability**: Index official `zh` and `en` command/option descriptions alongside Wiki content so Chinese natural-language queries reliably locate exact English commands and Wiki sections.
- **Portable, shareable Skill package**: Keep `skills/vimium-c/` 100% self-contained while providing root-level upstream sync, installation, and test tooling.

### Non-Goals
- No standalone web UI, chat frontend, or LLM API wrapper (reuses the user's existing AI agent client).
- No MCP server daemon in v1 (though modular `vclib/` design keeps a thin MCP wrapper easy in the future).
- No browser extension runtime component or direct browser storage read/write.
- No interactive typing-tutor or gamified shortcut drill app.

### Anti-Goals (Failure Conditions Even If Code "Works")
- **Context bloat**: Dumping entire Wiki pages or raw JSON tables into the agent's prompt. The skill must use progressive disclosure (`SKILL.md` -> concise `references/` -> targeted CLI search returning small excerpts).
- **Silent data corruption**: Mutating a user's `vimium_c-*.json` backup in-place without explicit opt-in or backup, or stripping unknown Vimium C settings fields when patching.
- **False confidence / silent sync degradation**: If upstream Vimium C changes file structure and extraction finds 0 commands or fails to parse core files, `sync_upstream.py` must fail loudly instead of overwriting `data/` with empty/broken snapshots.
- **Broken standalone portability**: Having `skills/vimium-c/scripts/vimium_cli.py` depend on files outside `skills/vimium-c/`.

---

## 3. Constraints

- **Runtime**: Python 3 standard library only (tested on Python 3.13; target `>=3.10` compatibility). No third-party packages required for runtime CLI or tests.
- **Sync tooling**: Uses `git` CLI (`git clone --depth 1` and sparse checkout) via `subprocess` in `tools/sync_upstream.py`; only needed when refreshing upstream snapshots, never at runtime.
- **Skill portability**: Everything needed at runtime lives inside `skills/vimium-c/`. Symlinking or copying `skills/vimium-c/` alone into `~/.gemini/skills/vimium-c`, `~/.claude/skills/vimium-c`, or `.agents/skills/vimium-c` must work out of the box.
- **Data footprint**: Committed snapshot in `skills/vimium-c/data/` should remain lean (raw wiki Markdown + structured JSON indexes, excluding binary images/git history).

---

## 4. Approaches Considered

| Approach | Summary | Trade-offs | Decision |
| :--- | :--- | :--- | :--- |
| **A. Self-contained modular Skill + root scaffolding** | `skills/vimium-c/` contains `SKILL.md`, `references/`, `data/`, `scripts/vimium_cli.py`, and `scripts/vclib/` modules. Repo root holds `tools/sync_upstream.py`, `tools/install.py`, `tests/`, and `README.md`. | `skills/vimium-c/` is 100% self-contained whether symlinked or copied; clean module boundaries make parser, conflict detector, JSON patcher, and unit tests maintainable. Maintainers run `sync` from repo root. | **Chosen** — Best balance of portability, Plugin/Skill spec alignment, and code maintainability. |
| **B. Single-file CLI inside `skills/vimium-c/`** | Collapse all subcommands, parsers, validators, search, and JSON patchers into one `scripts/vimium_cli.py`. | Minimal file count, but full diagnostic suite will exceed ~1,200+ lines in one file, hurting debugging, readability, and modular unit testing. | Rejected |
| **C. Root `src/` package + thin wrapper in `skills/vimium-c/`** | Put core library in root `src/vimium_c_assistant/` and import upward from `skills/vimium-c/scripts/`. | Familiar Python packaging layout, but breaks standalone copying of `skills/vimium-c/` without the parent repo. | Rejected |

---

## 5. Architecture & Repository Layout

```text
vimium-c/
├── README.md                              # Project overview, install, CLI usage, sync guide
├── LICENSE                                # MIT (or builder choice if unspecified; MIT proposed)
├── docs/
│   └── superpowers/specs/                 # Design specs
├── skills/
│   └── vimium-c/                          # 100% self-contained Agent Skill
│       ├── SKILL.md                       # Skill metadata, trigger description, anti-hallucination SOP
│       ├── references/                    # Curated, high-signal concise cheat sheets
│       │   ├── key-mappings-syntax.md     # map/mapKey/unmap/unmapAll/shortcut/env + mode suffixes
│       │   ├── runkey-and-recipes.md      # runKey command trees, IME mapKey, common recipes
│       │   └── config-modules.md          # Exclusion rules, Vomnibar/search engines, CSS, JSON tips
│       ├── data/                          # Generated by tools/sync_upstream.py (committed snapshot)
│       │   ├── metadata.json              # Upstream repo/wiki commit SHAs, sync timestamp, schema version
│       │   ├── commands.json              # All commands: name, canonical name/aliases, defaults, zh/en desc, options hints
│       │   ├── options.json               # Vimium C settings keys, default values, types/descriptions
│       │   ├── wiki_index.json            # Section-level searchable index over wiki Markdown
│       │   └── wiki/                      # Cleaned Markdown pages from gdh1995/vimium-c.wiki
│       └── scripts/
│           ├── vimium_cli.py              # Unified executable CLI entry point (JSON & text output)
│           └── vclib/                     # Pure-stdlib core package (local to skill)
│               ├── __init__.py
│               ├── data_loader.py         # Loads data/*.json relative to skill root
│               ├── search.py              # Bilingual search over commands, options, and wiki sections
│               ├── key_parser.py          # Lexer/parser for keyMappings lines, key sequences, options, runKey
│               ├── validator.py           # Semantic validator (whitelist, key notation, conflicts, runKey)
│               ├── exclusion.py           # Exclusion rule parser & URL matcher (prefix + regex)
│               └── json_ops.py            # vimium_c-*.json reader, full audit, non-destructive patcher
├── tools/
│   ├── sync_upstream.py                   # Dual-source fetcher & extractor (wiki + main repo sparse clone)
│   └── install.py                         # Symlink/copy installer for Antigravity, Claude Code, .agents
└── tests/                                 # Python unittest suite with realistic fixtures
    ├── fixtures/                          # Sample vimium_c-*.json, keyMappings, mock upstream snippets
    ├── test_key_parser.py
    ├── test_validator.py
    ├── test_exclusion.py
    ├── test_json_ops.py
    ├── test_search.py
    ├── test_cli.py
    └── test_sync_extractors.py
```

---

## 6. Detailed Component Specifications

### 6.1 Dual-Source Data Snapshot (`tools/sync_upstream.py` & `skills/vimium-c/data/`)

**Sources:**
1. **Wiki repo**: `https://github.com/gdh1995/vimium-c.wiki.git` (shallow clone `--depth 1`).
2. **Main repo**: `https://github.com/gdh1995/vimium-c.git` (shallow sparse clone `--depth 1 --filter=blob:none --sparse`), checking out only source directories containing command registries, default key mappings, settings/options definitions, and `i18n/` localization files (e.g., `background/`, `typings/`, `i18n/`, `_locales/` as present in the repo).

**Atomic & Safe Sync Behavior:**
- Clone into a temporary directory, run extractors, and assert sanity thresholds (e.g., `len(commands) >= 50`, `len(wiki_pages) >= 10`, `len(options) >= 20`).
- Only replace `skills/vimium-c/data/` after all extractors and sanity assertions succeed; on failure, preserve existing `data/` untouched and exit non-zero with diagnostic details.
- Support `--local-wiki <path>` and `--local-repo <path>` flags so the sync pipeline can be tested deterministically offline or run against local checkouts.

**Data Schemas:**
- **`metadata.json`**: `{ schema_version, synced_at_utc, upstream_repo_sha, upstream_wiki_sha, counts: { commands, aliases, default_mappings, options, wiki_pages, wiki_sections } }`.
- **`commands.json`**:
  - `commands`: map of `commandName -> { name, category, default_keys: [...], zh_desc, en_desc, aliases: [...], source_file }`
  - `default_mappings`: map of `key_sequence -> commandName` (derived from Vimium C's built-in defaults, used for override/shadowing warnings)
  - `directives`: fixed list of supported mapping directives (`map`, `mapKey`, `unmap`, `unmapAll`, `shortcut`, `env`)
- **`options.json`**:
  - `options`: map of `optionKey -> { key, default_type, default_value, zh_desc, en_desc }` (used to validate top-level keys in `vimium_c-*.json`, while tolerating metadata keys like `name`, `@time`, `vimiumExtensionInjector`, etc.).
- **`wiki/` & `wiki_index.json`**:
  - Markdown files stored cleanly under `data/wiki/`.
  - `wiki_index.json` splits each page by headings (`#`/`##`/`###`) into chunks `{ page, heading, line_start, line_end, tokens, preview }` so CLI search returns targeted snippets + exact file paths/line numbers without dumping entire pages.

### 6.2 CLI Tool (`skills/vimium-c/scripts/vimium_cli.py`)

All subcommands support `--format text|json` (default `text` for readability; `json` for structured machine parsing) and clear exit codes (`0` = ok / clean, `1` = validation errors found or invalid user input, `2` = internal/IO error).

1. **`search <query> [--scope all|commands|options|wiki] [--limit N]`**
   - Bilingual keyword search across `commands.json` (command names, aliases, default keys, `zh_desc`, `en_desc`), `options.json`, and `wiki_index.json`.
   - Returns ranked matches with concise excerpts and exact references (`page` + `line_start-line_end`).
2. **`command <name-or-key>`**
   - Exact/fuzzy lookup by command name (e.g., `LinkHints.activate`, `runKey`, `removeTab`) or default key (e.g., `f`, `gg`, `<c-e>`).
   - Shows canonical command name, default keys, `zh`/`en` description, and related Wiki sections.
3. **`wiki <page> [--section <heading>] [--lines START:END]`**
   - Reads a specific Wiki page or section slice from `data/wiki/` so the agent only loads what it needs.
4. **`validate (--text <str> | --file <path> | --stdin) [--strict]`**
   - Parses and validates Vimium C `keyMappings` text.
   - Checks implemented in `key_parser.py` + `validator.py`:
     - **Directive syntax (`error`)**: Validates `map`, `mapKey`, `unmap`, `unmapAll`, `shortcut`, `env` argument counts and structure; supports `#` / `"` comments and line continuations if used by Vimium C.
     - **Key notation (`error`)**: Validates single keys and angle-bracket modifiers (`<c-x>`, `<a-x>`, `<m-x>`, `<s-x>`, combined `<c-a-x>`, special keys like `<enter>`, `<esc>`, `<space>`, `<tab>`, `<f1>`..`<f12>`, `<v-...>` virtual keys, and mode suffixes on `mapKey` such as `<f:o>`, `<a:i>`, `<a:v>`, `<a:f>`, `<a:l>`, `<c-e:i>`). Flags common mistakes (e.g., `<ctrl-a>` instead of `<c-a>`, unclosed `<`, invalid modifier order or unknown modifier).
     - **Command whitelist (`error`)**: Checks target command against `commands.json` (plus `shortcut` built-in names and `runKey`). Suggests closest valid command names on typo.
     - **`runKey` & `env` validation (`error` / `warning`)**: Checks `runKey` option syntax (`keys="..."`, `expect=...`, `mask`, `$then`/`$else` options, `$key` references) and warns when `runKey` references a `<v-...>` virtual key or `env` name that isn't defined in the mapping block.
     - **Conflict & shadowing analysis (`warning`, or `error` under `--strict`)**:
       - Duplicate mapping for the exact same key sequence in the same block.
       - Prefix shadowing within custom mappings (e.g., `map g ...` + `map gg ...` where the shorter prefix shadows the longer sequence).
       - Unintended shadowing/overriding against Vimium C default key bindings (aware of `unmapAll` and explicit `unmap` clearing defaults beforehand!).
       - `mapKey` cycles or self-mappings.
5. **`test-exclusion (--rules-file <path> | --json <vimium_c.json> | --pattern <pat> [--pass-keys <keys>]) --url <url>`**
   - Evaluates Vimium C exclusion rules against a target URL using Vimium C's matching semantics:
     - `:pattern` prefix matching (substring/URL-prefix semantics used by Vimium C when pattern starts with `:`)
     - `^pattern` regex matching
     - Plain URL prefix matching (auto-anchored behavior)
   - Reports which rule(s) matched (in evaluation order), effective `passKeys` (empty = all Vimium C keys disabled on that URL; `^...` = only listed keys enabled / inverted passKeys; otherwise = listed keys passed through to page), and emits a **warning** if a regex uses JS-specific syntax that Python `re` cannot evaluate identically.
6. **`inspect-json <vimium_c.json>`**
   - Reads a full exported `vimium_c-*.json` configuration file.
   - Summarizes metadata (`name`, `@time`, active customizations) and runs full diagnostics across:
     - `keyMappings` (via `validator.py`)
     - `exclusionRules` (pattern syntax, empty/redundant rules)
     - `searchEngines` (rule line format, `%s`/`$s` placeholders, duplicate keyword prefixes)
     - `userDefinedCss` (basic unbalanced brace sanity check)
     - Unknown top-level setting keys (warning against `options.json`, ignoring known export metadata keys)
7. **`patch-json <vimium_c.json> [operations...] [--output <path> | --in-place] [--dry-run]`**
   - Safely modifies an exported `vimium_c-*.json` while preserving all untouched fields and key ordering.
   - Supported patch operations:
     - `--set-key-mappings-file <path>` / `--append-key-mappings <str>` (validates resulting `keyMappings` before writing; refuses write if `error` diagnostics exist unless `--force`)
     - `--add-exclusion <pattern> [--pass-keys <keys>]` / `--remove-exclusion <pattern>`
     - `--set-option <key>=<json_value>`
   - **Non-destructive default**:
     - With `--dry-run` or neither `--output` nor `--in-place`: prints unified diff + validation summary without modifying any file.
     - With `--output <path>`: writes patched JSON to the new path.
     - With `--in-place`: creates `<file>.bak` (or timestamped backup if `.bak` exists) first, then atomically writes the updated JSON.

### 6.3 Skill Instructions (`skills/vimium-c/SKILL.md` & `references/`)

- **`SKILL.md`**:
  - Clear frontmatter (`name: vimium-c`, trigger-rich `description` in Chinese & English covering Vimium C configuration, key mappings, `runKey`, `mapKey`, Vomnibar, exclusion rules, CSS, and `vimium_c-*.json` debugging).
  - Mandatory Agent SOP:
    1. **Lookup first**: Never guess Vimium C command names, options, or `runKey` syntax; call `vimium_cli.py search` / `command` / `wiki` or read targeted `references/` first.
    2. **Validate before delivering**: Always run `vimium_cli.py validate` on generated/edited `keyMappings` (and `test-exclusion` on exclusion rules, or `inspect-json` on backups) before answering the user. Fix all `error`s and explicitly disclose any intentional `warning`s (e.g., overriding a default key).
    3. **Safe JSON handling**: Default to diff preview or new output file when patching `vimium_c-*.json`; only use `--in-place` when the user explicitly asks to overwrite their file.
    4. **Concise deliverable format**: Present ready-to-paste config snippets (clearly labeled with which Vimium C Options field they belong in) plus brief explanations.
- **`references/`**:
  - Three focused, concise Markdown guides (~100-200 lines each) distilling the 80/20 patterns (syntax rules, `runKey` & Chinese IME `mapKey` recipes, exclusion/Vomnibar/CSS patterns) so common tasks need minimal tool calls while deep/rare questions use `vimium_cli.py search/wiki`.

### 6.4 Installer (`tools/install.py`)

- Installs `skills/vimium-c/` via symlink (default) or `--copy` into supported agent skill locations:
  - `--target antigravity` -> `~/.gemini/skills/vimium-c`
  - `--target claude` -> `~/.claude/skills/vimium-c`
  - `--target agents` -> `~/.agents/skills/vimium-c`
  - `--target all` or custom `--dest <dir>`
- Refuses to overwrite an existing non-symlink directory unless `--force` is passed, and supports `--uninstall`.

---

## 7. Verification & Testing Strategy

- Pure `unittest` suite under `tests/` runnable via `python3 -m unittest discover -s tests`.
- Test coverage must include:
  - `key_parser` & `validator`: all directives (`map`, `mapKey`, `unmap`, `unmapAll`, `shortcut`, `env`), mode suffixes, `<c-a-s-x>` modifiers, invalid keys, unknown commands with suggestions, `runKey` options/virtual key references, prefix shadowing with and without `unmapAll`/`unmap`, `mapKey` cycles.
  - `exclusion`: `:prefix`, `^regex`, plain prefix, inverted `^passKeys`, multi-rule precedence, JS-only regex warning handling.
  - `json_ops`: `inspect-json` diagnostics on valid/broken backups, `patch-json` field preservation, dry-run diff, `--output`, `--in-place` backup creation, refusal on invalid keyMappings.
  - `search`: bilingual Chinese & English queries hitting commands, default keys, options, and wiki sections.
  - `sync_upstream`: offline fixture tests verifying extractors parse real Vimium C TypeScript/i18n/wiki syntax and fail loudly when sanity thresholds fail.
  - End-to-end CLI subprocess tests (`vimium_cli.py`) for both `text` and `json` outputs and exit codes.

---

## 8. Left to the Builder

The implementer is free to decide the following without re-consulting the user:
- Exact ranking formula inside `vclib/search.py` (e.g., weighted BM25/token overlap + exact/prefix boost for command names and default keys).
- Exact TypeScript regex/token extraction patterns in `tools/sync_upstream.py` after inspecting the freshly cloned upstream `gdh1995/vimium-c` source files.
- Exact terminal formatting of `--format text` output (tables, diagnostic icons, line pointers) and exact JSON field naming details inside CLI `--format json` envelopes, as long as outputs remain deterministic and self-documenting.
- Exact wording and examples inside `skills/vimium-c/references/*.md` and `README.md`.
- License file choice (default MIT) and `.gitignore` entries.
