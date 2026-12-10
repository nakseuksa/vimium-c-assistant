#!/usr/bin/env python3
"""Dual-source upstream synchronizer for the vimium-c Agent Skill.

Fetches gdh1995/vimium-c.wiki and sparse-checks-out gdh1995/vimium-c to build
a structured, bilingual offline snapshot under skills/vimium-c/data/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_SCRIPTS = REPO_ROOT / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.search import tokenize_bilingual

UPSTREAM_WIKI_URL = "https://github.com/gdh1995/vimium-c.wiki.git"
UPSTREAM_REPO_URL = "https://github.com/gdh1995/vimium-c.git"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "skills" / "vimium-c" / "data"

DIRECTIVES = [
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
]

EXPLICIT_ALIAS_MAP = {
    "LinkHints.activateMode": "LinkHints.activate",
    "LinkHints.activateModeWithQueue": "LinkHints.activateWithQueue",
    "LinkHints.activateModeToUnhover": "LinkHints.activateLeave",
    "LinkHints.activateUnhover": "LinkHints.activateLeave",
    "Marks.activateCreateMode": "Marks.activateCreate",
    "Marks.activateGoto": "Marks.activate",
    "Marks.activateGotoMode": "Marks.activate",
    "Vomnibar.activateUrl": "Vomnibar.activateEditUrl",
    "Vomnibar.activateUrlInNewTab": "Vomnibar.activateEditUrlInNewTab",
    "Vomnibar.activateTabSelection": "Vomnibar.activateTabs",
    "clearCS": "clearContentSettings",
    "clearContentSetting": "clearContentSettings",
    "enableCSTemp": "enableContentSettingTemp",
    "toggleCS": "toggleContentSetting",
    "newTab": "createTab",
    "quickNext": "nextTab",
    "simBackspace": "simulateBackspace",
    "showHud": "showTip",
    "showHUD": "showTip",
}

OPTION_DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "allBrowserUrls": ("允许在所有浏览器内置页面尝试运行", "Allow running on browser-privileged URLs"),
    "autoDarkMode": ("自动跟随系统浅色/深色模式（2=自动，1=始终深色，0=浅色）", "Auto dark mode (2=auto, 1=dark, 0=light)"),
    "autoReduceMotion": ("自动跟随系统减少动画设置", "Auto follow prefers-reduced-motion"),
    "clipSub": ("复制或打开文本时的正则替换规则（sed）", "Regex substitution rules for copied/selected text"),
    "exclusionListenHash": ("排除规则是否监听 URL hash 变化", "Listen to URL hash changes for exclusion rules"),
    "exclusionOnlyFirstMatch": ("排除规则仅应用第一条匹配项", "Only apply the first matched exclusion rule"),
    "exclusionRules": ("按网址禁用或放行特定快捷键的例外规则", "Excluded URLs and pass-through keys"),
    "extAllowList": ("允许与 Vimium C 通信的扩展 ID 白名单", "Allowed extension IDs for messaging"),
    "filterLinkHints": ("在 LinkHints 模式下使用链接文字筛选", "Use link text to filter LinkHints"),
    "grabBackFocus": ("新打开或刷新网页时阻止输入框自动抢占焦点", "Prevent inputs from auto-focusing on page load"),
    "hideHud": ("隐藏右下角 HUD 状态提示框", "Hide the Heads Up Display (HUD)"),
    "ignoreReadonly": ("视为只读/非编辑区的 CSS 选择器列表", "CSS selectors treated as read-only inputs"),
    "keyLayout": ("键盘布局与修饰键处理标志位", "Keyboard layout & modifier handling flags"),
    "keyMappings": ("自定义快捷键映射规则（map/mapKey/unmap/runKey 等）", "Custom key mappings"),
    "keyboard": ("键盘连按延迟与重复间隔 [delay, interval] 毫秒", "Keyboard repeat [delay, interval] in ms"),
    "keyupTime": ("按键抬起判定超时（毫秒）", "Keyup timeout in milliseconds"),
    "linkHintCharacters": ("LinkHints 字母模式使用的标签字符集", "Characters used for LinkHints labels"),
    "linkHintNumbers": ("LinkHints 数字/筛选模式使用的数字字符集", "Number characters used for filtered LinkHints"),
    "localeEncoding": ("部分链接/搜索词编码使用的区域字符集", "Locale encoding for URLs/search"),
    "mouseReachable": ("检测 LinkHints 元素是否被遮挡", "Check if elements are reachable by mouse"),
    "newTabUrl": ("createTab 打开的新标签页默认网址", "Default URL for new tabs"),
    "nextPatterns": ("goNext 识别“下一页”的关键词列表", "Patterns for goNext command"),
    "notifyUpdate": ("扩展更新后显示通知", "Notify when Vimium C updates"),
    "omniBlockList": ("Vomnibar 搜索结果屏蔽规则", "Blocklist for Vomnibar suggestions"),
    "passEsc": ("按 Esc 时透传给网页的控件 CSS 选择器", "CSS selectors where Esc passes through"),
    "preferBrowserSearch": ("未指定搜索引擎时优先使用浏览器默认引擎", "Prefer browser default search engine"),
    "previousPatterns": ("goPrevious 识别“上一页”的关键词列表", "Patterns for goPrevious command"),
    "regexFindMode": ("页内查找默认启用正则表达式", "Use regular expressions by default in Find Mode"),
    "scrollStepSize": ("单次滚动的基础步长（像素）", "Scroll step size in pixels"),
    "searchEngines": ("自定义搜索引擎规则列表", "Custom search engine rules"),
    "searchUrl": ("默认搜索引擎网址模板", "Default search engine URL"),
    "showActionIcon": ("在浏览器工具栏显示动态状态图标", "Show dynamic status on toolbar icon"),
    "showAdvancedCommands": ("帮助弹窗默认显示高级命令", "Show advanced commands in help dialog"),
    "showInIncognito": ("在无痕窗口中显示或启用相关提示", "Show/sync settings in incognito"),
    "smoothScroll": ("启用内置平滑滚动算法", "Use smooth scrolling"),
    "titleIgnoreList": ("Vomnibar 忽略的网页标题模式", "Title patterns ignored in Vomnibar"),
    "userDefinedCss": ("自定义 HUD、LinkHints、Vomnibar 的界面 CSS", "Custom CSS for Vimium C UI"),
    "vimSync": ("启用浏览器账号配置同步", "Sync settings across browsers"),
    "vomnibarOptions": ("Vomnibar 尺寸、最大匹配数、样式等高级配置", "Vomnibar layout, maxMatches, and styles"),
    "vomnibarPage": ("自定义 Vomnibar 页面地址", "Custom Vomnibar page URL"),
    "waitForEnter": ("LinkHints 文字筛选模式是否需按回车确认", "Require Enter in filtered LinkHints"),
}


def _git(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        check=True,
    )
    return proc.stdout.strip()


def _git_head_sha(repo_dir: Path) -> str:
    if not (repo_dir / ".git").exists():
        return "local"
    try:
        return _git(["rev-parse", "HEAD"], cwd=repo_dir)
    except subprocess.CalledProcessError:
        return "local"


def _extract_balanced_brace_block(text: str, start_anchor: str) -> str:
    idx = text.find(start_anchor)
    if idx == -1:
        raise ValueError(f"Anchor not found: {start_anchor}")

    # Skip optional TypeScript type annotation (e.g. `: { ... } & SafeObject = {`)
    # by finding the top-level assignment `=` first.
    pos = idx + len(start_anchor)
    n = len(text)
    type_depth = 0
    eq_pos = -1
    while pos < n:
        ch = text[pos]
        if ch == "{":
            type_depth += 1
        elif ch == "}":
            type_depth = max(0, type_depth - 1)
        elif ch == "=" and type_depth == 0:
            eq_pos = pos
            break
        pos += 1
    if eq_pos == -1:
        raise ValueError(f"Assignment '=' not found after: {start_anchor}")

    brace_start = text.find("{", eq_pos + 1)
    if brace_start == -1:
        raise ValueError(f"Opening '{{' not found after: {start_anchor}")

    depth = 0
    in_quote: str | None = None
    in_line_comment = False
    in_block_comment = False
    escaped = False
    i = brace_start
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in ('"', "'", "`"):
            in_quote = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[brace_start + 1 : i]
        i += 1
    raise ValueError(f"Unclosed brace block after: {start_anchor}")


def extract_default_mappings(key_mappings_ts: str) -> dict[str, str]:
    start = key_mappings_ts.find("const defaultKeyMappings_")
    if start == -1:
        return {}
    end = key_mappings_ts.find("export const availableCommands_", start)
    block = key_mappings_ts[start : end if end != -1 else len(key_mappings_ts)]
    mappings: dict[str, str] = {}
    for m in re.finditer(r'"([^"]+)"\s*\+\s*AsC_\("([^"]+)"\)', block):
        key = m.group(1).strip()
        cmd = m.group(2).strip()
        if key and cmd:
            mappings[key] = cmd
    return mappings


def extract_available_commands(key_mappings_ts: str) -> list[str]:
    block = _extract_balanced_brace_block(key_mappings_ts, "export const availableCommands_")
    names: list[str] = []
    seen: set[str] = set()
    # Match top-level keys of the form `"Foo.bar": [` or `fooBar: [`
    for m in re.finditer(r'(?m)^\s*(?:"([^"]+)"|([A-Za-z_][A-Za-z0-9_]*))\s*:\s*\[', block):
        name = m.group(1) or m.group(2)
        if not name or name == "__proto__" or name in seen:
            continue
        seen.add(name)
        names.append(name)
    return names


def extract_command_categories(help_dialog_ts: str) -> dict[str, str]:
    if "const commandGroups_" not in help_dialog_ts:
        return {}
    block = _extract_balanced_brace_block(help_dialog_ts, "const commandGroups_")
    categories: dict[str, str] = {}
    current_group = "misc"
    for line in block.splitlines():
        gm = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*\[", line)
        if gm:
            current_group = gm.group(1)
        for qm in re.finditer(r'"([^"]+)"', line):
            val = qm.group(1)
            if not val.startswith("$"):
                categories[val] = current_group
    return categories


def _infer_option_type_and_value(raw_val: str) -> tuple[str, Any]:
    s = raw_val.strip().rstrip(",").strip()
    if s in ("true", "false"):
        return "boolean", s == "true"
    if s == "null":
        return "null", None
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return "number", int(s) if "." not in s else float(s)
    if s.startswith("["):
        try:
            return "array", json.loads(s)
        except json.JSONDecodeError:
            return "array", []
    if s.startswith("{"):
        return "object", {}
    if s.startswith('"') or s.startswith("'") or s.startswith("`"):
        if s.startswith('"') and s.endswith('"'):
            try:
                return "string", json.loads(s)
            except json.JSONDecodeError:
                return "string", s.strip('"')
        return "string", ""
    if "kKeyLayout" in s:
        return "number", 2
    if "?" in s or "+" in s or "kCssDefault" in s:
        return "string", ""
    return "unknown", None


def extract_options(settings_ts: str) -> dict[str, dict[str, Any]]:
    block = _extract_balanced_brace_block(settings_ts, "export const defaults_")
    options: dict[str, dict[str, Any]] = {}
    # Walk top-level properties at brace/bracket depth 0 outside strings/comments.
    depth_curly = 0
    depth_square = 0
    in_quote: str | None = None
    in_block_comment = False
    escaped = False
    i = 0
    n = len(block)

    # Collect (key, value_start_idx, value_end_idx)
    entries: list[tuple[str, str]] = []
    current_key: str | None = None
    val_start: int | None = None

    while i < n:
        ch = block[i]
        nxt = block[i + 1] if i + 1 < n else ""
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch == "/" and nxt == "/":
            nl = block.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in ('"', "'", "`"):
            in_quote = ch
            i += 1
            continue

        if depth_curly == 0 and depth_square == 0:
            if current_key is None:
                m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*:", block[i:])
                if m:
                    current_key = m.group(1)
                    i += m.end()
                    val_start = i
                    continue
            elif ch == ",":
                if val_start is not None:
                    entries.append((current_key, block[val_start:i]))
                current_key = None
                val_start = None
                i += 1
                continue

        if ch == "{":
            depth_curly += 1
        elif ch == "}":
            depth_curly = max(0, depth_curly - 1)
        elif ch == "[":
            depth_square += 1
        elif ch == "]":
            depth_square = max(0, depth_square - 1)
        i += 1

    if current_key is not None and val_start is not None:
        entries.append((current_key, block[val_start:]))

    for key, raw_val in entries:
        if key == "__proto__":
            continue
        opt_type, default_val = _infer_option_type_and_value(raw_val)
        zh_desc, en_desc = OPTION_DESCRIPTIONS.get(key, ("", ""))
        options[key] = {
            "key": key,
            "default_type": opt_type,
            "default_value": default_val,
            "zh_desc": zh_desc,
            "en_desc": en_desc,
        }
    return options


def _resolve_alias_canonical(name: str, all_names: set[str], help_names: set[str]) -> str | None:
    if name in EXPLICIT_ALIAS_MAP and EXPLICIT_ALIAS_MAP[name] in all_names:
        return EXPLICIT_ALIAS_MAP[name]
    if name.startswith("LinkHints.activateModeTo"):
        cand = "LinkHints.activate" + name[len("LinkHints.activateModeTo") :]
        if cand in all_names and cand in help_names:
            return cand
    return None


def build_commands_payload(repo_dir: Path) -> dict[str, Any]:
    km_path = repo_dir / "background" / "key_mappings.ts"
    hd_path = repo_dir / "background" / "help_dialog.ts"
    zh_path = repo_dir / "i18n" / "zh" / "help_dialog.json"
    en_path = repo_dir / "i18n" / "en" / "help_dialog.json"

    km_ts = km_path.read_text(encoding="utf-8")
    hd_ts = hd_path.read_text(encoding="utf-8") if hd_path.is_file() else ""
    zh_i18n = json.loads(zh_path.read_text(encoding="utf-8")) if zh_path.is_file() else {}
    en_i18n = json.loads(en_path.read_text(encoding="utf-8")) if en_path.is_file() else {}

    default_mappings = extract_default_mappings(km_ts)
    all_names = extract_available_commands(km_ts)
    all_name_set = set(all_names)
    categories = extract_command_categories(hd_ts)
    help_names = set(zh_i18n.keys()) | set(en_i18n.keys()) | set(categories.keys())

    # Group aliases under canonical commands
    aliases_by_canon: dict[str, list[str]] = {}
    alias_to_canon: dict[str, str] = {}
    for name in all_names:
        canon = _resolve_alias_canonical(name, all_name_set, help_names)
        if canon and canon != name:
            alias_to_canon[name] = canon
            aliases_by_canon.setdefault(canon, []).append(name)

    keys_by_cmd: dict[str, list[str]] = {}
    for key, cmd in default_mappings.items():
        canon = alias_to_canon.get(cmd, cmd)
        keys_by_cmd.setdefault(canon, []).append(key)

    commands: dict[str, dict[str, Any]] = {}
    for name in all_names:
        if name in alias_to_canon:
            continue
        commands[name] = {
            "name": name,
            "category": categories.get(name, "misc"),
            "default_keys": keys_by_cmd.get(name, []),
            "zh_desc": str(zh_i18n.get(name, "")),
            "en_desc": str(en_i18n.get(name, "")),
            "aliases": sorted(aliases_by_canon.get(name, [])),
            "source_file": "background/key_mappings.ts",
        }

    return {
        "directives": DIRECTIVES,
        "default_mappings": default_mappings,
        "commands": commands,
    }


def build_wiki_snapshot(wiki_dir: Path, out_wiki_dir: Path) -> tuple[int, list[dict[str, Any]]]:
    out_wiki_dir.mkdir(parents=True, exist_ok=True)
    sections: list[dict[str, Any]] = []
    md_files = sorted(p for p in wiki_dir.glob("*.md") if p.is_file())

    for md_file in md_files:
        text = md_file.read_text(encoding="utf-8", errors="replace")
        (out_wiki_dir / md_file.name).write_text(text, encoding="utf-8", newline="\n")

        lines = text.splitlines()
        heading_positions: list[tuple[int, str]] = []
        in_fence = False
        for idx, ln in enumerate(lines):
            stripped = ln.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = re.match(r"^(#{1,3})\s+(.*)$", ln)
            if m:
                heading_positions.append((idx, m.group(2).strip()))

        if not heading_positions:
            preview = next((ln.strip() for ln in lines if ln.strip()), "")[:200]
            sections.append(
                {
                    "page": md_file.name,
                    "heading": md_file.stem.replace("-", " "),
                    "line_start": 1,
                    "line_end": max(1, len(lines)),
                    "tokens": tokenize_bilingual(f"{md_file.stem} {text[:2000]}"),
                    "preview": preview,
                }
            )
            continue

        # Capture leading intro before first heading if non-empty
        first_idx = heading_positions[0][0]
        if first_idx > 0:
            intro_lines = lines[:first_idx]
            intro_text = "\n".join(intro_lines).strip()
            if intro_text:
                preview = next((ln.strip() for ln in intro_lines if ln.strip()), "")[:200]
                sections.append(
                    {
                        "page": md_file.name,
                        "heading": md_file.stem.replace("-", " "),
                        "line_start": 1,
                        "line_end": first_idx,
                        "tokens": tokenize_bilingual(f"{md_file.stem} {intro_text[:2000]}"),
                        "preview": preview,
                    }
                )

        for pos_i, (start_idx, heading) in enumerate(heading_positions):
            end_idx = heading_positions[pos_i + 1][0] if pos_i + 1 < len(heading_positions) else len(lines)
            chunk_lines = lines[start_idx:end_idx]
            chunk_text = "\n".join(chunk_lines)
            body_preview = next(
                (ln.strip() for ln in chunk_lines[1:] if ln.strip() and not ln.strip().startswith("```")),
                heading,
            )[:200]
            sections.append(
                {
                    "page": md_file.name,
                    "heading": heading,
                    "line_start": start_idx + 1,
                    "line_end": max(start_idx + 1, end_idx),
                    "tokens": tokenize_bilingual(f"{md_file.stem} {heading} {chunk_text[:2500]}"),
                    "preview": body_preview,
                }
            )

    return len(md_files), sections


def sync_upstream(
    output_dir: Path,
    local_wiki: Path | None,
    local_repo: Path | None,
    min_commands: int,
    min_wiki: int,
    min_options: int,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="vimium-c-sync-") as tmp_str:
        tmp_path = Path(tmp_str)
        if local_wiki is not None:
            wiki_dir = local_wiki.resolve()
        else:
            wiki_dir = tmp_path / "wiki"
            _git(["clone", "--depth", "1", UPSTREAM_WIKI_URL, str(wiki_dir)])

        if local_repo is not None:
            repo_dir = local_repo.resolve()
        else:
            repo_dir = tmp_path / "repo"
            _git(["clone", "--depth", "1", "--filter=blob:none", "--sparse", UPSTREAM_REPO_URL, str(repo_dir)])
            _git(["sparse-checkout", "set", "background", "typings", "i18n"], cwd=repo_dir)

        commands_payload = build_commands_payload(repo_dir)
        settings_ts = (repo_dir / "background" / "settings.ts").read_text(encoding="utf-8")
        options_dict = extract_options(settings_ts)

        staging_dir = tmp_path / "staging_data"
        staging_dir.mkdir(parents=True)
        wiki_page_count, wiki_sections = build_wiki_snapshot(wiki_dir, staging_dir / "wiki")

        cmd_count = len(commands_payload["commands"])
        alias_count = sum(len(c["aliases"]) for c in commands_payload["commands"].values())
        opt_count = len(options_dict)

        failures: list[str] = []
        if cmd_count < min_commands:
            failures.append(f"commands count {cmd_count} below threshold {min_commands}")
        if wiki_page_count < min_wiki:
            failures.append(f"wiki pages count {wiki_page_count} below threshold {min_wiki}")
        if opt_count < min_options:
            failures.append(f"options count {opt_count} below threshold {min_options}")
        if failures:
            raise RuntimeError("Sync sanity threshold check failed: " + "; ".join(failures))

        metadata = {
            "schema_version": 1,
            "synced_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "upstream_repo_sha": _git_head_sha(repo_dir),
            "upstream_wiki_sha": _git_head_sha(wiki_dir),
            "counts": {
                "commands": cmd_count,
                "aliases": alias_count,
                "default_mappings": len(commands_payload["default_mappings"]),
                "options": opt_count,
                "wiki_pages": wiki_page_count,
                "wiki_sections": len(wiki_sections),
            },
        }

        (staging_dir / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (staging_dir / "commands.json").write_text(
            json.dumps(commands_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (staging_dir / "options.json").write_text(
            json.dumps({"options": options_dict}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (staging_dir / "wiki_index.json").write_text(
            json.dumps({"sections": wiki_sections}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        # Atomic swap via sibling staging dir on the same filesystem
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        sibling_new = Path(tempfile.mkdtemp(prefix=".data-new-", dir=str(output_dir.parent)))
        shutil.rmtree(sibling_new)
        shutil.copytree(staging_dir, sibling_new)

        sibling_old: Path | None = None
        if output_dir.exists():
            sibling_old = Path(tempfile.mkdtemp(prefix=".data-old-", dir=str(output_dir.parent)))
            shutil.rmtree(sibling_old)
            os.replace(output_dir, sibling_old)
        try:
            os.replace(sibling_new, output_dir)
        except Exception:
            if sibling_old is not None and sibling_old.exists() and not output_dir.exists():
                os.replace(sibling_old, output_dir)
            raise
        finally:
            if sibling_old is not None and sibling_old.exists():
                shutil.rmtree(sibling_old, ignore_errors=True)
            if sibling_new.exists():
                shutil.rmtree(sibling_new, ignore_errors=True)

        return metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync Vimium C wiki and source command/option definitions.")
    parser.add_argument("--local-wiki", type=Path, default=None, help="Use a local vimium-c.wiki checkout")
    parser.add_argument("--local-repo", type=Path, default=None, help="Use a local vimium-c repo checkout")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--min-commands", type=int, default=50)
    parser.add_argument("--min-wiki", type=int, default=10)
    parser.add_argument("--min-options", type=int, default=20)
    args = parser.parse_args(argv)

    try:
        meta = sync_upstream(
            output_dir=args.output_dir.resolve(),
            local_wiki=args.local_wiki,
            local_repo=args.local_repo,
            min_commands=args.min_commands,
            min_wiki=args.min_wiki,
            min_options=args.min_options,
        )
    except Exception as exc:
        print(f"SyncError: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
