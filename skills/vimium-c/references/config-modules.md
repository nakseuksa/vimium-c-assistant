# Vimium C Configuration Modules Reference

Covers **Excluded URLs and keys**, **Custom search engines & Vomnibar**, **`vimium://` inner URLs**, **Custom CSS**, and **exported `vimium_c-*.json` files**.

## 1. Excluded URLs and Keys (`exclusionRules`)

Each rule has `{ "pattern": "...", "passKeys": "..." }`. Test any rule set with `vimium_cli.py test-exclusion`.

### Pattern prefixes
- `:https://mail.google.com/` — **Prefix match** (`url.startsWith(...)`), fastest and recommended for sites.
- `^https?://(www\.)?example\.com/.*` — **Regular expression** (must start with `^`).
- `docs.google.com` — **Plain substring match** (no `:` or `^`). Avoid putting regex metacharacters without a leading `^`.

### `passKeys` modes
- Empty `""` — **Disable all** Vimium C keys on matching URLs.
- Space-separated keys (e.g. `j k / <c-f>`) — **Pass-through list**: listed keys go to the webpage; all other Vimium C shortcuts remain active.
- Leading caret (e.g. `^ f j k`) — **Allow-list**: *only* listed keys are handled by Vimium C; all other keys pass through to the webpage.

## 2. Custom Search Engines & Vomnibar (`searchEngines`, `vomnibarOptions`)

See wiki pages `Search-engine-rules` and `How-to-...-on-Vomnibar`.

- Format: `keyword|alias: https://example.com/search?q=%s Display Name`
- Placeholders: `%s` / `$s` (URL-encoded query), `$S` (raw query).
- Optional `blank=https://example.com/` opens the homepage when the query is empty.
- Vomnibar prefix filters: `:b` (bookmarks), `:h` (history), `:t` (open tabs), `:o` (omnibox/mixed).
- `vomnibarOptions.styles` supports flags such as `dark`, `mono-url`, `time`, `icase`.

## 3. Built-in `vimium://` Pseudo-URLs

See wiki page `Vimium-inner-URLs`:
- `vimium://math <expr>` — inline calculator (used by default `v.m` / `math` search engine).
- `vimium://copy <text>` — copy text to clipboard.
- `vimium://sed/<pattern>` — regex text substitution pipeline.
- `vimium://status/toggle-disabled` — toggle Vimium C enabled/disabled on the current page.
- `vimium://options` / `vimium://show` — internal pages.

## 4. Custom CSS (`userDefinedCss`)

See wiki page `Style-the-UI-of-Vimium-C-using-custom-CSS`.
- Targets Shadow DOM sections (`/* #ui */`, `/* #omni */`, `/* #find */`).
- Key selectors: `.HUD`, `.LH` (link hints), `.D` (dark mode), `#bar` / `#list` (Vomnibar).
- Always keep `{` and `}` balanced; `inspect-json` checks for unbalanced braces automatically.

## 5. Auditing & Patching `vimium_c-*.json`

Exported backups from Vimium C Options contain metadata (`name`, `@time`, `environment`) alongside modified settings (`keyMappings`, `exclusionRules`, `searchEngines`, `userDefinedCss`, etc.).

1. Always audit first: `python3 scripts/vimium_cli.py inspect-json <file>`
2. Preview changes non-destructively: `python3 scripts/vimium_cli.py patch-json <file> ... --dry-run`
3. Write to a new file (`--output patched.json`) or only overwrite when explicitly requested (`--in-place`, which preserves a `.bak` backup).
