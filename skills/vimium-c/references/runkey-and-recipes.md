# Vimium C `runKey` & Common Recipes

For full edge-case documentation, query the bundled wiki pages:
- `Auto-run-a-tree-of-commands`
- `Map-a-key-to-different-commands-on-different-websites`
- `Trigger-commands-in-an-input-box`
- `Use-in-another-keyboard-layout`

## 1. `runKey` Command Trees & `$then` / `$else`

`runKey` runs a key sequence, conditional branch, or command tree:

- **List (sequence)**: `a+b` runs `a`, then `b` if `a` succeeded.
- **Branching**: `cond?thenBranch:elseBranch` (either `?` or `:` may be omitted).
- **Count forwarding**: `%c` / `$c` multiplies by the user's typed count prefix.
- **Inline options**: `#key=val&key2=val2` attached to a node (URL-decoded); shared options use `o.key="val"` or `options={...}`.
- **Shorthand**: `run <key> <expr>` is equivalent to `map <key> runKey keys="<expr>"`.

### Example: Focus input, or scroll to top & retry if none visible
```vim
map W scrollToTop
map i runKey keys="focusInput?:(mainFrame:W+150wait)%cfocusInput" \
  o.keep o.select="all-line" o.reachable
```

### Example: Chain a second command via `$then` / `$else`
```vim
map <v-copy> copyCurrentUrl
map ,c LinkHints.activateCopyLinkUrl $else="<v-copy>"
```

## 2. Per-Website Conditional Key Bindings (`env` + `expect`)

Declare website/element matchers with `env`, then branch inside `runKey` via `expect=`:

```vim
env gh host="github.com"
env yt host="www.youtube.com"
map <v-gh-top> scrollToTop
map <v-yt-fs> LinkHints.click direct="element" clickable=".ytp-fullscreen-button"
map ,a runKey expect={"gh":"<v-gh-top>","yt":"<v-yt-fs>"} keys="scrollDown"
```

## 3. Triggering Commands Inside Input Boxes (`:i`)

Use the `:i` suffix on modifier chords so Vimium C handles them while a text field is focused:

```vim
# Scroll page while cursor stays in an input box
map <c-e:i> scrollDown
map <c-y:i> scrollUp

# Exit input focus with Ctrl+[ or custom chord
map <c-]:i> switchFocus
```

## 4. Chinese IME / Non-English Keyboard Layouts (`mapKey`)

- **Option setting first**: In Vimium C Options → *Keyboard layout*, enabling **Ignore keyboard layout** (or *Ignore if not in ASCII*) solves most Chinese/non-Latin IME issues automatically without writing many `mapKey` lines.
- **Targeted punctuation mapping** via `mapKey` (inside Vimium C only):

```vim
mapKey 。 .
mapKey ， ,
mapKey ？ ?
mapKey ； ;
mapKey ： :
mapKey 【 [
mapKey 】 ]
```

- **Vomnibar-only key remapping** (`:o` suffix):

```vim
mapKey <c-j:o> <down>
mapKey <c-k:o> <up>
```

## 5. Useful LinkHints Shortcuts

```vim
# Open links continuously in background tabs
map F LinkHints.activateOpenInNewTab
map <a-f> LinkHints.activateWithQueue

# Copy link URL / link text
map yf LinkHints.activateCopyLinkUrl
map yt LinkHints.activateCopyLinkText
```
