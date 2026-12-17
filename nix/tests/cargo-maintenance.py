"""Integration test. All writes and cleanup happen under a temporary home."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

script = Path(__file__).resolve().parents[1] / "modules/darwin/cargo_maintenance.py"
old = time.time() - 16 * 86400


def age(path):
    for item in [*path.rglob("*"), path]:
        os.utime(item, (old, old), follow_symlinks=False)


def exercise(version, home):
    project = home / "Developer/.worktrees/demo"
    project.mkdir(parents=True)
    cargo = ["cargo", "+" + version, "build", "--offline", "-q"]
    (project / "Cargo.toml").write_text('[package]\nname="demo"\nversion="0.1.0"\nedition="2021"\n')
    (project / "src").mkdir()
    (project / "src/main.rs").write_text("fn main() {}")
    target = project / "target"
    build_env = dict(os.environ, CARGO_TARGET_DIR=str(target), CARGO_BUILD_BUILD_DIR=str(target), RUSTC_WRAPPER="")
    debug = target / "debug"
    logs = home / "Library/Logs/CargoMaintenance"

    def check(*args):
        return subprocess.check_output(
            [sys.executable, "-I", str(script), "--days", "14", "--budget", "150",
             "--reserve", "1000000", "--logs", "30", *args],
            env={**os.environ, "HOME": str(home)}, text=True)

    subprocess.run(cargo, cwd=project, env=build_env, check=True)
    assert "0 eligible groups" in check("--apply")
    assert "WARNING" in check()
    (logs / "2000-01-01.log").touch()
    age(target)
    unit = next(debug.glob(".fingerprint/demo-*"), None) or next((debug / "build/demo").iterdir())
    assert "0 eligible groups" not in check() and unit.exists()
    sentinel = unit / "Cargo.toml"
    sentinel.touch()
    age(target)
    check("--apply")
    assert sentinel.exists()
    sentinel.unlink()
    age(target)
    # Use a separate Cargo process, not a simulated lock.
    (project / "build.rs").write_text("""
        fn main() {
            std::fs::write("busy", "").unwrap();
            for _ in 0..400 {
                if std::path::Path::new("resume").exists() { return; }
                std::thread::sleep(std::time::Duration::from_millis(50));
            }
            panic!("test timeout")
        }
    """)
    proc = subprocess.Popen(cargo, cwd=project, env=build_env)
    try:
        deadline = time.monotonic() + 30
        while not (project / "busy").exists():
            assert proc.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
        assert "busy, skipped" in check("--apply") and unit.exists()
    finally:
        (project / "resume").touch()
        assert proc.wait(timeout=30) == 0
    assert not (logs / "2000-01-01.log").exists()
    age(target)
    (target / "CACHEDIR.TAG").rename(target / "saved")
    check("--apply")
    assert unit.exists()
    (target / "saved").rename(target / "CACHEDIR.TAG")
    outside = home / "outside"
    target.rename(outside)
    target.symlink_to(outside)
    check("--apply")
    assert unit.exists()
    target.unlink()
    outside.rename(target)
    (debug / "keep.txt").write_text("untouched")
    age(target)
    print(version, check("--apply").strip())
    assert not unit.exists() and (debug / "demo").exists() and (debug / "keep.txt").exists()
    subprocess.run(cargo, cwd=project, env=build_env, check=True)
    assert any(debug.glob(".fingerprint/demo-*")) or any((debug / "build/demo").glob("*/fingerprint"))
    subprocess.run([debug / "demo"], check=True)
    print(version, "rebuild OK")


def scratch(home):
    import runpy
    from types import SimpleNamespace
    from unittest.mock import patch

    mod = runpy.run_path(str(script))
    run = mod["scratch_run"]
    tmp = home / "tmp"
    trees = home / "trees"
    args = SimpleNamespace(days=14, scratch_days=3, apply=False)

    def check():
        assert not run(tmp, trees, args, print)[1]

    def fixture(task):
        target = task / "custom-output"
        group = target / "debug/incremental/demo-123456789abc"
        group.mkdir(parents=True)
        (group / "s-1.lock").touch()
        (target / "debug/.cargo-lock").touch()
        (target / ".rustc_info.json").touch()
        (target / "CACHEDIR.TAG").write_bytes(mod["TAG"])
        age(task)
        four = time.time() - 4 * 86400
        os.utime(task, (four, four))
        return group

    task = tmp / "senate-test.abc123"
    group = fixture(task)
    other = fixture(tmp / "unrelated.abc123")
    tree = fixture(trees / "senate/branch")
    custom = fixture(tmp / f"claude-{os.getuid()}/s/123/scratchpad")
    with patch.dict(run.__globals__, busy=lambda task: False):
        check()
        assert group.exists()
        args.apply = True
        with (group.parents[1] / ".cargo-lock").open() as lock:
            mod["fcntl"].flock(lock, mod["fcntl"].LOCK_EX)
            check()
            assert group.exists() and not custom.exists() and tree.exists()
        os.utime(group, None)
        check()
        assert group.exists()
        age(task)
        with patch.dict(run.__globals__, busy=lambda task: True):
            check()
            assert group.exists()
        check()
        assert not group.exists() and other.exists() and tree.exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        scratch(Path(temp).resolve())
    for version in sys.argv[1:] or ["stable"]:
        with tempfile.TemporaryDirectory() as temp:
            exercise(version, Path(temp))
