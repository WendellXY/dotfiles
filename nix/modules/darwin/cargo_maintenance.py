"""Age Cargo caches without running project code or following target redirects."""
import argparse
import contextlib
import datetime
import fcntl
import json
import os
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


def entries(p):
    info = p.lstat()
    yield p, info
    if stat.S_ISDIR(info.st_mode):
        for child in p.iterdir():
            yield from entries(child)


def stale(group, cutoff):
    for item in group:
        for path, info in entries(item):
            if (path.name in {".git", "Cargo.toml", "CACHEDIR.TAG"}
                    or info.st_uid != os.getuid() or info.st_mtime >= cutoff):
                return False
            if stat.S_ISREG(info.st_mode):
                if info.st_atime >= cutoff:
                    return False
            elif not stat.S_ISDIR(info.st_mode):
                return False
    return True


def lock_profile(stack, profile, required=".cargo-lock"):
    for name in LOCKS:
        path = profile / name
        if not path.is_symlink() and not path.exists() and name != required:
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid():
            raise ValueError("unexpected Cargo lock")
        lock = stack.enter_context(path.open("r+b"))
        # Hold the Cargo locks across the age check and removal.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def sweep(profile, cutoff, apply):
    with contextlib.ExitStack() as stack:
        lock_profile(stack, profile)
        return remove_groups(profile, cutoff, apply)


def remove_groups(profile, cutoff, apply):
    count = 0
    for group in list(groups(profile)):
        if stale(group, cutoff):
            count += 1
            if apply:
                for item in group:
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
    return count


def size(t):
    seen = set()
    total = 0
    for _, info in entries(t):
        key = info.st_dev, info.st_ino
        if key not in seen:
            seen.add(key)
            total += info.st_blocks * 512
    return total


def tasks(tmp, worktrees, days, scratch_days):
    uid = os.getuid()
    for task in tmp.iterdir():
        if re.fullmatch(r'(?:senate-[\w-]+|acceptsql|accept|acp|recheck|delegate|a[0-9]+|lab[0-9]+)[.-][A-Za-z0-9]{6,12}', task.name):
            yield task, scratch_days
    sessions = tmp / f'claude-{uid}/s'
    if sessions.is_dir() and sessions.resolve() == sessions:
        for session in sessions.iterdir():
            if session.name.isdecimal():
                yield session / 'scratchpad', scratch_days
    if worktrees.is_dir() and worktrees.resolve() == worktrees:
        for tree in worktrees.glob('*/*'):
            yield tree, days


def scratch_targets(task):
    for base, dirs, files in os.walk(task):
        dirs[:] = [d for d in dirs if d not in {'.git', '.cargo', '.rustup', 'node_modules', 'registry'}]
        if 'CACHEDIR.TAG' in files and '.rustc_info.json' in files:
            dirs.clear()
            t = Path(base)
            tag = t / 'CACHEDIR.TAG'
            if (t.resolve() == t and not tag.is_symlink() and tag.is_file()
                    and tag.stat().st_size < 4096 and tag.read_bytes().splitlines()[:1] == [TAG]
                    and 'Cargo.toml' not in files and not (t / '.git').exists()):
                yield t


def busy(task):
    uid = os.getuid()
    paths = subprocess.check_output(['/usr/sbin/lsof', '-nP', '-a', '-u', str(uid), '-p', f'^{os.getpid()}', '-Fn'])
    args = subprocess.check_output(['/bin/ps', '-ww', '-U', str(uid), '-o', 'command='])
    return os.fsencode(str(task).removeprefix('/private')) in paths + args


def scratch_sweep(task, target, cutoff, apply):
    with contextlib.ExitStack() as stack:
        found = list(profiles(target))
        for profile in found:
            lock_profile(stack, profile)
        for path, info in entries(target):
            if (info.st_uid != os.getuid() or info.st_mtime >= cutoff
                    or path.name in {".git", "Cargo.toml"}):
                return 0
        if busy(task):
            return 0
        return sum(remove_groups(profile, cutoff, apply) for profile in found)


def scratch_run(tmp, worktrees, args, report):
    total = 0
    failed = False
    for task, days in tasks(tmp, worktrees, args.days, args.scratch_days):
        cutoff = time.time() - days * 86400
        try:
            if not directory(task) or task.resolve() != task or task.stat().st_uid != os.getuid():
                continue
            idle = task.stat().st_mtime < cutoff
            for t in scratch_targets(task):
                before = size(t)
                count = 0
                try:
                    if idle and not busy(task):
                        count = scratch_sweep(task, t, cutoff, args.apply)
                except BlockingIOError:
                    report(f"busy, skipped {t}")
                after = size(t) if count and args.apply else before
                total += after
                report(f"{t} {before/GIB:.3f} GiB -> {after/GIB:.3f} GiB, {count} eligible groups")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report(f"skipped {task}: {error}")
            failed = True
    return total, failed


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


def last_write(target):
    latest = 0
    for path, info in entries(target):
        if info.st_uid != os.getuid() or path.name in {".git", "Cargo.toml"}:
            return float("inf")
        latest = max(latest, info.st_mtime)
    return latest


def central_sweep(target, workspace, cutoff, apply):
    with contextlib.ExitStack() as stack:
        found = list(profiles(target, ".cargo-build-lock"))
        for profile in found:
            lock_profile(stack, profile, ".cargo-build-lock")
        if last_write(target) >= cutoff or busy(target) or (workspace and busy(workspace)):
            return 0
        return sum(remove_groups(p, cutoff, apply) for p in found)


def central_run(root, total, args, report):
    # Budget pressure only shortens retention for indexed, idle central caches.
    now = time.time()
    pending = []
    failed = False
    for t in central_targets(root):
        try:
            before = size(t)
            total += before
            workspace = workspace_for(root, t)
            missing = False
            if workspace:
                try:
                    workspace.stat()
                except FileNotFoundError:
                    missing = True
            pending.append((not missing, last_write(t), t, workspace, before))
        except OSError as error:
            report(f"skipped {t}: {error}")
            failed = True
    for present, stamp, t, workspace, before in sorted(pending):
        pressure = total > args.budget * GIB
        days = args.days
        if workspace:
            if not present or pressure:
                days = 1
            elif workspace.is_relative_to("/private/tmp") or workspace.is_relative_to("/tmp"):
                days = args.scratch_days
        cutoff = now - days * 86400
        count = 0
        try:
            if stamp < cutoff:
                count = central_sweep(t, workspace, cutoff, args.apply)
            after = size(t) if count and args.apply else before
            total -= before - after
            report(f"{t} {before/GIB:.3f} GiB -> {after/GIB:.3f} GiB, {count} eligible groups")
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
        extra, errors = scratch_run(Path("/private/tmp"), root.parent / ".senate/worktrees", args, report)
        total += extra
        failed |= errors
        total, errors = central_run(root.parent / ".cargo/workstation-build", total, args, report)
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
    args = parser.parse_args()
    if args.scratch_days is not None and args.scratch_days < 1:
        parser.error("scratch retention must be positive")
    if min(args.days, args.budget, args.reserve, args.logs) < 1 or os.getuid() == 0:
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
