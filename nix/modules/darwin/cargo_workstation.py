"""Select workstation defaults only for ordinary Cargo invocations."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

COMMANDS = set(
    "build b check c test t run r bench rustc rustdoc doc d clippy nextest zigbuild metadata clean fix tree".split()
)
EXTERNAL_COMMANDS = frozenset({"clippy", "nextest", "zigbuild"})
BUILD_DIR = "{cargo-cache-home}/workstation-build/{workspace-path-hash}"
BUILD = f'build.build-dir="{BUILD_DIR}"'


def custom_layout(home):
    # Project config has lower precedence than --config. Leave explicit
    # layouts and includes entirely to Cargo, including on cargo clean.
    cwd = Path.cwd()
    for folder in [cwd / ".cargo", *(p / ".cargo" for p in cwd.parents), home]:
        for name in ("config", "config.toml"):
            path = folder / name
            if not path.exists():
                continue
            if not path.is_file():
                return True
            try:
                with path.open("rb") as stream:
                    config = tomllib.load(stream)
                build = config.get("build", {})
                if ("include" in config or not isinstance(build, dict)
                        or "build-dir" in build or "target-dir" in build):
                    return True
            except (OSError, ValueError):
                return True
    return False


def remember(command, options, home):
    # Cargo owns the hash algorithm. Do not infer workspaces from depfiles.
    probe = command + ["metadata", "--no-deps", "--format-version=1", "--frozen"]
    for i, arg in enumerate(options):
        if arg.startswith("--manifest-path="):
            probe.append(arg)
        elif arg == "--manifest-path" and i + 1 < len(options):
            probe.extend(options[i:i + 2])
    try:
        data = json.loads(subprocess.check_output(probe, stderr=subprocess.DEVNULL))
        root = home / "workstation-build"
        key = Path(data["build_directory"]).relative_to(root)
        if not re.fullmatch("[0-9a-f]{2}/[0-9a-f]{14}", str(key)):
            return
        index = root / "index"
        if root.resolve() != root:
            return
        index.mkdir(parents=True, exist_ok=True)
        if index.resolve() != index:
            return
        record = index / ("".join(key.parts) + ".json")
        value = json.dumps(data["workspace_root"])
        if record.is_file() and not record.is_symlink() and record.read_text() == value:
            return
        with tempfile.NamedTemporaryFile(dir=index, mode="w", delete=False) as out:
            out.write(value)
        os.replace(out.name, record)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError):
        # An unknown mapping never authorizes early eviction.
        return


def main():
    cargo, *args = sys.argv[1:]
    base = [cargo]
    if args and args[0].startswith("+"):
        base.append(args.pop(0))
    opts = args[:args.index("--")] if "--" in args else args
    home = Path.home() / ".cargo"
    while opts and opts[0] in {"-v", "-vv", "--verbose", "-q", "--quiet", "--offline", "--locked", "--frozen"}:
        opts = opts[1:]
    if (opts and opts[0] in COMMANDS and os.getuid() != 0
            and Path(os.getenv("CARGO_HOME", home)) == home
            and home.resolve() == home and not custom_layout(home)
            and not any(k in os.environ for k in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR",
                                                  "CARGO_BUILD_BUILD_DIR"))
            and not any(a.split("=")[0] in {"--target-dir", "--config", "--build-dir"}
                        for a in opts)):
        base.extend(["--config", BUILD])
        if opts[0] not in {"metadata", "clean", "tree"}:
            remember(base, opts, home)
        if opts[0] in EXTERNAL_COMMANDS:
            # External subcommands (e.g. cargo-clippy, cargo-nextest) spawn a child
            # cargo process directly without forwarding the outer --config flag.
            os.environ["CARGO_BUILD_BUILD_DIR"] = BUILD_DIR
    os.execv(cargo, base + args)


if __name__ == "__main__":
    main()
