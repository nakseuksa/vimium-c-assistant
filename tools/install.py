#!/usr/bin/env python3
"""Install or uninstall the vimium-c Agent Skill into AI client skill directories."""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_SOURCE = REPO_ROOT / "skills" / "vimium-c"

TARGET_PATHS = {
    "antigravity": Path.home() / ".gemini" / "skills" / "vimium-c",
    "claude": Path.home() / ".claude" / "skills" / "vimium-c",
    "agents": Path.home() / ".agents" / "skills" / "vimium-c",
}


def _resolve_destinations(args: argparse.Namespace) -> list[Path]:
    if args.dest:
        return [Path(args.dest).expanduser()]
    if args.target == "all":
        return list(TARGET_PATHS.values())
    return [TARGET_PATHS[args.target]]


def _install_one(dest: Path, copy_mode: bool, force: bool) -> int:
    if not SKILL_SOURCE.is_dir():
        print(f"Error: skill source directory not found: {SKILL_SOURCE}", file=sys.stderr)
        return 2

    if dest.exists() or dest.is_symlink():
        if dest.is_symlink():
            dest.unlink()
        elif force:
            if dest.is_dir():
                shutil.rmtree(dest)
            else:
                dest.unlink()
        else:
            print(
                f"Refusing to overwrite existing non-symlink path '{dest}'. Pass --force to replace.",
                file=sys.stderr,
            )
            return 1

    dest.parent.mkdir(parents=True, exist_ok=True)
    if copy_mode:
        shutil.copytree(SKILL_SOURCE, dest)
        print(f"Copied skill to {dest}")
    else:
        dest.symlink_to(SKILL_SOURCE.resolve(), target_is_directory=True)
        print(f"Symlinked {dest} -> {SKILL_SOURCE.resolve()}")
    return 0


def _uninstall_one(dest: Path) -> int:
    if dest.is_symlink():
        dest.unlink()
        print(f"Removed symlink {dest}")
        return 0
    if dest.exists():
        if dest.is_dir():
            shutil.rmtree(dest)
        else:
            dest.unlink()
        print(f"Removed {dest}")
        return 0
    print(f"Nothing to remove at {dest}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install the vimium-c Agent Skill.")
    parser.add_argument(
        "--target",
        choices=("antigravity", "claude", "agents", "all"),
        default="antigravity",
        help="Preset client skill directory (ignored if --dest is provided)",
    )
    parser.add_argument("--dest", default=None, help="Explicit destination path for vimium-c skill")
    parser.add_argument("--copy", action="store_true", help="Copy files instead of creating a symlink")
    parser.add_argument("--force", action="store_true", help="Overwrite existing non-symlink directory")
    parser.add_argument("--uninstall", action="store_true", help="Remove installed skill")
    args = parser.parse_args(argv)

    destinations = _resolve_destinations(args)
    rc = 0
    for dest in destinations:
        one_rc = _uninstall_one(dest) if args.uninstall else _install_one(dest, args.copy, args.force)
        if one_rc != 0:
            rc = one_rc
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
