"""Prepare known unmanaged files for the first Home Manager switch."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import sys

KNOWN = {
    ".codex/AGENTS.md": "aa70f55f66eb1353477b8817c863514f93c1d3afd0ecd97620fe2cc3839eb58e",
    ".gemini/GEMINI.md": hashlib.sha256(b"").hexdigest(),
    ".claude/CLAUDE.md": None,
}


def prepare(home, apply):
    pending = []
    for name, digest in KNOWN.items():
        path = home / name
        if not os.path.lexists(path):
            continue
        if path.is_symlink() and str(path.readlink()).startswith("/nix/store/") and "-home-manager-files/" in str(path.readlink()):
            continue
        backup = path.with_name(path.name + ".before-dotfiles")
        if (not stat.S_ISREG(path.lstat().st_mode) or path.resolve() != path
                or path.stat().st_uid != os.getuid() or os.path.lexists(backup)
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError(f"Review conflict before switching: {path}")
        pending.append((path, backup))
    for path, backup in pending:
        print(f"{'Backing up' if apply else 'Would back up'} {path} -> {backup}")
        if apply:
            os.link(path, backup, follow_symlinks=False)
            path.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("run as the primary user without sudo")
    try:
        prepare(Path.home(), args.apply)
    except (ValueError, OSError) as error:
        sys.exit(str(error))
