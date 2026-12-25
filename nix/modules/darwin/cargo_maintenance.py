"""Age Cargo caches without running project code or following target redirects."""
import argparse
import contextlib
import datetime
import fcntl
import json
import os
from enum import IntEnum
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

GIB = 1024**3
TAG = b"Signature: 8a477f597d28d172789f06886806bc55"
LOCKS = (".cargo-lock", ".cargo-build-lock", ".cargo-artifact-lock")
HASH = re.compile(r"^[\w-]+-([a-f0-9]{16})(?:\..*)?$")
HEX_DIGITS = frozenset("0123456789abcdef")
SCCACHE_ENTRY = re.compile(r"^[0-9a-f]{32,}$")
SF_DATALESS = getattr(stat, "SF_DATALESS", 0x40000000)
_BUSY_SNAPSHOT = None


def _is_dataless(info):
    return bool(getattr(info, "st_flags", 0) & SF_DATALESS)


def directory(p):
    return not p.is_symlink() and p.is_dir()


def targets(root):
    if not directory(root):
        return
    for base, dirs, files in os.walk(root):
        dirs[:] = [n for n in dirs if n not in {".git", "node_modules", ".cargo", ".rustup"}]
        if "target" not in dirs:
            continue
        dirs.remove("target")
        t = Path(base) / "target"
        tag = t / "CACHEDIR.TAG"
        if ("Cargo.toml" in files and directory(t) and not tag.is_symlink()
                and tag.is_file() and tag.stat().st_size < 4096
                and tag.read_bytes().splitlines()[:1] == [TAG]):
            yield t


def profiles(t, marker=".cargo-lock"):
    # Native and cross-compiled targets. Never traverse arbitrary build outputs.
    for p in t.iterdir():
        if not directory(p):
            continue
        if (p / marker).is_file():
            yield p
        elif "-" in p.name:
            for child in p.iterdir():
                if directory(child) and (child / marker).is_file():
                    yield child


def groups(p):
    # Cargo <= 1.99 pairs output names with a fingerprint via the unit hash.
    fp = p / ".fingerprint"
    old = {}
    if directory(fp):
        for d in fp.iterdir():
            m = HASH.fullmatch(d.name)
            if m and directory(d):
                old.setdefault(m[1], []).append(d)
        for name in ("deps", "build"):
            folder = p / name
            if directory(folder):
                for item in folder.iterdir():
                    m = HASH.fullmatch(item.name)
                    if m and m[1] in old:
                        old[m[1]].append(item)
        yield from old.values()

    # Cargo 1.100 stores each unit's fingerprint and outputs together.
    build = p / "build"
    if directory(build):
        for crate in build.iterdir():
            if directory(crate) and not HASH.fullmatch(crate.name):
                for unit in crate.iterdir():
                    if (re.fullmatch("[a-f0-9]{16}", unit.name) and directory(unit)
                            and directory(unit / "fingerprint") and directory(unit / "out")):
                        yield [unit]

    inc = p / "incremental"
    if directory(inc):
        for d in inc.iterdir():
            if (directory(d) and re.fullmatch(r"[\w-]+-[a-z0-9]{10,16}", d.name)
                    and any(f.name.startswith("s-") and f.suffix == ".lock" for f in d.iterdir())):
                yield [d]


def _stale_path(path, name, info, cutoff, uid):
    if name in {".git", "Cargo.toml", "CACHEDIR.TAG"} or info.st_uid != uid or info.st_mtime >= cutoff:
        return False
    mode = info.st_mode
    if stat.S_ISREG(mode):
        return info.st_atime < cutoff
    if not stat.S_ISDIR(mode):
        return False
    with os.scandir(path) as it:
        for entry in it:
            child_info = entry.stat(follow_symlinks=False)
            if not _stale_path(entry.path, entry.name, child_info, cutoff, uid):
                return False
    return True


def stale(group, cutoff):
    uid = os.getuid()
    for item in group:
        if not _stale_path(item, item.name, item.lstat(), cutoff, uid):
            return False
    return True


def _max_mtime(path):
    info = os.lstat(path)
    latest = info.st_mtime
    if stat.S_ISDIR(info.st_mode):
        stack = [os.fspath(path)]
        while stack:
            with os.scandir(stack.pop()) as it:
                for entry in it:
                    st = entry.stat(follow_symlinks=False)
                    if st.st_mtime > latest:
                        latest = st.st_mtime
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(entry.path)
    return latest


def lock_profile(stack, profile, required=".cargo-lock"):
    for name in LOCKS:
        path = profile / name
        if not path.is_symlink() and not path.exists() and name != required:
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid():
            raise ValueError("unexpected Cargo lock")
        lock = stack.enter_context(os.fdopen(os.open(path, os.O_RDWR | os.O_NOFOLLOW), "r+b"))
        # Hold the Cargo locks across the age check and removal.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def sweep(profile, cutoff, apply):
    with contextlib.ExitStack() as stack:
        lock_profile(stack, profile)
        return remove_groups(profile, cutoff, apply)


def unit_signature(unit):
    out = unit / "out"
    if not directory(out):
        return None
    names = []
    for item in out.iterdir():
        if ".rcgu." in item.name:
            continue
        name = item.name.replace("-" + unit.name, "")
        names.append(name)
    return tuple(sorted(names)) if names else None


def superseded_groups(profile, keep=2):
    # Under budget pressure, compact superseded Cargo 1.100 unit hashes and
    # incremental sessions inside active workspaces while keeping the newest
    # variants warm.
    build = profile / "build"
    if directory(build):
        for crate in build.iterdir():
            if not directory(crate) or HASH.fullmatch(crate.name):
                continue
            buckets = {}
            for unit in crate.iterdir():
                if not (re.fullmatch("[a-f0-9]{16}", unit.name) and directory(unit)
                        and directory(unit / "fingerprint") and directory(unit / "out")):
                    continue
                sig = unit_signature(unit)
                if sig is None:
                    continue
                try:
                    mtime = _max_mtime(unit)
                except OSError:
                    continue
                buckets.setdefault(sig, []).append((mtime, unit))
            for items in buckets.values():
                items.sort(key=lambda pair: pair[0], reverse=True)
                for _, unit in items[keep:]:
                    yield [unit]

    inc = profile / "incremental"
    if directory(inc):
        buckets = {}
        for d in inc.iterdir():
            m = re.fullmatch(r"([\w-]+)-[a-z0-9]{10,16}", d.name)
            if not (m and directory(d)
                    and any(f.name.startswith("s-") and f.suffix == ".lock" for f in d.iterdir())):
                continue
            try:
                mtime = _max_mtime(d)
            except OSError:
                continue
            buckets.setdefault(m[1], []).append((mtime, d))
        for items in buckets.values():
            items.sort(key=lambda pair: pair[0], reverse=True)
            for _, d in items[keep:]:
                yield [d]


def _delete_groups(stale_groups):
    for group in stale_groups:
        for item in group:
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()


def remove_groups(profile, cutoff, apply, candidates=None):
    stale_groups = [group for group in (groups(profile) if candidates is None else candidates)
                    if stale(group, cutoff)]
    if apply and stale_groups:
        _delete_groups(stale_groups)
    return len(stale_groups)


def _scan_target(target, scratch=False):
    uid = os.getuid()
    root_path = os.fspath(target)
    root_info = os.lstat(root_path)
    seen = {(root_info.st_dev, root_info.st_ino)}
    total = root_info.st_blocks * 512
    latest = 0
    if root_info.st_uid != uid or target.name == ".git" or target.name == "Cargo.toml":
        latest = float("inf")
    else:
        latest = root_info.st_mtime
    if stat.S_ISDIR(root_info.st_mode):
        stack = [(root_path, False, True)]
        while stack:
            current, in_package, is_root = stack.pop()
            with os.scandir(current) as it:
                for entry in it:
                    info = entry.stat(follow_symlinks=False)
                    key = (info.st_dev, info.st_ino)
                    if key not in seen:
                        seen.add(key)
                        total += info.st_blocks * 512
                    if latest != float("inf"):
                        name = entry.name
                        if info.st_uid != uid or name == ".git":
                            latest = float("inf")
                        elif name == "Cargo.toml" and not (scratch and in_package):
                            latest = float("inf")
                        elif info.st_mtime > latest:
                            latest = info.st_mtime
                    if stat.S_ISDIR(info.st_mode):
                        child_in_package = in_package or (scratch and is_root and entry.name == "package")
                        stack.append((entry.path, child_in_package, False))
    return total, latest


def size(t):
    total, _ = _scan_target(t)
    return total


def owned_dir(path):
    try:
        st = path.lstat()
        return (stat.S_ISDIR(st.st_mode) and not _is_dataless(st)
                and path.resolve() == path and st.st_uid == os.getuid())
    except OSError:
        # A concurrent temporary task may already have removed its directory.
        return False


def tasks(tmp, worktrees):
    sessions = tmp / f"claude-{os.getuid()}" / "s"
    for task in tmp.iterdir():
        if task != sessions.parent and owned_dir(task):
            yield task, True
    if owned_dir(sessions):
        for session in sessions.iterdir():
            scratch = session / "scratchpad"
            if session.name.isdecimal() and owned_dir(scratch):
                yield scratch, True
    if owned_dir(worktrees):
        for tree in worktrees.glob("*/*"):
            if owned_dir(tree):
                yield tree, False


def agent_tasks(home):
    # Keep the task boundary for process checks. Do not traverse agent history
    # or iCloud/TCC-protected ~/Documents folders from launchd.
    root = home / ".gemini/antigravity-cli/brain"
    if owned_dir(root):
        for task in root.glob("*/scratch"):
            if owned_dir(task) and owned_dir(task.parent):
                yield task, True


def temporary_tasks(home):
    yield from tasks(Path("/private/tmp"), home / ".senate/worktrees")
    yield from agent_tasks(home)


def scratch_profiles(target):
    # Combined target directories and split build directories have different locks.
    found = {}
    for marker in (".cargo-lock", ".cargo-build-lock"):
        for profile in profiles(target, marker):
            found.setdefault(profile, marker)
    return found


def scratch_cache(t):
    tag = t / "CACHEDIR.TAG"
    if (not owned_dir(t) or tag.is_symlink() or not tag.is_file()
            or tag.stat().st_uid != os.getuid() or tag.stat().st_size >= 4096
            or tag.read_bytes().splitlines()[:1] != [TAG]
            or (t / "Cargo.toml").exists() or (t / ".git").exists()):
        return False
    # CARGO_CACHE_RUSTC_INFO=0 suppresses .rustc_info.json. A cache tag
    # alone is generic, so require a Cargo lock and recognizable layout.
    return any(directory(profile / name)
               for profile in scratch_profiles(t)
               for name in ("build", "incremental", ".fingerprint", "deps"))


def sccache_cache(d):
    if not owned_dir(d) or (d / "Cargo.toml").exists() or (d / ".git").exists():
        return False
    hex_shards = []
    for child in d.iterdir():
        if not owned_dir(child):
            return False
        if child.name in HEX_DIGITS:
            hex_shards.append(child)
        elif child.name != "preprocessor":
            return False
    if not hex_shards:
        return False
    has_entry = False
    for shard in hex_shards:
        for sub in shard.iterdir():
            if not owned_dir(sub) or sub.name not in HEX_DIGITS:
                return False
            if not has_entry:
                for entry in sub.iterdir():
                    if entry.is_file() and not entry.is_symlink() and SCCACHE_ENTRY.fullmatch(entry.name):
                        has_entry = True
                        break
    return has_entry


def _walk_scratch(task, include_sccache=False):
    uid = os.getuid()
    for base, dirs, files in os.walk(task):
        t = Path(base)
        if "CACHEDIR.TAG" in files and scratch_cache(t):
            dirs.clear()
            yield t, "cargo"
            continue
        if (include_sccache and t != task and not files and dirs
                and set(dirs).issubset(HEX_DIGITS | {"preprocessor"})
                and any(d in HEX_DIGITS for d in dirs) and sccache_cache(t)):
            dirs.clear()
            yield t, "sccache"
            continue
        kept = []
        for d in dirs:
            if d in {".git", ".cargo", ".rustup", "node_modules", "registry"}:
                continue
            try:
                st = os.lstat(os.path.join(base, d))
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode) and not _is_dataless(st) and st.st_uid == uid:
                kept.append(d)
        dirs[:] = kept


def scratch_targets(task):
    for t, _ in _walk_scratch(task, include_sccache=False):
        yield t


def _capture_busy():
    uid = os.getuid()
    paths = subprocess.check_output(['/usr/sbin/lsof', '-nPl', '-a', '-u', str(uid), '-p', f'^{os.getpid()}', '-Fn'])
    args = subprocess.check_output(['/bin/ps', '-ww', '-U', str(uid), '-o', 'command='])
    return paths, args


@contextlib.contextmanager
def _busy_snapshot():
    global _BUSY_SNAPSHOT
    if _BUSY_SNAPSHOT is not None:
        yield
        return
    _BUSY_SNAPSHOT = ()
    try:
        yield
    finally:
        _BUSY_SNAPSHOT = None


def busy(task):
    global _BUSY_SNAPSHOT
    if _BUSY_SNAPSHOT is None:
        snapshot = _capture_busy()
    else:
        if not _BUSY_SNAPSHOT:
            _BUSY_SNAPSHOT = _capture_busy()
        snapshot = _BUSY_SNAPSHOT
    needle = os.fsencode(str(task).removeprefix('/private'))
    return needle in snapshot[0] or needle in snapshot[1]


def scratch_sweep(task, target, cutoff, apply):
    if not owned_dir(task) or not scratch_cache(target):
        return 0
    with contextlib.ExitStack() as stack:
        found = scratch_profiles(target)
        for profile, marker in found.items():
            lock_profile(stack, profile, marker)
        stale_groups = [group for profile in found for group in groups(profile) if stale(group, cutoff)]
        if not stale_groups:
            return 0
        if (last_write(target, scratch=True) >= cutoff or task.stat().st_mtime >= cutoff
                or not scratch_cache(target) or scratch_profiles(target) != found or busy(task)):
            return 0
        if apply:
            _delete_groups(stale_groups)
        return len(stale_groups)


def sccache_sweep(task, cache_dir, cutoff, apply):
    if not owned_dir(task) or not sccache_cache(cache_dir):
        return 0
    shards = [[child] for child in cache_dir.iterdir()
              if owned_dir(child) and (child.name in HEX_DIGITS or child.name == "preprocessor")]
    stale_groups = [group for group in shards if stale(group, cutoff)]
    if not stale_groups:
        return 0
    with _busy_snapshot():
        if (last_write(cache_dir, scratch=True) >= cutoff or task.stat().st_mtime >= cutoff
                or not sccache_cache(cache_dir) or busy(task) or busy(cache_dir)):
            return 0
    if apply:
        _delete_groups(stale_groups)
    return len(stale_groups)


def workspace_for(root, target):
    record = root / "index" / (target.parent.name + target.name + ".json")
    if (not record.is_file() or record.resolve() != record
            or record.stat().st_uid != os.getuid() or record.stat().st_size > 16384):
        return None
    try:
        value = json.loads(record.read_text())
        if isinstance(value, str) and value.startswith("/") and not any(c in value for c in "\n\0"):
            return Path(value)
    except ValueError:
        pass
    return None


def central_targets(root):
    if not directory(root) or root.resolve() != root:
        return
    for shard in root.iterdir():
        if not re.fullmatch("[0-9a-f]{2}", shard.name) or not directory(shard):
            continue
        for t in shard.iterdir():
            if not re.fullmatch("[0-9a-f]{14}", t.name) or not directory(t):
                continue
            tag = t / "CACHEDIR.TAG"
            meta = t / ".rustc_info.json"
            if (tag.is_file() and not tag.is_symlink() and tag.stat().st_size < 4096
                    and tag.read_bytes().splitlines()[:1] == [TAG]
                    and meta.is_file() and not meta.is_symlink()):
                yield t


def last_write(target, scratch=False):
    _, latest = _scan_target(target, scratch=scratch)
    return latest


def missing_workspace(workspace):
    # Only ENOENT is evidence of removal. Protect dangling links and offline volumes.
    if workspace is None or workspace.is_relative_to("/Volumes") or ".." in workspace.parts:
        return False
    try:
        workspace.lstat()
    except FileNotFoundError:
        return True
    return False


def central_sweep(target, workspace, cutoff, apply, *, orphan=False):
    with contextlib.ExitStack() as stack:
        found = list(profiles(target, ".cargo-build-lock"))
        for profile in found:
            lock_profile(stack, profile, ".cargo-build-lock")
        stale_groups = [group for p in found for group in groups(p) if stale(group, cutoff)]
        if not stale_groups:
            return 0
        with _busy_snapshot():
            if last_write(target) >= cutoff or busy(target) or (workspace and busy(workspace)):
                return 0
        if orphan:
            # The workspace or its mapping can reappear during inventory.
            if (not owned_dir(target) or workspace_for(target.parents[1], target) != workspace
                    or set(profiles(target, ".cargo-build-lock")) != set(found)
                    or not missing_workspace(workspace)):
                return 0
        if apply:
            _delete_groups(stale_groups)
        return len(stale_groups)


def central_compact(target, workspace, cutoff, apply, keep=2):
    with contextlib.ExitStack() as stack:
        found = list(profiles(target, ".cargo-build-lock"))
        for profile in found:
            lock_profile(stack, profile, ".cargo-build-lock")
        stale_groups = [
            group
            for p in found
            for group in superseded_groups(p, keep=keep)
            if stale(group, cutoff)
        ]
        if not stale_groups:
            return 0
        with _busy_snapshot():
            if busy(target):
                return 0
        if apply:
            _delete_groups(stale_groups)
        return len(stale_groups)


class Priority(IntEnum):
    ORPHAN = 0
    TEMPORARY = 1
    CENTRAL = 2
    WORKTREE = 3


def cache_run(root, total, args, report, scratch_tasks=()):
    # Account for all roots before selecting any early eviction candidates.
    now = time.time()
    pending = []
    failed = False
    for task, temporary in scratch_tasks:
        try:
            for t, kind in _walk_scratch(task, include_sccache=temporary):
                before, latest = _scan_target(t, scratch=True)
                stamp = max(task.stat().st_mtime, latest)
                priority = Priority.TEMPORARY if temporary else Priority.WORKTREE
                pending.append((priority, stamp, t, task, before, kind))
                total += before
        except OSError as error:
            report(f"skipped {task}: {error}")
            failed = True
    for t in central_targets(root):
        try:
            before, latest = _scan_target(t)
            total += before
            workspace = workspace_for(root, t)
            missing = missing_workspace(workspace)
            temporary = workspace and (workspace.is_relative_to("/private/tmp")
                                       or workspace.is_relative_to("/tmp"))
            priority = Priority.TEMPORARY if temporary else Priority.CENTRAL
            if missing:
                priority = Priority.ORPHAN
            pending.append((priority, latest, t, workspace, before, "central"))
        except OSError as error:
            report(f"skipped {t}: {error}")
            failed = True
    for priority, stamp, t, owner, before, kind in sorted(pending):
        pressure = total > args.budget * GIB
        hours = args.days * 24
        if priority == Priority.TEMPORARY:
            hours = args.pressure_hours if pressure else args.scratch_days * 24
        elif priority == Priority.ORPHAN:
            hours = 0 if pressure and args.immediate_orphans_over_budget else args.orphan_hours
        elif priority == Priority.CENTRAL and owner and pressure:
            hours = 24
        cutoff = now - hours * 3600
        count = 0
        try:
            compacted = False
            if stamp < cutoff:
                if kind == "central":
                    count = central_sweep(t, owner, cutoff, args.apply, orphan=priority == Priority.ORPHAN)
                elif kind == "sccache":
                    count = sccache_sweep(owner, t, cutoff, args.apply)
                else:
                    count = scratch_sweep(owner, t, cutoff, args.apply)
            elif priority == Priority.CENTRAL and owner and pressure:
                compacted = True
                count = central_compact(t, owner, now - 60, args.apply)
            after = size(t) if count and args.apply else before
            total -= before - after
            label = f"{priority.name.lower()}, compact" if compacted else f"{priority.name.lower()}, {hours}h"
            report(f"{t} {before/GIB:.3f} GiB -> {after/GIB:.3f} GiB, {count} eligible groups "
                   f"({label})")
        except BlockingIOError:
            report(f"busy, skipped {t}")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report(f"skipped {t}: {error}")
            failed = True
    return total, failed


def run(root, args, report):
    cutoff = time.time() - args.days * 86400
    total = 0
    failed = False
    for t in targets(root):
        try:
            before = size(t)
            count = 0
            for profile in profiles(t):
                try:
                    count += sweep(profile, cutoff, args.apply)
                except BlockingIOError:
                    report(f"busy, skipped {profile!s}")
            after = size(t) if args.apply and count else before
            total += after
            report(f"{t!s} {before/GIB:.3f} GiB -> {after/GIB:.3f} GiB, {count} eligible groups")
        except (OSError, ValueError) as error:
            report(f"skipped {t!s}: {error}")
            failed = True
    if args.scratch_days:
        scratch = temporary_tasks(root.parent)
        total, errors = cache_run(root.parent / ".cargo/workstation-build", total, args, report, scratch)
        failed |= errors
    free = shutil.disk_usage(root).free
    report(f"targets {total/GIB:.2f} GiB, free {free/GIB:.2f} GiB")
    if total > args.budget * GIB or free < args.reserve * GIB:
        report("WARNING disk threshold crossed, retaining protected caches")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete eligible groups (default: preview)")
    for key in ("days", "budget", "reserve", "logs"):
        parser.add_argument("--" + key, required=True, type=int)
    parser.add_argument("--scratch-days", type=int)
    parser.add_argument("--pressure-hours", type=int, default=24)
    parser.add_argument("--orphan-hours", type=int, default=24)
    parser.add_argument("--immediate-orphans-over-budget", action="store_true")
    args = parser.parse_args()
    if args.pressure_hours < 1 or (args.scratch_days and args.pressure_hours > args.scratch_days * 24):
        parser.error("pressure retention must be positive and within scratch retention")
    if args.scratch_days is not None and args.scratch_days < 1:
        parser.error("scratch retention must be positive")
    if min(args.orphan_hours, args.days, args.budget, args.reserve, args.logs) < 1 or os.getuid() == 0:
        parser.error("run as the workstation user with positive thresholds")
    home = Path.home()
    root = home / "Developer"
    if not directory(root):
        parser.error("expected a real ~/Developer directory")
    if not args.apply:
        return run(root, args, print)
    os.umask(0o077)
    logs = home / "Library/Logs/CargoMaintenance"
    logs.mkdir(parents=True, exist_ok=True)
    if not directory(logs):
        parser.error("invalid log directory")
    today = datetime.date.today()
    for path in logs.glob("????-??-??.log"):
        try:
            date = datetime.date.fromisoformat(path.stem)
        except ValueError:
            continue
        if (today - date).days >= args.logs and not path.is_symlink() and path.is_file():
            path.unlink()
    fd = os.open(logs / f"{today}.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as stream:
        def report(line):
            print(line)
            print(line, file=stream, flush=True)
        report(datetime.datetime.now().isoformat(timespec="seconds"))
        return run(root, args, report)


if __name__ == "__main__":
    raise SystemExit(main())
