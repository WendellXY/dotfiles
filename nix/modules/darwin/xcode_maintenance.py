"""Manual Xcode maintenance for Changeling. Default to a read-only preview."""
import argparse
from datetime import timezone
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import subprocess
import time

GIB = 1024**3
BUILD_DIRS = {"Build", "Index.noindex", "SymbolCache", "ModuleCache.noindex",
              "SDKStatCaches.noindex", "SDKExplicitPrecompiledModules", "CompilationCache.noindex"}
DEVICE = re.compile(r"((?:iPhone|iPad|iPod)\d+,\d+) (\d+)(?:\.\d+)+ \(([A-Za-z0-9]+)\)")
TOOLS = {"Xcode", "xcodebuild", "swift-frontend", "swiftc", "clang", "lldb", "lldb-rpc-server",
         "debugserver", "symbolicatecrash", "atos", "XCBBuildService", "xcodebuild-helper"}


def paired():
    data = subprocess.check_output(["/usr/bin/xcrun", "xcdevice", "list", "--timeout", "5"], timeout=30)
    devices = json.loads(data)
    if not isinstance(devices, list) or not devices:
        raise ValueError("device inventory unavailable")
    result = set()
    for d in devices:
        if d.get("simulator") or "iphoneos" not in d.get("platform", ""):
            continue
        build = re.search(r"\(([^)]+)\)", d.get("operatingSystemVersion", ""))
        if not build or not d.get("modelCode"):
            raise ValueError("incomplete paired device inventory")
        result.add((d["modelCode"], build[1]))
    return result


def activity():
    uid = str(os.getuid())
    commands = subprocess.check_output(["/bin/ps", "-U", uid, "-o", "comm="]).decode(errors="replace")
    processes = {Path(line.strip()).name for line in commands.splitlines()}
    paths = subprocess.check_output(["/usr/sbin/lsof", "-nP", "-a", "-u", uid, "-p",
                                     "^" + str(os.getpid()), "-Fn"])
    args = subprocess.check_output(["/bin/ps", "-ww", "-U", uid, "-o", "command="])
    return processes & TOOLS, paths + args


def owned(p):
    return p.is_dir() and not p.is_symlink() and p.resolve() == p and p.stat().st_uid == os.getuid()


def info(p):
    if not p.is_file() or p.is_symlink() or p.stat().st_size > 1024**2:
        return {}
    with p.open("rb") as stream:
        return plistlib.load(stream)


def candidates(root, kind, devices, cutoff):
    if not owned(root):
        return
    for folder in sorted(root.iterdir()):
        if not owned(folder) or folder.stat().st_mtime >= cutoff:
            continue
        if kind == "devices":
            match = DEVICE.fullmatch(folder.name)
            if (not match or int(match[2]) > 18 or (match[1], match[3]) in devices
                    or not owned(folder / "Symbols") or not (folder / ".finalized").is_file()
                    or not info(folder / "Info.plist").get("DateCollected")):
                continue
            yield folder, [folder]
        else:
            metadata = info(folder / "info.plist")
            last = metadata.get("LastAccessedDate")
            if last and last.replace(tzinfo=timezone.utc).timestamp() >= cutoff:
                continue
            if not (metadata.get("WorkspacePath") or
                    (owned(folder / "Logs") and re.fullmatch(r".+-[a-z]{28}", folder.name))):
                continue
            parts = [folder / name for name in sorted(BUILD_DIRS) if owned(folder / name)]
            if parts:
                yield folder, parts


def inspect(path, cutoff):
    # Do not follow framework symlinks, enter mounts or discard embedded repositories.
    device = path.stat().st_dev
    total = 0
    stack = [path]
    while stack:
        directory = stack.pop()
        with os.scandir(directory) as children:
            for child in children:
                st = child.stat(follow_symlinks=False)
                if (st.st_mtime >= cutoff or st.st_dev != device or st.st_uid != os.getuid()
                        or child.name in {".git", ".svn", ".hg", "Cargo.toml", "Package.swift"}):
                    return None
                if stat.S_ISDIR(st.st_mode):
                    stack.append(child.path)
                elif not (stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)):
                    return None
                total += st.st_blocks * 512
    return total


def sweep(root, kind, days, apply, report=print):
    cutoff = time.time() - days * 86400
    devices = paired() if kind == "devices" else set()
    tools, paths = activity()
    if tools:
        report(f"skip {kind}: running {sorted(tools)}")
        return 0
    total = 0
    for folder, parts in candidates(root, kind, devices, cutoff):
        if os.fsencode(folder) in paths:
            report(f"busy {folder}")
            continue
        parent = folder.stat()
        for part in parts:
            before = part.stat()
            if before.st_mtime >= cutoff:
                continue
            size = inspect(part, cutoff)
            if not size:
                continue
            if apply:
                tools, paths = activity()
                if tools:
                    report(f"stop {kind}: running {sorted(tools)}")
                    return total
                if (os.fsencode(folder) in paths or not owned(part) or parent.st_mtime_ns != folder.stat().st_mtime_ns
                        or not os.path.samestat(before, part.stat()) or part.stat().st_mtime_ns != before.st_mtime_ns):
                    report(f"changed or busy {part}")
                    continue
                shutil.rmtree(part)
                if part != folder:
                    parent = folder.stat()
            total += size
            report(f"{'removed' if apply else 'preview'} {size / GIB:.3f} GiB {part}")
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--only", choices=["derived", "devices"])
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("run as the developer, without sudo")
    base = Path.home() / "Library/Developer/Xcode"
    for kind, name, days in [("derived", "DerivedData", 14), ("devices", "iOS DeviceSupport", 90)]:
        if not args.only or args.only == kind:
            amount = sweep(base / name, kind, days, args.apply)
            print(f"{kind}: {amount / GIB:.2f} GiB")


if __name__ == "__main__":
    main()
