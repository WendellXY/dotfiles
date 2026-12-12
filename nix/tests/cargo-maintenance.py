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
    debug = target / "debug"
    logs = home / "Library/Logs/CargoMaintenance"

    def check(*args):
        return subprocess.check_output(
            [sys.executable, "-I", str(script), "--days", "14", "--budget", "150",
             "--reserve", "1000000", "--logs", "30", *args],
            env={**os.environ, "HOME": str(home)}, text=True)

    subprocess.run(cargo, cwd=project, check=True)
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
    proc = subprocess.Popen(cargo, cwd=project)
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
    subprocess.run(cargo, cwd=project, check=True)
    assert any(debug.glob(".fingerprint/demo-*")) or any((debug / "build/demo").glob("*/fingerprint"))
    subprocess.run([debug / "demo"], check=True)
    print(version, "rebuild OK")


if __name__ == "__main__":
    for version in sys.argv[1:] or ["stable"]:
        with tempfile.TemporaryDirectory() as temp:
            exercise(version, Path(temp))
