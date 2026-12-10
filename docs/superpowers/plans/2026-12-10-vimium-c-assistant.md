# Vimium C Assistant Agent Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a self-contained, zero-dependency Python 3 Agent Skill (`skills/vimium-c/`) with a dual-source offline knowledge snapshot (Vimium C Wiki + source repo commands/options/i18n), a full deterministic diagnostic/patch CLI suite, an upstream sync tool, and a multi-agent installer.

**Architecture:** `skills/vimium-c/` is 100% self-contained (`SKILL.md`, `references/`, `data/`, `scripts/vimium_cli.py`, and modular `scripts/vclib/`). Root-level `tools/sync_upstream.py` fetches `gdh1995/vimium-c.wiki` and sparse-checked-out `gdh1995/vimium-c` source files into `skills/vimium-c/data/` atomically with sanity thresholds; `tools/install.py` links/copies the skill to Antigravity, Claude Code, or `.agents/skills`.

**Tech Stack:** Python 3.10+ (standard library only, tested on Python 3.13), `unittest`, `git` CLI (for upstream sync only).

**Spec:** `docs/superpowers/specs/2026-12-10-vimium-c-assistant-design.md`

## Global Constraints

- Runtime CLI and all tests MUST use Python 3 standard library only (`>=3.10`, zero third-party packages).
- `skills/vimium-c/` MUST be 100% self-contained: runtime scripts MUST NOT import or read anything outside `skills/vimium-c/`.
- All `vimium_cli.py` subcommands MUST support `--format text|json` (default `text`) and exit codes `0` (ok), `1` (validation error / invalid user input), `2` (internal / IO error).
- `patch-json` MUST be non-destructive by default (diff preview or `--output <path>`); `--in-place` MUST create a backup before atomically replacing the file, and MUST refuse to write when resulting `keyMappings` have `error` diagnostics unless `--force` is passed.
- `tools/sync_upstream.py` MUST validate sanity thresholds (`commands >= 50`, `wiki_pages >= 10`, `options >= 20`) in a staging directory before replacing `skills/vimium-c/data/`; failures MUST leave existing `data/` untouched.
- Repository layout MUST keep the skill under `skills/vimium-c/SKILL.md` with pre-bundled `data/` committed to git.

## Review Focus

- `#` inside quoted option values or URLs in `keyMappings` (e.g., `url="https://example.com/#sec"`): must not be stripped as a comment; pinned in Task 2 (`test_hash_inside_quoted_option_not_stripped`).
- UTF-8 BOM (`utf-8-sig`) and unknown metadata keys in exported `vimium_c-*.json`: must parse cleanly and preserve unknown fields/order on patch; pinned in Task 5 (`test_bom_and_unknown_metadata_preserved`).
- Repeated `--in-place` patching when `<file>.bak` already exists: must not clobber the original `.bak`, creating a unique numbered/timestamped backup instead; pinned in Task 5 (`test_in_place_does_not_clobber_existing_bak`).
- Path traversal in `vimium_cli.py wiki <page>` (e.g., `../../etc/passwd`): must reject paths escaping `data/wiki/` cleanly; pinned in Task 6 (`test_wiki_path_traversal_rejected`).
- Running `vimium_cli.py` from any working directory or copied outside the repo: `data_loader` must resolve `data/` relative to `__file__` (`Path(__file__).resolve().parents[2] / "data"`), never CWD; pinned in Task 1 (`test_load_data_independent_of_cwd`).

---

## File Map

| Path | Responsibility |
| :--- | :--- |
| `.gitignore`, `LICENSE`, `README.md` | Repo hygiene, MIT license, public usage & install guide |
| `skills/vimium-c/SKILL.md` | Agent trigger metadata and anti-hallucination SOP |
| `skills/vimium-c/references/{key-mappings-syntax,runkey-and-recipes,config-modules}.md` | Concise 80/20 cheat sheets for progressive disclosure |
| `skills/vimium-c/data/{metadata,commands,options,wiki_index}.json`, `data/wiki/*.md` | Pre-bundled dual-source offline snapshot |
| `skills/vimium-c/scripts/vimium_cli.py` | Executable CLI entrypoint (`search`, `command`, `wiki`, `validate`, `test-exclusion`, `inspect-json`, `patch-json`) |
| `skills/vimium-c/scripts/vclib/data_loader.py` | Dataclasses and loader for `data/*.json` relative to skill root |
| `skills/vimium-c/scripts/vclib/key_parser.py` | Directive, key-sequence, mode-suffix, and option lexer/parser |
| `skills/vimium-c/scripts/vclib/validator.py` | Whitelist, key notation, `runKey`/`env`, duplicate, prefix-shadowing, and `mapKey` cycle validator |
| `skills/vimium-c/scripts/vclib/exclusion.py` | Exclusion rule parser and URL match simulator (`:`, `^`, plain, `^passKeys`, JS regex warning) |
| `skills/vimium-c/scripts/vclib/json_ops.py` | `vimium_c-*.json` full inspector and non-destructive/atomic patcher |
| `skills/vimium-c/scripts/vclib/search.py` | Bilingual (CJK + ASCII) search across commands, options, and wiki sections + safe wiki reader |
| `tools/sync_upstream.py` | Dual-source fetcher (`vimium-c.wiki` + sparse `vimium-c`) with atomic staging and `--local-*` offline mode |
| `tools/install.py` | Symlink/copy installer & uninstaller for Antigravity, Claude Code, `.agents` |
| `tests/test_*.py`, `tests/fixtures/*` | Pure-stdlib `unittest` suite |

---

### Task 1: Repo Foundation, Data Models & Loader

**Files:**
- Create: `.gitignore`
- Create: `LICENSE`
- Create: `skills/vimium-c/scripts/vclib/__init__.py`
- Create: `skills/vimium-c/scripts/vclib/data_loader.py`
- Create: `tests/fixtures/sample_data/metadata.json`
- Create: `tests/fixtures/sample_data/commands.json`
- Create: `tests/fixtures/sample_data/options.json`
- Create: `tests/fixtures/sample_data/wiki_index.json`
- Create: `tests/fixtures/sample_data/wiki/Home.md`
- Test: `tests/test_data_loader.py`

**Interfaces:**
- Consumes: none.
- Produces in `vclib.data_loader`:
  - `class DataLoadError(RuntimeError)`
  - `@dataclass(frozen=True) class CommandInfo(name: str, category: str, default_keys: tuple[str, ...], zh_desc: str, en_desc: str, aliases: tuple[str, ...], source_file: str)`
  - `@dataclass(frozen=True) class OptionInfo(key: str, default_type: str, default_value: object, zh_desc: str, en_desc: str)`
  - `@dataclass(frozen=True) class WikiSection(page: str, heading: str, line_start: int, line_end: int, tokens: tuple[str, ...], preview: str)`
  - `@dataclass(frozen=True) class DataStore(data_dir: Path, metadata: dict, commands: dict[str, CommandInfo], alias_to_command: dict[str, str], default_mappings: dict[str, str], directives: tuple[str, ...], options: dict[str, OptionInfo], wiki_sections: tuple[WikiSection, ...])`
  - `skill_root() -> Path`
  - `load_data(data_dir: Path | None = None) -> DataStore`

- [ ] **Step 1: Initialize git repo, `.gitignore`, `LICENSE`, and seed sample fixture data**

Create `.gitignore` (ignoring `__pycache__/`, `*.pyc`, `.pytest_cache/`, `*.egg-info/`, `.venv/`, `.DS_Store`), MIT `LICENSE`, and `tests/fixtures/sample_data/` containing realistic minimal JSON files (`metadata.json`, `commands.json` with at least `LinkHints.activate`, `scrollDown`, `removeTab`, `restoreTab`, `runKey`, `openUrl`, `Vomnibar.activate`, plus defaults `f`, `j`, `x`, `X`, `gg`, `gi`, `o`; `options.json` with `keyMappings`, `exclusionRules`, `searchEngines`, `userDefinedCss`; `wiki_index.json` + `wiki/Home.md`). Initialize git (`git init`) if not yet initialized.

- [ ] **Step 2: Write failing tests in `tests/test_data_loader.py`**

```python
import os
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.data_loader import DataLoadError, load_data, skill_root


class TestDataLoader(unittest.TestCase):
    def test_load_sample_data(self):
        sample_dir = Path(__file__).resolve().parent / "fixtures" / "sample_data"
        ds = load_data(sample_dir)
        self.assertIn("LinkHints.activate", ds.commands)
        self.assertEqual(ds.default_mappings["f"], "LinkHints.activate")
        self.assertIn("map", ds.directives)
        self.assertIn("keyMappings", ds.options)
        self.assertGreaterEqual(len(ds.wiki_sections), 1)

    def test_load_data_independent_of_cwd(self):
        old_cwd = Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.chdir(tmp)
                self.assertEqual(skill_root(), Path(__file__).resolve().parents[1] / "skills" / "vimium-c")
        finally:
            os.chdir(old_cwd)

    def test_missing_or_corrupt_data_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DataLoadError):
                load_data(Path(tmp))
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m unittest tests.test_data_loader -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'vclib'`.

- [ ] **Step 4: Implement `skills/vimium-c/scripts/vclib/__init__.py` and `data_loader.py`**

Implement `skill_root()` using `Path(__file__).resolve().parents[2]` (so `vclib/data_loader.py` -> `scripts/` -> `skills/vimium-c/`). Implement `load_data(data_dir: Path | None = None) -> DataStore`: default `data_dir` to `skill_root() / "data"`, load `metadata.json`, `commands.json`, `options.json`, `wiki_index.json` with `utf-8`, build `alias_to_command` lookup (mapping both canonical names and aliases case-sensitively), and wrap `OSError`/`json.JSONDecodeError`/`KeyError` into `DataLoadError`.

- [ ] **Step 5: Run tests to verify pass**

Run: `python3 -m unittest tests.test_data_loader -v`
Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```bash
git add .gitignore LICENSE docs/ skills/vimium-c/scripts/vclib/ tests/
git commit -m "feat: add repo foundation and skill data loader"
```

---

### Task 2: Key Mappings Lexer & Parser (`key_parser.py`)

**Files:**
- Create: `skills/vimium-c/scripts/vclib/key_parser.py`
- Test: `tests/test_key_parser.py`

**Interfaces:**
- Consumes: none.
- Produces in `vclib.key_parser`:
  - `@dataclass(frozen=True) class KeyToken(raw: str, canonical: str, is_virtual: bool, mode_suffix: str | None)`
  - `@dataclass(frozen=True) class ParseIssue(line: int, code: str, message: str, suggestion: str | None = None)`
  - `@dataclass(frozen=True) class MappingDirective(line: int, directive: str, raw_line: str, args: tuple[str, ...], key_tokens: tuple[KeyToken, ...], target: str | None, options: dict[str, str | bool])`
  - `@dataclass(frozen=True) class ParsedMappings(directives: tuple[MappingDirective, ...], issues: tuple[ParseIssue, ...])`
  - `tokenize_key_sequence(seq: str, allow_mode_suffix: bool = False) -> tuple[list[KeyToken], list[ParseIssue]]`
  - `parse_command_options(tokens: list[str], line: int) -> tuple[dict[str, str | bool], list[ParseIssue]]`
  - `parse_key_mappings(text: str) -> ParsedMappings`

- [ ] **Step 1: Write failing tests in `tests/test_key_parser.py`**

Include tests verifying:
- `test_basic_directives`: parses `map`, `mapKey`, `unmap`, `unmapAll`, `shortcut`, `env` with `#` and `"` full-line comments and blank lines skipped.
- `test_hash_inside_quoted_option_not_stripped`: `map gn openUrl url="https://example.com/#sec"` preserves `url="https://example.com/#sec"` intact, whereas trailing ` # real comment` outside quotes is stripped.
- `test_key_tokens_and_modifiers`: valid `<c-a>`, `<a-s-f>`, `<enter>`, `<f12>`, `<v-next>`, multi-key `gg`, and `mapKey <a:i> <c-e:i>` (mode suffixes `:i`, `:v`, `:o`, `:f`, `:l` allowed when `allow_mode_suffix=True`, rejected on `map` target key if invalid).
- `test_invalid_key_notation`: `<ctrl-a>` produces `ParseIssue` with code `INVALID_MODIFIER` and suggestion `<c-a>`; unclosed `<c-a` produces `UNCLOSED_KEY_BRACKET`; unknown special key `<foobar>` produces `INVALID_SPECIAL_KEY`.
- `test_runkey_and_line_continuation`: parses backslash line continuation (`\` at EOL) and quoted `runKey` options like `map ,r runKey keys="j" expect="a#b" mask`.
- `test_invalid_directive_and_arity`: unknown directive `mapp j scrollDown` produces `UNKNOWN_DIRECTIVE`; `map j` (missing command) produces `MISSING_ARGUMENT`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_key_parser -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `skills/vimium-c/scripts/vclib/key_parser.py`**

Key parsing details to pin:
- Strip comments respecting single/double quotes and backslash escapes: `#` or `"` at start of trimmed line is a full-line comment; inline `#` is a comment only when preceded by whitespace and outside quotes.
- Support line continuations (`\` immediately before newline) while tracking original 1-based start line numbers.
- Allowed modifiers: `a`, `c`, `m`, `s` (case-insensitive, normalized lowercase sorted order `a-c-m-s` for `canonical`). Flag verbose aliases (`ctrl`->`c`, `alt`->`a`, `meta`/`cmd`->`m`, `shift`->`s`) with concrete suggestions.
- Allowed special keys: `enter`, `cr`, `esc`, `space`, `tab`, `backspace`, `delete`, `up`, `down`, `left`, `right`, `home`, `end`, `pageup`, `pagedown`, `insert`, `left-mouse`, `right-mouse`, `f1`..`f12`, plus virtual keys `<v-...>` (`is_virtual=True`) and single characters (including non-ASCII CJK/punctuation for `mapKey`).
- Mode suffixes `:i`, `:v`, `:o`, `:f`, `:l` (and `:n` normal) allowed inside angle-bracket tokens when `allow_mode_suffix=True` (used for `mapKey`).
- Option parser parses `key=value` (quoted or unquoted, decoding escaped quotes) and boolean flags (`mask`, `sed`, etc.) for `map`, `shortcut`, and `env`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests.test_key_parser -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/vimium-c/scripts/vclib/key_parser.py tests/test_key_parser.py
git commit -m "feat: add Vimium C keyMappings lexer and parser"
```

---

### Task 3: Semantic & Conflict Validator (`validator.py`)

**Files:**
- Create: `skills/vimium-c/scripts/vclib/validator.py`
- Test: `tests/test_validator.py`

**Interfaces:**
- Consumes: `DataStore` (`vclib.data_loader`), `parse_key_mappings`, `ParsedMappings`, `MappingDirective` (`vclib.key_parser`).
- Produces in `vclib.validator`:
  - `@dataclass(frozen=True) class Diagnostic(severity: str, code: str, line: int, message: str, suggestion: str | None = None)` (`severity` in `{"error", "warning"}`)
  - `@dataclass(frozen=True) class ValidationResult(diagnostics: tuple[Diagnostic, ...], ok: bool, error_count: int, warning_count: int)`
  - `validate_key_mappings(text: str, data: DataStore, strict: bool = False) -> ValidationResult`

- [ ] **Step 1: Write failing tests in `tests/test_validator.py`**

Include tests verifying:
- `test_valid_clean_config`: valid mappings using `sample_data` return `ok=True`, `error_count=0`.
- `test_unknown_command_suggests_closest`: `map x removTab` produces `error` `UNKNOWN_COMMAND` with suggestion containing `removeTab`.
- `test_prefix_shadowing_custom`: `map g scrollDown` + `map gg scrollDown` produces `warning` `PREFIX_SHADOWING` pointing at the conflicting line.
- `test_default_override_and_unmap_awareness`: `map f scrollDown` warns `OVERRIDES_DEFAULT`; `unmap f\nmap f scrollDown` suppresses default-override warning; `unmapAll\nmap g scrollDown` suppresses shadowing warning against default `gg`/`gi`.
- `test_duplicate_mapping_warning`: two `map x removeTab` lines produce `warning` `DUPLICATE_MAPPING`.
- `test_runkey_options_and_virtual_key_reference`: `map ,r runKey` with no `keys`/`expect`/`$then` emits `error` `RUNKEY_MISSING_TARGET`; `map ,r runKey keys="<v-missing>"` without `map <v-missing> ...` emits `warning` `UNDEFINED_VIRTUAL_KEY`; defining `map <v-next> scrollDown` clears the warning.
- `test_mapkey_cycle_detection`: `mapKey a b\nmapKey b a` emits `warning` `MAPKEY_CYCLE`; `mapKey a a` emits `warning` `MAPKEY_SELF`.
- `test_strict_mode_fails_on_warnings`: `strict=True` sets `ok=False` when `warning_count > 0` and `error_count == 0`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_validator -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `skills/vimium-c/scripts/vclib/validator.py`**

Implement `validate_key_mappings`:
- Run `parse_key_mappings(text)` and convert all `ParseIssue`s to `Diagnostic(severity="error", ...)`.
- Track active default mappings (starting from `dict(data.default_mappings)`): `unmapAll` clears active defaults (and any previously tracked custom mappings? In Vimium C, `unmapAll` clears built-in defaults only or precedes user maps; track active defaults cleared by `unmapAll` and individual keys removed by `unmap <key>`).
- Validate command names for `map` against `data.commands` and `data.alias_to_command`; validate `shortcut` targets against `userCustomized1`..`userCustomized32` plus known command names (`createTab`, `openCopiedUrlInCurrentTab`, etc.). Use `difflib.get_close_matches` for typo suggestions.
- Validate `runKey`: require at least one of `keys`, `expect`, `$then`, `$else` in options; extract `<v-...>` tokens referenced inside `keys` / `$then` / `$else` values and warn if none are defined by a `map` in the same config; warn if `env=...` references an `env` name not declared in the config.
- Check duplicate custom mappings, prefix shadowing (token-tuple prefix comparison among custom mappings and against remaining active defaults), and `mapKey` self-maps/cycles per mode scope.
- Compute `ok = (error_count == 0) and (not strict or warning_count == 0)`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests.test_validator -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/vimium-c/scripts/vclib/validator.py tests/test_validator.py
git commit -m "feat: add semantic and key-conflict validator"
```

---

### Task 4: Exclusion Rule Parser & URL Match Simulator (`exclusion.py`)

**Files:**
- Create: `skills/vimium-c/scripts/vclib/exclusion.py`
- Test: `tests/test_exclusion.py`

**Interfaces:**
- Consumes: none.
- Produces in `vclib.exclusion`:
  - `@dataclass(frozen=True) class ExclusionRule(pattern: str, pass_keys: str, index: int = 0)`
  - `@dataclass(frozen=True) class ExclusionWarning(rule_index: int, code: str, message: str)`
  - `@dataclass(frozen=True) class ExclusionMatch(url: str, matched: bool, matched_rules: tuple[ExclusionRule, ...], mode: str, effective_pass_keys: tuple[str, ...], warnings: tuple[ExclusionWarning, ...])` (`mode` in `{"none", "disable_all", "pass_keys", "allow_only"}`)
  - `parse_exclusion_rules_text(text: str) -> list[ExclusionRule]`
  - `validate_exclusion_rules(rules: list[ExclusionRule]) -> list[ExclusionWarning]`
  - `evaluate_exclusion(rules: list[ExclusionRule], url: str) -> ExclusionMatch`

- [ ] **Step 1: Write failing tests in `tests/test_exclusion.py`**

Include tests verifying:
- `test_prefix_rule_with_colon`: `:https://mail.google.com/` matches `https://mail.google.com/mail/u/0/` and does NOT match `https://example.com/?next=https://mail.google.com/`.
- `test_regex_rule_with_caret`: `^https?://(www\.)?github\.com/.*` matches `https://github.com/gdh1995/vimium-c`.
- `test_plain_substring_rule`: `docs.google.com` matches `https://docs.google.com/document/d/1`.
- `test_pass_keys_modes`: empty `pass_keys=""` -> `mode="disable_all"`; `pass_keys="j k f"` -> `mode="pass_keys"`, `effective_pass_keys=("j", "k", "f")`; `pass_keys="^ f j"` -> `mode="allow_only"`, `effective_pass_keys=("f", "j")`.
- `test_multi_rule_precedence`: if two rules match and one has empty `pass_keys`, `mode` resolves to `"disable_all"`; if two `pass_keys` rules match (`"j k"` and `"k f"`), effective keys merge to `("j", "k", "f")`.
- `test_js_specific_regex_warning`: pattern `^https://example\.com/\p{L}+` does not crash and records a `JS_REGEX_UNSUPPORTED` warning; invalid regex `^https://[unclosed` records `INVALID_REGEX`.
- `test_parse_exclusion_rules_text`: parses JSON array or line-based `<pattern> [passKeys]` files.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_exclusion -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `skills/vimium-c/scripts/vclib/exclusion.py`**

Implement Vimium C rule semantics:
- `pattern.startswith("^")`: compile with `re.compile` (first detecting JS Unicode property escapes `\p{...}` / `\P{...}` and emitting `JS_REGEX_UNSUPPORTED` warning; catching `re.error` as `INVALID_REGEX`).
- `pattern.startswith(":")`: `url.startswith(pattern[1:])`.
- Otherwise: `pattern in url` (also warn in `validate_exclusion_rules` if a plain pattern looks like a regex metacharacter pattern e.g. `https?://` missing leading `^`).
- Multi-rule combination: any matched rule with empty `pass_keys.strip()` yields `disable_all`; else if all matched are `pass_keys` union tokens preserving order; if `allow_only` (`^...`), keep allow-list tokens (intersecting if multiple `allow_only`, subtracting any passed-through keys if mixed).

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests.test_exclusion -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/vimium-c/scripts/vclib/exclusion.py tests/test_exclusion.py
git commit -m "feat: add Vimium C exclusion rule parser and URL matcher"
```

---

### Task 5: `vimium_c-*.json` Inspector & Non-Destructive Patcher (`json_ops.py`)

**Files:**
- Create: `skills/vimium-c/scripts/vclib/json_ops.py`
- Create: `tests/fixtures/sample_vimium_c.json`
- Test: `tests/test_json_ops.py`

**Interfaces:**
- Consumes: `DataStore` (`vclib.data_loader`), `Diagnostic`, `validate_key_mappings` (`vclib.validator`), `ExclusionRule`, `validate_exclusion_rules` (`vclib.exclusion`).
- Produces in `vclib.json_ops`:
  - `@dataclass(frozen=True) class JsonAuditReport(path: str, metadata: dict[str, object], section_counts: dict[str, int], diagnostics: tuple[Diagnostic, ...], ok: bool)`
  - `@dataclass(frozen=True) class PatchRequest(set_key_mappings: str | None = None, append_key_mappings: str | None = None, add_exclusions: tuple[tuple[str, str], ...] = (), remove_exclusions: tuple[str, ...] = (), set_options: tuple[tuple[str, object], ...] = (), output_path: Path | None = None, in_place: bool = False, dry_run: bool = False, force: bool = False)`
  - `@dataclass(frozen=True) class PatchResult(applied: bool, written_path: str | None, backup_path: str | None, diff: str, diagnostics: tuple[Diagnostic, ...], ok: bool)`
  - `inspect_vimium_json(path: Path, data: DataStore) -> JsonAuditReport`
  - `patch_vimium_json(path: Path, req: PatchRequest, data: DataStore) -> PatchResult`

- [ ] **Step 1: Create `tests/fixtures/sample_vimium_c.json` and failing tests in `tests/test_json_ops.py`**

Include realistic `sample_vimium_c.json` (`name: "Vimium C"`, `@time`, `keyMappings`, `exclusionRules`, `searchEngines`, `userDefinedCss`, plus an extra unknown metadata field `environment`).
Tests in `tests/test_json_ops.py`:
- `test_inspect_valid_json`: returns `ok=True`, reports metadata and counts.
- `test_inspect_detects_broken_sections`: flags invalid `keyMappings` command, duplicate `searchEngines` keyword, unbalanced `userDefinedCss` braces, and unknown top-level setting key.
- `test_bom_and_unknown_metadata_preserved`: writes a UTF-8 BOM JSON with unknown field `customField: 123`, runs `patch_vimium_json` with `--output`, verifies output loads cleanly and preserves `customField: 123` and original key order.
- `test_dry_run_default_non_destructive`: calling `patch_vimium_json` without `output_path` or `in_place` returns non-empty unified `diff`, `applied=False`, and leaves source file untouched.
- `test_refuses_write_on_keymapping_error`: appending `map x nonExistentCmd` refuses to write (`applied=False`, `ok=False`) unless `force=True`.
- `test_in_place_creates_backup`: `in_place=True` updates target file and creates `<file>.bak` containing original contents.
- `test_in_place_does_not_clobber_existing_bak`: pre-creating `<file>.bak` with `"ORIGINAL"` and running `in_place=True` preserves `"ORIGINAL"` in `<file>.bak` and creates a second unique backup (`<file>.bak.1` or timestamped).

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_json_ops -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `skills/vimium-c/scripts/vclib/json_ops.py`**

Key behaviors:
- Read JSON with `encoding="utf-8-sig"`; raise `ValueError` if root is not a JSON `dict`.
- Ignore standard export metadata keys `{"name", "@time", "time", "environment", "vimiumExtensionInjector"}` when checking unknown top-level keys against `data.options`.
- Inspect `searchEngines`: parse non-empty non-comment lines `keyword: url`, warn on missing `:`, duplicate keyword, or missing `%s`/`$s`/`$S` placeholder on non-`vimium://` / non-simple URLs where expected.
- Inspect `userDefinedCss`: check `{` vs `}` balance outside `/* ... */` comments and quoted strings.
- On `patch_vimium_json`: clone dict preserving order, apply edits, run `validate_key_mappings` on resulting `keyMappings`, compute `difflib.unified_diff` of `json.dumps(..., ensure_ascii=False, indent=2) + "\n"`, refuse write if errors and `not req.force`. For `in_place`, allocate non-clobbering backup path (`<path>.bak`, else `<path>.bak.1`, `<path>.bak.2`, ...), copy original bytes to backup, write temp file in same directory, then `os.replace`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests.test_json_ops -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/vimium-c/scripts/vclib/json_ops.py tests/fixtures/sample_vimium_c.json tests/test_json_ops.py
git commit -m "feat: add vimium_c JSON inspector and non-destructive patcher"
```

---

### Task 6: Bilingual Search Engine & Safe Wiki Reader (`search.py`)

**Files:**
- Create: `skills/vimium-c/scripts/vclib/search.py`
- Test: `tests/test_search.py`

**Interfaces:**
- Consumes: `DataStore`, `CommandInfo` (`vclib.data_loader`).
- Produces in `vclib.search`:
  - `@dataclass(frozen=True) class SearchHit(kind: str, title: str, score: float, summary: str, location: str)` (`kind` in `{"command", "option", "wiki"}`)
  - `@dataclass(frozen=True) class CommandLookupResult(command: CommandInfo, matched_via: str, related_wiki: tuple[SearchHit, ...])`
  - `tokenize_bilingual(text: str) -> list[str]`
  - `search_knowledge(query: str, data: DataStore, scope: str = "all", limit: int = 10) -> list[SearchHit]`
  - `lookup_command(name_or_key: str, data: DataStore) -> CommandLookupResult | None`
  - `read_wiki_slice(data: DataStore, page: str, section: str | None = None, lines: tuple[int, int] | None = None) -> str`

- [ ] **Step 1: Write failing tests in `tests/test_search.py`**

Include tests verifying:
- `test_bilingual_chinese_and_english_search`: querying `"关闭标签"` hits `removeTab`; querying `"LinkHints"` hits `LinkHints.activate`; `scope="wiki"` returns only `wiki` hits.
- `test_lookup_command_by_name_and_default_key`: `lookup_command("f", ds)` returns `LinkHints.activate` (`matched_via="default_key"`); `lookup_command("removeTab", ds)` returns `removeTab` (`matched_via="name"`).
- `test_read_wiki_slice_by_section_and_lines`: reads `Home` (with or without `.md`), slices by heading or `lines=(1, 3)`.
- `test_wiki_path_traversal_rejected`: `read_wiki_slice(ds, "../../etc/passwd")` and `read_wiki_slice(ds, "/etc/passwd")` raise `ValueError`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_search -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `skills/vimium-c/scripts/vclib/search.py`**

- `tokenize_bilingual`: lowercase ASCII words/identifiers (splitting camelCase/dots too so `LinkHints.activate` indexes `linkhints`, `link`, `hints`, `activate`) plus CJK individual characters and 2-char bigrams for accurate Chinese matching with zero dependencies.
- `search_knowledge`: score exact name/key boost + token overlap across `commands`, `options`, and `wiki_sections`, filtered by `scope` and sliced to `limit`.
- `read_wiki_slice`: resolve `wiki_dir = (data.data_dir / "wiki").resolve()`, append `.md` if missing, ensure `target.resolve().is_relative_to(wiki_dir)` (else raise `ValueError`), support `--section` heading match (case-insensitive substring on `#` headings) and 1-based inclusive `(start, end)` line slicing.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests.test_search -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/vimium-c/scripts/vclib/search.py tests/test_search.py
git commit -m "feat: add bilingual offline search and safe wiki reader"
```

---

### Task 7: Unified CLI (`vimium_cli.py`) & Installer (`tools/install.py`)

**Files:**
- Create: `skills/vimium-c/scripts/vimium_cli.py`
- Create: `tools/install.py`
- Test: `tests/test_cli.py`
- Test: `tests/test_install.py`

**Interfaces:**
- Consumes: `vclib.{data_loader, validator, exclusion, json_ops, search}`.
- Produces:
  - Executable CLI `skills/vimium-c/scripts/vimium_cli.py` with global flags `[--format text|json] [--data-dir <path>]` and subcommands:
    - `search <query> [--scope all|commands|options|wiki] [--limit N]`
    - `command <name_or_key>`
    - `wiki <page> [--section <heading>] [--lines START:END]`
    - `validate (--text <str> | --file <path> | --stdin) [--strict]`
    - `test-exclusion (--rules-file <path> | --json <path> | --pattern <pat> [--pass-keys <keys>]) --url <url>`
    - `inspect-json <path>`
    - `patch-json <path> [--set-key-mappings-file <path>] [--append-key-mappings <str>] [--add-exclusion <pat> [--pass-keys <keys>]] [--remove-exclusion <pat>] [--set-option KEY=JSON] [--output <path> | --in-place] [--dry-run] [--force]`
  - Executable installer `tools/install.py` with `--target antigravity|claude|agents|all`, `--dest <dir>`, `--copy`, `--force`, `--uninstall`.

- [ ] **Step 1: Write failing tests in `tests/test_cli.py` and `tests/test_install.py`**

`tests/test_cli.py` runs `subprocess.run([sys.executable, str(CLI_PATH), "--data-dir", str(SAMPLE_DATA), ...])` to test:
- `search` (`text` and `json`, exit 0)
- `command f` (exit 0) and `command NonExistent` (exit 1)
- `wiki Home` (exit 0) and `wiki ../../etc/passwd` (exit 1)
- `validate --text "map x removeTab"` (exit 0) vs `validate --text "map x badCmd"` (exit 1) and `--stdin`
- `test-exclusion --pattern ":https://example.com/" --pass-keys "j k" --url "https://example.com/a"` (exit 0, JSON `mode == "pass_keys"`)
- `inspect-json` and `patch-json --dry-run` (exit 0, JSON contains `diff`)
- missing `--data-dir /nonexistent` returns exit code `2`.

`tests/test_install.py` tests `tools/install.py` using a temp `--dest` directory:
- symlink install creates symlink pointing to `skills/vimium-c`
- `--copy` copies self-contained directory
- refuses to overwrite existing non-symlink directory without `--force` (exit 1), succeeds with `--force`
- `--uninstall` removes installed symlink/dir cleanly.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m unittest tests.test_cli tests.test_install -v`
Expected: FAIL (scripts do not exist yet).

- [ ] **Step 3: Implement `skills/vimium-c/scripts/vimium_cli.py` and `tools/install.py`**

- Make both scripts executable (`chmod +x`, `#!/usr/bin/env python3`).
- In `vimium_cli.py`, add `Path(__file__).resolve().parent` to `sys.path` so `import vclib` works from any CWD and any install location. Support `--format` both before and after the subcommand for ergonomic agent usage. Map `DataLoadError`/unexpected errors to exit code `2`, validation/input failures to `1`, success to `0`.
- In `tools/install.py`, map targets: `antigravity` -> `~/.gemini/skills/vimium-c`, `claude` -> `~/.claude/skills/vimium-c`, `agents` -> `~/.agents/skills/vimium-c`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m unittest tests.test_cli tests.test_install -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add skills/vimium-c/scripts/vimium_cli.py tools/install.py tests/test_cli.py tests/test_install.py
git commit -m "feat: add unified vimium_cli and multi-agent skill installer"
```

---

### Task 8: Dual-Source Upstream Sync, Live Snapshot, `SKILL.md`, `references/`, & `README.md`

**Files:**
- Create: `tools/sync_upstream.py`
- Create: `tests/fixtures/mock_upstream/...` (minimal mock `wiki/` + mock `repo/` files mirroring real Vimium C structure)
- Test: `tests/test_sync_extractors.py`
- Generate: `skills/vimium-c/data/{metadata,commands,options,wiki_index}.json` and `skills/vimium-c/data/wiki/*.md` (from live `gdh1995/vimium-c` & `gdh1995/vimium-c.wiki`)
- Create: `skills/vimium-c/SKILL.md`
- Create: `skills/vimium-c/references/key-mappings-syntax.md`
- Create: `skills/vimium-c/references/runkey-and-recipes.md`
- Create: `skills/vimium-c/references/config-modules.md`
- Create: `README.md`

**Interfaces:**
- Consumes: `DataStore` schema (Task 1), `tokenize_bilingual` (Task 6), `vimium_cli.py` (Task 7).
- Produces:
  - `tools/sync_upstream.py` with `--local-wiki <dir>`, `--local-repo <dir>`, `--output-dir <dir>` (default `skills/vimium-c/data`), `--min-commands <int>` (default `50`), `--min-wiki <int>` (default `10`), `--min-options <int>` (default `20`).
  - Pre-bundled live snapshot in `skills/vimium-c/data/`.
  - Production `SKILL.md`, `references/*.md`, and `README.md`.

- [ ] **Step 1: Inspect live upstream Vimium C repo & wiki structure (shallow clone to `/tmp`)**

Run a one-off shallow clone of `https://github.com/gdh1995/vimium-c.wiki.git` and sparse shallow clone of `https://github.com/gdh1995/vimium-c.git` into a temp directory to inspect exact file paths and syntax of command registries, default key mappings, option defaults, and `i18n/` JSON files. (Clean up temp dir afterwards.)

- [ ] **Step 2: Write mock upstream fixtures and failing tests in `tests/test_sync_extractors.py`**

Mirror the real upstream file formats discovered in Step 1 inside `tests/fixtures/mock_upstream/{repo,wiki}`. Write tests verifying:
- `test_sync_from_local_fixtures`: runs `sync_upstream.py --local-wiki ... --local-repo ... --output-dir <tmp> --min-commands 2 --min-wiki 1 --min-options 2`, then loads `<tmp>` with `load_data(<tmp>)` and asserts extracted commands, default mappings, bilingual descriptions, options, and wiki sections match expectations.
- `test_sync_threshold_failure_preserves_existing_data`: pre-populates `<tmp>/metadata.json` with sentinel content, runs `sync_upstream.py` with `--min-commands 999`, asserts non-zero exit code and that `<tmp>/metadata.json` is untouched.

- [ ] **Step 3: Run test to verify it fails**

Run: `python3 -m unittest tests.test_sync_extractors -v`
Expected: FAIL (`sync_upstream.py` not yet implemented).

- [ ] **Step 4: Implement `tools/sync_upstream.py` and run tests**

Implement cloning (`git clone --depth 1` for wiki; `--depth 1 --filter=blob:none --sparse` for main repo), extractors for commands, aliases, default key mappings, options, `zh`/`en` i18n descriptions, and heading-chunked `wiki_index.json`, plus staging-dir threshold verification and atomic swap.

Run: `python3 -m unittest tests.test_sync_extractors -v`
Expected: PASS.

- [ ] **Step 5: Run live `tools/sync_upstream.py` to generate real `skills/vimium-c/data/` snapshot**

Run: `python3 tools/sync_upstream.py`
Expected: Exit 0; `skills/vimium-c/data/metadata.json` populated with real upstream SHAs and counts (`commands >= 50`, `wiki_pages >= 10`, `options >= 20`).

- [ ] **Step 6: Author `skills/vimium-c/SKILL.md`, `skills/vimium-c/references/*.md`, and `README.md`**

- `SKILL.md`: bilingual trigger description, anti-hallucination 3-step SOP (lookup -> generate -> validate via `vimium_cli.py`), non-destructive JSON patch rule, quick CLI command table using relative paths from the skill directory.
- `references/key-mappings-syntax.md`, `references/runkey-and-recipes.md`, `references/config-modules.md`: concise high-signal guides grounded in the freshly synced Wiki & commands data (~100-180 lines each).
- `README.md`: overview, install instructions (`tools/install.py`), CLI examples, upstream sync instructions, testing command.

- [ ] **Step 7: Run full test suite & live snapshot smoke checks**

Run:
```bash
python3 -m unittest discover -s tests -v
python3 skills/vimium-c/scripts/vimium_cli.py search "关闭标签页"
python3 skills/vimium-c/scripts/vimium_cli.py command f
python3 skills/vimium-c/scripts/vimium_cli.py validate --text "map x removeTab"
python3 skills/vimium-c/scripts/vimium_cli.py validate --format json --text "map x badCommandName"
```
Expected: All unit tests PASS; live CLI smoke commands succeed with real synced data (and `badCommandName` exits `1` with JSON diagnostics + suggestion).

- [ ] **Step 8: Commit**

```bash
git add tools/sync_upstream.py tests/ skills/vimium-c/ README.md
git commit -m "feat: add upstream sync, live snapshot, SKILL.md, references, and README"
```
