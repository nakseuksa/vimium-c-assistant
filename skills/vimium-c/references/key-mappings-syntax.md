# Vimium C Key Mappings Syntax Reference

This cheat sheet covers the **Custom key mappings** box in Vimium C Options. Always verify command names with `vimium_cli.py command` and validate snippets with `vimium_cli.py validate`.

## Directives

| Directive | Syntax | Purpose |
| :--- | :--- | :--- |
| `map` / `map!` | `map <key> <command> [opt=val ...]` | Bind a key sequence to a Vimium C command (`map!` allows overwriting/special handling) |
| `run` / `run!` | `run <key> <target> [opt=val ...]` | Shorthand for `map <key> runKey keys="<target>"` (since v1.93) |
| `mapKey` / `mapkey` | `mapKey <fromKey> <toKey>` | Translate one key into another **inside Vimium C** before command matching |
| `unmap` / `unmap!` | `unmap <key>` | Remove a default or previously defined key binding |
| `unmapAll` / `unmapall` | `unmapAll` | Clear all built-in default bindings (and earlier `mapKey` rules) before defining custom ones |
| `shortcut` | `shortcut <name> [opt=val ...]` | Configure browser-level global shortcuts (`userCustomized1`..`userCustomized32`, `createTab`, etc.) |
| `env` | `env <name> host="..." element="..."` | Declare a reusable environment matcher for `runKey` `expect=` conditions |
| `command` | `command <alias> <command> [opt=val]` | Define a named command preset |

## Comments & Line Continuations

- Full-line comments start with `#` or `"` (after optional leading spaces).
- Inline comments start with `#` preceded by whitespace (outside quoted option values).
- End a line with a single backslash `\` to continue options onto the next line:

```vim
map Ff LinkHints.activateHover \
  toggle={".video-area":"controls-show"}
```

## Key Notation & Modifiers

- Single characters: `j`, `J`, `/`, `?`, `gg`, `[[`, `]]`. Case is significant (`x` != `X`).
- Modifier keys use **single lowercase letters** inside `<...>`:
  - `c` = Ctrl, `a` = Alt/Option, `m` = Meta/Cmd/Win, `s` = Shift
  - Combine with hyphens: `<c-e>`, `<a-s-f>`, `<c-m-k>`. (Do **not** write `<ctrl-e>` or `<alt-f>`.)
- Special keys: `<enter>`, `<cr>`, `<esc>`, `<space>`, `<tab>`, `<backspace>`, `<delete>`, `<up>`, `<down>`, `<left>`, `<right>`, `<home>`, `<end>`, `<pageup>`, `<pagedown>`, `<insert>`, `<f1>`..`<f12>`, `<left-mouse>`, `<right-mouse>`.
- Virtual keys: `<v-anyName>` (never triggered directly by typing; invoked from `runKey`, `run`, `$then`, `$else`, or per-mode `mapKey`).

## Mode Suffixes

- In `map` / `run`: `:i` triggers a command even while focused inside an input box (e.g., `map <c-e:i> scrollDown`).
- In `mapKey`: per-mode suffixes restrict translation to one mode:
  - `:i` Insert mode
  - `:l` LinkHints mode
  - `:f` Find mode
  - `:v` Visual mode
  - `:m` Marks mode
  - `:o` Vomnibar (Omnibar)
  - `:n` Normal mode (no prefix key pressed)
  - `:e` Normal mode after a prefix key has been pressed
  - `:s` On `vimium://show` only

## Common Pitfalls

- **Prefix shadowing**: Mapping `g` when `gg`, `gi`, `gt` are still bound shadows all `g*` bindings. Either use a dedicated leader (like `,g`) or explicitly `unmap` / `unmapAll`.
- **Command options with spaces**: Wrap values in double quotes, e.g. `openUrl url="https://example.com/#top"`.
- **Order matters**: Put `unmapAll` or `unmap <key>` *before* your custom `map` lines.
