---
name: vimium-c
description: >-
  Vimium C configuration generator, explainer, validator, and troubleshooting assistant backed by an offline
  dual-source knowledge snapshot (gdh1995/vimium-c.wiki + Vimium C source commands/options/i18n) and a
  zero-dependency Python CLI suite. Use whenever the user asks about Vimium C key mappings (map, mapKey,
  run, unmap, unmapAll, shortcut, env, runKey command trees), Vomnibar/search engines, exclusion rules,
  vimium:// URLs, custom CSS, Chinese IME keyboard layouts, or auditing/editing exported vimium_c-*.json files.
---

# Vimium C Configuration & Troubleshooting Assistant

This skill gives you an offline, authoritative knowledge base and deterministic CLI tools for **Vimium C** (`gdh1995/vimium-c`).

All paths below are relative to this skill's directory (the folder containing this `SKILL.md`).

## Mandatory Anti-Hallucination Workflow

Follow these three steps whenever you answer a Vimium C question or generate/edit configuration:

1. **Look up before writing (never guess command names or options)**
   - Run `python3 scripts/vimium_cli.py search "<query>"` (supports Chinese and English) or `python3 scripts/vimium_cli.py command "<name-or-key>"`.
   - For deep topics, read targeted slices with `python3 scripts/vimium_cli.py wiki <page> --section "<heading>"` or read the concise cheat sheets in `references/`:
     - `references/key-mappings-syntax.md` — directives, key notation, modifiers, mode suffixes, comments
     - `references/runkey-and-recipes.md` — `runKey` command trees, `$then`/`$else`, per-site rules, IME/layout `mapKey`, input-box triggers
     - `references/config-modules.md` — exclusion rules, search engines, Vomnibar, `vimium://` URLs, custom CSS, `vimium_c-*.json`
2. **Validate deterministically before delivering**
   - Every generated or edited `keyMappings` block MUST be validated via:
     `python3 scripts/vimium_cli.py validate --text "..."` (or `--file` / `--stdin`).
   - Fix all `error` diagnostics before replying. If intentional `warning`s remain (such as `OVERRIDES_DEFAULT`), explain them explicitly to the user or add `unmap <key>` beforehand when appropriate.
   - For exclusion rules, verify against at least one concrete URL using `test-exclusion`.
   - For exported `vimium_c-*.json` backups, run `inspect-json` first.
3. **Keep JSON edits non-destructive by default**
   - When modifying a user's `vimium_c-*.json`, default to previewing the diff (`patch-json ... --dry-run`) or writing a new file (`--output vimium_c-patched.json`).
   - Only pass `--in-place` (which automatically creates a non-clobbering `.bak` backup) if the user explicitly asks to overwrite their existing file.

## CLI Quick Reference

All subcommands accept `--format text|json` (default `text`). Exit codes: `0` = ok, `1` = validation error / invalid input / not found, `2` = data/IO error.

| Task | Command |
| :--- | :--- |
| Bilingual search (commands, options, wiki) | `python3 scripts/vimium_cli.py search "关闭标签页" --scope all --limit 8` |
| Look up exact command or default key | `python3 scripts/vimium_cli.py command f` / `command LinkHints.activate` |
| Read a wiki page or section | `python3 scripts/vimium_cli.py wiki Auto-run-a-tree-of-commands --section "Tree"` |
| Validate `keyMappings` | `python3 scripts/vimium_cli.py validate --stdin` (add `--strict` to fail on warnings) |
| Simulate exclusion rule against a URL | `python3 scripts/vimium_cli.py test-exclusion --pattern ":https://mail.google.com/" --pass-keys "j k" --url "https://mail.google.com/mail/"` |
| Audit an exported `vimium_c-*.json` | `python3 scripts/vimium_cli.py inspect-json /path/to/vimium_c.json` |
| Preview or write JSON config patch | `python3 scripts/vimium_cli.py patch-json /path/to/vimium_c.json --append-key-mappings "map ,x removeTab" --dry-run` |

## Response Format Guidelines

- Clearly label which Vimium C Options section each snippet belongs to (e.g., **Custom key mappings**, **Excluded URLs and keys**, **Custom search engines**, **Custom CSS**).
- Keep configuration snippets copy-paste ready and concise; include brief comments for non-obvious options (`$then`, `expect`, `:i`, `mapKey` modes).
- Remind users when relevant that `mapKey` and Vimium C key mappings only take effect inside Vimium C (not native browser shortcuts or webpage JS).
