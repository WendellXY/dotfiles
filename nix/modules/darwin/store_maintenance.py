"""Preview or prune old Darwin system generations and collect unreachable paths."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import subprocess
import sys
import time

PROFILE = Path("/nix/var/nix/profiles/system")
ACTIVE = Path("/run/current-system")


def plan(profile, active, cutoff, minimum):
    current = profile.readlink()
    running = active.resolve(strict=True)
    generations = {}
    for link in profile.parent.glob("system-*-link"):
        match = re.fullmatch(r"system-([0-9]+)-link", link.name)
        if not match or not link.is_symlink():
            raise ValueError(f"unexpected generation {link}")
        generations[int(match[1])] = (link.resolve(strict=True), link.lstat().st_mtime_ns)
    if not generations or profile.resolve(strict=True) != running:
        raise ValueError("active system and system profile differ, skipping maintenance")
    ids = sorted(generations)
    selected = next((i for i in ids if current == Path(f"system-{i}-link")), None)
    if selected is None or generations[selected][0] != running:
        raise ValueError("unknown current generation")
    # After a rollback protect the rollback history and every newer generation.
    keep = set([i for i in ids if i <= selected][-minimum:])
    keep.update(i for i in ids if i >= selected or generations[i][0] == running
                or generations[i][1] >= cutoff * 1_000_000_000)
    return selected, sorted(keep), sorted(set(ids) - keep), generations


def estimate():
    dead = set(subprocess.check_output(["nix-store", "--gc", "--print-dead"], text=True).splitlines())
    # GC may also list invalidated paths. Querying those individually aborts
    # the entire batch, so intersect with a snapshot of registered paths.
    sizes = subprocess.check_output(
        ["nix", "--extra-experimental-features", "nix-command", "path-info", "--all", "--size"],
        text=True,
    )
    count = len(dead)
    total = 0
    for line in sizes.splitlines():
        path, size = line.rsplit(None, 1)
        if path in dead:
            total += int(size)
            dead.remove(path)
    if dead:
        print(f"Size unavailable for {len(dead)} paths, excluded from estimate")
    return count, total


def maintain(profile, active, days, minimum, apply):
    cutoff = time.time() - days * 86400
    snapshot = plan(profile, active, cutoff, minimum)
    selected, keep, remove, _ = snapshot
    print(f"current {selected}, keep {keep}, eligible {remove}", flush=True)
    count, size = estimate()
    print(f"Currently unreachable: {count} paths, {size / 2**30:.2f} GiB NAR "
          "(excludes potential releases from generation pruning)", flush=True)
    if not apply:
        return
    if plan(profile, active, cutoff, minimum) != snapshot:
        raise ValueError("system changed during preview, skipping cleanup")
    if remove:
        subprocess.run(["nix-env", "--profile", str(profile), "--delete-generations",
                        *map(str, remove)], check=True)
    after = plan(profile, active, cutoff, minimum)
    if after[0] != selected or after[1] != keep or after[2]:
        raise ValueError("unexpected profile change, skipping GC")
    subprocess.run(["nix-store", "--gc"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    days = int(os.environ["DOTFILES_KEEP_DAYS"])
    minimum = int(os.environ["DOTFILES_KEEP_GENERATIONS"])
    if days < 1 or minimum < 5:
        parser.error("invalid retention settings")
    if not args.apply:
        return maintain(PROFILE, ACTIVE, days, minimum, False)
    if os.geteuid() != 0:
        parser.error("--apply requires sudo")
    with (PROFILE.parent / ".dotfiles-maintenance.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        maintain(PROFILE, ACTIVE, days, minimum, True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"nix-maintenance: {exc}")
