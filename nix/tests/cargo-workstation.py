"""Pass the candidate system's sw/bin and Home Manager Cargo config paths."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

maintenance = runpy.run_path(str(Path(__file__).resolve().parents[1] / "modules/darwin/cargo_maintenance.py"))
bin_dir, config = map(Path, sys.argv[1:3])


def exercise(home, version):
    env = dict(HOME=str(home), PATH=f"{bin_dir}:/usr/bin:/bin:/usr/sbin:/sbin",
               CARGO_HOME=str(home / ".cargo"), RUSTUP_HOME=str(Path.home() / ".rustup"),
               TMPDIR=str(home), RUSTUP_TOOLCHAIN=version)
    (home / ".cargo").mkdir()
    caches = home / "Library/Caches"
    (home / "Developer").mkdir()
    root = home / ".cargo/workstation-build"
    project = home / "Developer/demo"
    dep = home / "dep"
    for folder in (project, dep):
        (folder / "src").mkdir(parents=True)
        (folder / "Cargo.toml").write_text(f'[package]\nname="{folder.name}"\nversion="0.1.0"\nedition="2021"\n')
    (dep / "src/lib.rs").write_text("pub fn answer() -> u32 { 42 }")
    (project / "src/main.rs").write_text("fn main() { assert_eq!(dep::answer(), 42); }")
    with (project / "Cargo.toml").open("a") as out:
        out.write('[dependencies]\ndep={path="../../dep"}\n')

    def call(*cmd, **extra):
        return subprocess.check_output(cmd, cwd=project, env={**env, **extra},
                                       text=True, stderr=subprocess.STDOUT, timeout=60)

    def build(*args, **extra):
        return call("cargo", "build", "--offline", "-v", *args, **extra)

    def stats():
        result = json.loads(call("sccache", "--show-stats", "--stats-format=json"))
        return sum(result["stats"]["cache_hits"]["counts"].values())

    def clean(apply, pressure=True):
        args = SimpleNamespace(budget=1, pressure_hours=24, days=14, scratch_days=3,
                               orphan_hours=24, immediate_orphans_over_budget=False, apply=apply)
        total = 2**31 if pressure else 0
        assert not maintenance["cache_run"](root, total, args, print)[1]

    def age():
        for item in [*t.rglob("*"), t]:
            old = time.time() - 2 * 86400
            os.utime(item, (old, old))

    # Verify workspace crates use line-tables-only and dependencies strip debuginfo.
    base = build(CARGO_TARGET_DIR=str(home / "base"), RUSTC_WRAPPER="")
    shutil.copyfile(config, home / ".cargo/config.toml")
    debug = build(CARGO_TARGET_DIR=str(home / "debug"), RUSTC_WRAPPER="")
    for crate in ("dep", "demo"):
        base_line = next(l for l in base.splitlines() if f"--crate-name {crate} " in l)
        assert "debuginfo=2" in base_line or "debuginfo=full" in base_line, base_line
        debug_line = next(l for l in debug.splitlines() if f"--crate-name {crate} " in l)
        if crate == "demo":
            assert "debuginfo=line-tables-only" in debug_line, debug_line
        else:
            assert "debuginfo=" not in debug_line, debug_line
    assert not root.exists()
    local = project / ".cargo/config.toml"
    local.parent.mkdir()
    local.write_text(f'[build]\nbuild-dir="{home}/custom"\n')
    build(RUSTC_WRAPPER="")
    assert (home / "custom/debug/build").is_dir() and not root.exists()
    local.unlink()
    # The disabled builds above must leave a fresh HOME untouched.
    assert not caches.exists()
    custom = dict(SCCACHE_SERVER_UDS=str(home / "custom.sock"), SCCACHE_DIR=str(home / "cache"))
    try:
        call("sccache", "--start-server", **custom)
        assert (home / "custom.sock").is_socket() and not caches.exists()
    finally:
        if (home / "custom.sock").is_socket():
            call("sccache", "--stop-server", **custom)
    try:
        build("--target-dir", str(home / "A"), CARGO_INCREMENTAL="0")
        assert (caches / "cargo-sccache.sock").is_socket()
        assert (caches / "cargo-sccache").is_dir()
        hits = stats()
        build("--target-dir", str(home / "B"), CARGO_INCREMENTAL="0")
        assert stats() > hits
        print(version, "sccache hits", stats(), call("sccache", "--show-stats").splitlines()[-3:])
        assert not root.exists()
        build()
        t, = maintenance["central_targets"](root)
        assert maintenance["workspace_for"](root, t) == project
        assert "Fresh demo" in build()
        meta = json.loads(call("cargo", "+" + version, "--offline", "metadata",
                               "--no-deps", "--format-version=1"))
        assert Path(meta["build_directory"]) == t
        call("cargo", "test", "--offline", "--no-run")
        call("cargo", "clippy", "--offline", "--quiet")
        assert (t / "debug/.cargo-build-lock").exists()
        assert not (t / "debug/.cargo-lock").exists()
        assert (project / "target/debug/demo").exists()
        for leaked in ("build", "incremental", ".fingerprint", "deps"):
            assert not (project / "target/debug" / leaked).exists(), f"clippy leaked target/debug/{leaked}"
        clean(True)
        (project / "build.rs").write_text("""
fn main() {
    if std::env::var_os("HOLD").is_some() {
        std::fs::write("busy", "").unwrap();
        while !std::path::Path::new("resume").exists() { std::thread::yield_now(); }
    }
}
""")
        proc = subprocess.Popen(["cargo", "build", "--offline", "-q"], cwd=project,
                                env=dict(env, HOLD="1", RUSTC_WRAPPER=""))
        try:
            deadline = time.monotonic() + 30
            while not (project / "busy").exists():
                assert proc.poll() is None and time.monotonic() < deadline
                time.sleep(0.05)
            age()
            clean(True)
            assert any(maintenance["groups"](t / "debug"))
            build(CARGO_TARGET_DIR=str(home / "isolated"), RUSTC_WRAPPER="")
            assert (home / "isolated/debug/build").is_dir() and proc.poll() is None
            build(CARGO_TARGET_DIR=str(home / "final"), CARGO_BUILD_BUILD_DIR=str(home / "explicit"),
                  RUSTC_WRAPPER="")
            assert (home / "explicit/debug/build").is_dir()
        finally:
            (project / "resume").touch()
            assert proc.wait(timeout=30) == 0
        age()
        clean(False)
        record, = (root / "index").glob("*.json")
        record.rename(home / "index-backup")
        clean(True)
        assert any(maintenance["groups"](t / "debug"))
        (home / "index-backup").rename(record)
        clean(True, False)
        assert any(maintenance["groups"](t / "debug"))
        clean(True)
        assert not list(maintenance["groups"](t / "debug"))
        build()
        call(str(project / "target/debug/demo"))
        age()
        project.rename(home / "gone")
        project = home / "gone"
        moved = json.loads(call("cargo", "metadata", "--offline", "--no-deps", "--format-version=1"))
        assert Path(moved["build_directory"]) != t
        clean(True, False)
        assert not list(maintenance["groups"](t / "debug"))
        print(version, "parallel isolation, retention, budget, rebuild and orphan OK")
    finally:
        if (home / "Library/Caches/cargo-sccache.sock").exists():
            subprocess.run(["sccache", "--stop-server"], env=env, stdout=subprocess.DEVNULL)


for version in sys.argv[3:] or ["stable"]:
    with tempfile.TemporaryDirectory(dir="/private/tmp") as folder:
        exercise(Path(folder), version)
