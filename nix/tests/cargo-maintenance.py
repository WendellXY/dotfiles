"""Integration test. All writes and cleanup happen under a temporary home."""
import argparse
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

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
        # Exercise the scratch lock even if process discovery misses this build.
        mod = runpy.run_path(str(script))
        sweep = mod["scratch_sweep"]
        with patch.dict(sweep.__globals__, busy=lambda task: False):
            try:
                sweep(project.resolve(), target.resolve(), time.time() + 3600, True)
            except BlockingIOError:
                pass
            else:
                raise AssertionError("active Cargo profile was not locked")
        assert unit.exists()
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
    from types import SimpleNamespace

    mod = runpy.run_path(str(script))
    run = mod["cache_run"]
    tmp = home / "tmp"
    trees = home / "trees"
    args = SimpleNamespace(days=14, scratch_days=3, pressure_hours=24, budget=250, apply=False)

    def check():
        assert not run(home / "central", 0, args, print, mod["tasks"](tmp, trees))[1]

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
    (other.parents[2] / "CACHEDIR.TAG").write_text("not Cargo")
    age(tmp / "unrelated.abc123")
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



def pressure(home):
    from types import SimpleNamespace

    m = runpy.run_path(str(script))
    run = m["cache_run"]
    tmp = home / "tmp"
    trees = home / "trees"
    central = home / "central"
    args = SimpleNamespace(days=14, scratch_days=1, budget=1, pressure_hours=6, apply=True)

    def cache(task, hours, marker=".cargo-lock"):
        t = task / "target"
        group = t / "debug/incremental/demo-123456789abc"
        group.mkdir(parents=True)
        (group / "s-1.lock").write_bytes(b"test" * 4096)
        (t / "debug" / marker).touch()
        (t / "CACHEDIR.TAG").write_bytes(m["TAG"])
        manifest = t / "package/demo/Cargo.toml"
        manifest.parent.mkdir(parents=True)
        manifest.touch()
        stamp = time.time() - hours * 3600
        for path in [*task.rglob("*"), task]:
            os.utime(path, (stamp, stamp))
        return group

    def check(total=0):
        return run(central, total, args, print, m["tasks"](tmp, trees))

    codex = home / "Documents/Codex/2026-10-12/task"
    gemini = home / ".gemini/antigravity-cli/brain/session/scratch"
    for agent in (codex, gemini):
        cache(agent, 96)
    cache(gemini.parent / "notes", 96)
    (gemini.parents[1] / "linked").symlink_to(codex, target_is_directory=True)
    assert set(m["agent_tasks"](home)) == {(gemini, True)}
    oldest = cache(tmp / "sins-s47.random", 12)
    newer = cache(tmp / "arbitrary", 8, ".cargo-build-lock")
    recent = cache(tmp / "recent", 5)
    worktree = cache(trees / "project/tree", 48)
    warm_worktree = cache(trees / "project/warm", 5)
    (worktree.parents[1] / "demo").write_bytes(b"bin")
    external = cache(home / "outside", 100)
    (tmp / "linked").symlink_to(home / "outside", target_is_directory=True)
    # A tagged directory without Cargo locks is never sufficient.
    invalid = cache(tmp / "invalid", 100)
    (invalid.parents[1] / ".cargo-lock").unlink()
    age(tmp / "invalid")
    assert list(m["scratch_targets"](tmp / "invalid")) == []
    assert list(m["scratch_targets"](tmp / "sins-s47.random")) == [oldest.parents[2]]
    # Hold the task open outside its target without taking any Cargo locks.
    with subprocess.Popen(["/bin/cat"], cwd=oldest.parents[3], stdin=subprocess.PIPE) as proc:
        assert m["busy"](oldest.parents[3])
        assert not m["scratch_sweep"](oldest.parents[3], oldest.parents[2], time.time(), True)
        assert oldest.exists()
    with patch.dict(run.__globals__, busy=lambda task: False):
        # Check independent normal expiry below budget.
        expired = cache(tmp / "old", 25)
        baseline, failed = check()
        assert not failed and oldest.exists() and newer.exists() and not expired.exists()
        # Central bytes alone tip the combined inventory over budget.
        shard = central / "aa" / ("b" * 14)
        shard.mkdir(parents=True)
        (shard / ".rustc_info.json").write_bytes(b"x" * 4096)
        (shard / "CACHEDIR.TAG").write_bytes(m["TAG"])
        extra = m["GIB"] - baseline
        args.apply = False
        assert check(extra)[0] > m["GIB"] and oldest.exists()
        args.apply = True
        assert check(extra)[0] <= m["GIB"]
        assert not oldest.exists() and newer.exists() and worktree.exists()
        assert (oldest.parents[2] / "package/demo/Cargo.toml").exists()
        args.scratch_days, args.pressure_hours = 3, 24
        check(m["GIB"])
        assert newer.exists() and not worktree.exists() and (worktree.parents[1] / "demo").exists()
        assert warm_worktree.exists()
        args.scratch_days, args.pressure_hours = 1, 6
        check(m["GIB"])
        assert not newer.exists() and recent.exists() and warm_worktree.exists()
        assert external.exists() and invalid.exists()
        assert not check()[1]
    print("discovery, pressure, oldest first, task activity and isolation OK")


def orphan_policy(home):
    import json
    from types import SimpleNamespace

    m = runpy.run_path(str(script))
    run = m["cache_run"]
    root = home / "central"
    (root / "index").mkdir(parents=True)
    workspace = home / "removed"
    args = SimpleNamespace(days=14, scratch_days=1, pressure_hours=6, budget=1,
                           orphan_hours=1, immediate_orphans_over_budget=True, apply=True)

    def fixture(key, minutes):
        t = root / "aa" / key
        group = t / "debug/incremental/demo-123456789abc"
        group.mkdir(parents=True)
        (group / "s-1.lock").write_bytes(b"x" * 65536)
        (t / "debug/.cargo-build-lock").touch()
        (t / "CACHEDIR.TAG").write_bytes(m["TAG"])
        (t / ".rustc_info.json").touch()
        record = root / "index" / ("aa" + key + ".json")
        record.write_text(json.dumps(str(workspace)))
        stamp = time.time() - minutes * 60
        for path in [*t.rglob("*"), t]:
            os.utime(path, (stamp, stamp))
        return group, record

    def check(total=0):
        amount, failed = run(root, total, args, lambda line: None)
        assert not failed
        return amount

    budget = m["GIB"]
    group, record = fixture("a" * 14, 40)
    with patch.dict(run.__globals__, busy=lambda _: False):
        check()
        assert group.exists()
        args.apply = False
        check(budget)
        assert group.exists()
        args.apply = True
        with (group.parents[1] / ".cargo-build-lock").open() as lock:
            m["fcntl"].flock(lock, m["fcntl"].LOCK_EX)
            check(budget)
            assert group.exists()
        with patch.dict(run.__globals__, busy=lambda _: True):
            check(budget)
            assert group.exists()

        def recreate(_):
            workspace.mkdir(exist_ok=True)
            return False

        with patch.dict(run.__globals__, busy=recreate):
            check(budget)
            assert group.exists()
        check(budget)
        assert group.exists()
        workspace.rmdir()

        def remap(_):
            record.write_text(json.dumps(str(home / "other")))
            return False

        with patch.dict(run.__globals__, busy=remap):
            check(budget)
            assert group.exists()
        record.unlink()
        check(budget)
        assert group.exists()
        record.write_text(json.dumps(str(workspace)))
        second, _ = fixture("b" * 14, 20)
        baseline = check()
        assert check(budget - baseline + 1) <= budget
        assert not group.exists() and not group.parents[2].exists() and not record.exists()
        assert second.exists()
        dangling_old = root / "index" / ("ff" + "1" * 14 + ".json")
        dangling_old.write_text(json.dumps(str(workspace)))
        old_ts = time.time() - 7200
        os.utime(dangling_old, (old_ts, old_ts))
        dangling_new = root / "index" / ("ff" + "2" * 14 + ".json")
        dangling_new.write_text(json.dumps(str(workspace)))
        old_group, _ = fixture("c" * 14, 70)
        args.orphan_hours, args.immediate_orphans_over_budget = 24, False
        check(budget)
        assert old_group.exists() and second.exists()
        assert not dangling_old.exists() and dangling_new.exists()
        args.orphan_hours, args.immediate_orphans_over_budget = 1, True
        check()
        assert not old_group.exists() and not old_group.parents[2].exists() and second.exists()
        check(budget)
        assert not second.exists() and not second.parents[2].exists()
    print("orphan windows, pressure recovery, locks, mapping and recreation OK")


def compact_policy(home):
    import json
    from types import SimpleNamespace

    m = runpy.run_path(str(script))
    run = m["cache_run"]
    root = home / "central"
    (root / "index").mkdir(parents=True)
    workspace = home / "active"
    workspace.mkdir()
    key = "a" * 14
    t = root / "aa" / key
    debug = t / "debug"
    debug.mkdir(parents=True)
    (debug / ".cargo-build-lock").touch()
    (t / "CACHEDIR.TAG").write_bytes(m["TAG"])
    (t / ".rustc_info.json").touch()
    record = root / "index" / ("aa" + key + ".json")
    record.write_text(json.dumps(str(workspace)))

    def make_unit(crate, h, stem, minutes_ago):
        unit = debug / "build" / crate / h
        (unit / "fingerprint").mkdir(parents=True)
        (unit / "out").mkdir(parents=True)
        (unit / "out" / f"{stem}-{h}").write_bytes(b"x" * 65536)
        (unit / "out" / f"{stem}-{h}.d").touch()
        (unit / "out" / f"{stem}-{h}.cgu{h[-4:]}.0a1b2c.rcgu.o").write_bytes(b"o" * 4096)
        stamp = time.time() - minutes_ago * 60
        for p in [*unit.rglob("*"), unit]:
            os.utime(p, (stamp, stamp))
        return unit

    def make_inc(crate, suffix, minutes_ago):
        d = debug / "incremental" / f"{crate}-{suffix}"
        d.mkdir(parents=True)
        (d / "s-1.lock").write_bytes(b"x" * 65536)
        stamp = time.time() - minutes_ago * 60
        for p in [*d.rglob("*"), d]:
            os.utime(p, (stamp, stamp))
        return d

    # 4 versions of the same test binary + 1 distinct binary + 3 incremental dirs
    u_old1 = make_unit("demo", "0000000000000001", "personal", 120)
    u_old2 = make_unit("demo", "0000000000000002", "personal", 90)
    u_keep1 = make_unit("demo", "0000000000000003", "personal", 30)
    u_keep2 = make_unit("demo", "0000000000000004", "personal", 5)
    u_other = make_unit("demo", "0000000000000005", "other", 180)
    inc_old = make_inc("demo", "000000000001", 120)
    inc_keep1 = make_inc("demo", "000000000002", 30)
    inc_keep2 = make_inc("demo", "000000000003", 5)

    args = SimpleNamespace(days=14, scratch_days=1, pressure_hours=6, budget=1,
                           orphan_hours=1, immediate_orphans_over_budget=True, apply=True)
    budget = m["GIB"]

    with patch.dict(run.__globals__, busy=lambda _: False):
        # Below budget: nothing compacted.
        assert not run(root, 0, args, lambda _: None)[1]
        assert u_old1.exists() and u_old2.exists() and inc_old.exists()
        # Over budget but preview only: nothing deleted.
        args.apply = False
        assert not run(root, budget, args, lambda _: None)[1]
        assert u_old1.exists() and u_old2.exists() and inc_old.exists()
        # Over budget and locked: skipped safely.
        args.apply = True
        with (debug / ".cargo-build-lock").open() as lock:
            m["fcntl"].flock(lock, m["fcntl"].LOCK_EX)
            assert not run(root, budget, args, lambda _: None)[1]
            assert u_old1.exists() and inc_old.exists()
        # Over budget and target busy: skipped safely.
        with patch.dict(run.__globals__, busy=lambda path: path == t):
            assert not run(root, budget, args, lambda _: None)[1]
            assert u_old1.exists() and inc_old.exists()
        # Over budget with workspace busy (e.g. idle shell/editor) but target idle and unlocked:
        # still compacts superseded units/incremental dirs while keeping newest 2 warm.
        with patch.dict(run.__globals__, busy=lambda path: path == workspace):
            assert not run(root, budget, args, lambda _: None)[1]
        assert not u_old1.exists() and not u_old2.exists() and not inc_old.exists()
        assert u_keep1.exists() and u_keep2.exists() and u_other.exists()
        assert inc_keep1.exists() and inc_keep2.exists()
    print("active central per-unit compaction OK")


def sccache_policy(home):
    from types import SimpleNamespace

    m = runpy.run_path(str(script))
    run = m["cache_run"]
    tmp = home / "tmp"
    trees = home / "trees"
    args = SimpleNamespace(days=14, scratch_days=1, pressure_hours=6, budget=1,
                           orphan_hours=1, immediate_orphans_over_budget=True, apply=True)

    def make_sccache(parent, hours, *, extra_file=None):
        cache = parent / "sccache"
        shard = cache / "0" / "a"
        shard.mkdir(parents=True)
        entry = shard / ("a" * 32)
        entry.write_bytes(b"z" * 65536)
        pre = cache / "preprocessor" / "1" / "b"
        pre.mkdir(parents=True)
        (pre / ("b" * 32)).write_bytes(b"p" * 4096)
        if extra_file:
            (cache / extra_file).write_text("not sccache")
        stamp = time.time() - hours * 3600
        for p in [*parent.rglob("*"), parent]:
            os.utime(p, (stamp, stamp))
        return cache, entry

    stale_task = tmp / f"claude-{os.getuid()}/s/999/scratchpad"
    stale_cache, stale_entry = make_sccache(stale_task, 12)
    recent_task = tmp / f"claude-{os.getuid()}/s/998/scratchpad"
    _, recent_entry = make_sccache(recent_task, 2)
    invalid_task = tmp / "invalid-sccache"
    _, invalid_entry = make_sccache(invalid_task, 48, extra_file="README.txt")
    tree_task = trees / "proj/wt"
    _, tree_entry = make_sccache(tree_task, 48)

    with patch.dict(run.__globals__, busy=lambda _: False):
        # Under budget (12h < 24h): nothing cleaned yet.
        assert not run(home / "central", 0, args, lambda _: None, m["tasks"](tmp, trees))[1]
        assert stale_entry.exists() and recent_entry.exists()
        # Over budget (12h > 6h) but busy: skipped.
        with patch.dict(run.__globals__, busy=lambda _: True):
            assert not run(home / "central", m["GIB"], args, lambda _: None, m["tasks"](tmp, trees))[1]
            assert stale_entry.exists()
        # Over budget and idle: cleans stale temporary sccache shards only.
        assert not run(home / "central", m["GIB"], args, lambda _: None, m["tasks"](tmp, trees))[1]
        assert not stale_entry.exists() and stale_cache.exists()
        assert recent_entry.exists() and invalid_entry.exists() and tree_entry.exists()
    print("temporary scratchpad sccache cleanup OK")


def tier2_and_workspace_busy(home):
    import json
    from types import SimpleNamespace

    m = runpy.run_path(str(script))
    run = m["cache_run"]
    root = home / "central"
    (root / "index").mkdir(parents=True)
    args = SimpleNamespace(days=14, scratch_days=1, pressure_hours=6, budget=1,
                           orphan_hours=1, immediate_orphans_over_budget=True, apply=True)
    budget = m["GIB"]

    def make_central(key, ws_name, unit_hours, inc_hours):
        ws = home / ws_name
        ws.mkdir(exist_ok=True)
        t = root / "bb" / key
        debug = t / "debug"
        debug.mkdir(parents=True)
        (debug / ".cargo-build-lock").touch()
        (t / "CACHEDIR.TAG").write_bytes(m["TAG"])
        (t / ".rustc_info.json").touch()
        (root / "index" / ("bb" + key + ".json")).write_text(json.dumps(str(ws)))
        unit = debug / "build/demo/0000000000000001"
        (unit / "fingerprint").mkdir(parents=True)
        (unit / "out").mkdir(parents=True)
        (unit / "out/demo-0000000000000001").write_bytes(b"u" * 65536)
        inc = debug / "incremental/demo-000000000001"
        inc.mkdir(parents=True)
        (inc / "s-1.lock").write_bytes(b"i" * 65536)
        u_ts = time.time() - unit_hours * 3600
        i_ts = time.time() - inc_hours * 3600
        for p in [*unit.rglob("*"), unit]:
            os.utime(p, (u_ts, u_ts))
        for p in [*inc.rglob("*"), inc]:
            os.utime(p, (i_ts, i_ts))
        latest_ts = max(u_ts, i_ts)
        for p in (debug / "build/demo", debug / "build", debug / "incremental",
                  debug / ".cargo-build-lock", debug, t / "CACHEDIR.TAG", t / ".rustc_info.json", t):
            os.utime(p, (latest_ts, latest_ts))
        return t, ws, unit, inc

    # 1. Idle >24h central target is swept even if workspace has an idle shell/daemon,
    #    but still protected if the target itself is busy.
    t_idle, ws_idle, u_idle, i_idle = make_central("1" * 14, "ws-idle", 30, 30)
    with patch.dict(run.__globals__, busy=lambda path: path == t_idle):
        assert not run(root, budget, args, lambda _: None)[1]
        assert u_idle.exists() and i_idle.exists()
    with patch.dict(run.__globals__, busy=lambda path: path == ws_idle):
        assert not run(root, budget, args, lambda _: None)[1]
        assert not u_idle.exists() and not i_idle.exists()

    # 2. Tier 2: sheds >=pressure_hours incremental first (stopping if back under budget),
    #    then >=pressure_hours build units, while leaving <pressure_hours active caches warm.
    t_mid, _, u_mid, i_mid = make_central("2" * 14, "ws-mid", 10, 10)
    t_hot, _, u_hot, i_hot = make_central("3" * 14, "ws-hot", 2, 2)
    with patch.dict(run.__globals__, busy=lambda _: False):
        baseline, failed = run(root, 0, args, lambda _: None)
        assert not failed and u_mid.exists() and i_mid.exists() and u_hot.exists() and i_hot.exists()
        # Just barely over budget: dropping i_mid alone brings total <= budget, keeping u_mid warm.
        assert run(root, budget - baseline + 1024, args, lambda _: None)[0] <= budget
        assert not i_mid.exists() and u_mid.exists() and u_hot.exists() and i_hot.exists()
        # Still heavily over budget: drops u_mid (>=6h), keeps t_hot (<6h) untouched.
        assert not run(root, budget, args, lambda _: None)[1]
        assert not u_mid.exists() and u_hot.exists() and i_hot.exists()

    # 3. Project target with fresh final binary still sweeps leaked >24h build/incremental under pressure.
    proj_target = home / "Developer/proj/target"
    proj_debug = proj_target / "debug"
    proj_unit = proj_debug / "build/demo/0000000000000002"
    (proj_unit / "fingerprint").mkdir(parents=True)
    (proj_unit / "out").mkdir(parents=True)
    (proj_unit / "out/demo-0000000000000002").write_bytes(b"p" * 65536)
    (proj_debug / ".cargo-lock").touch()
    (proj_target / "CACHEDIR.TAG").write_bytes(m["TAG"])
    old_ts = time.time() - 30 * 3600
    for p in [*proj_target.rglob("*"), proj_target]:
        os.utime(p, (old_ts, old_ts))
    # Touch final binary recently (5m ago).
    binary = proj_debug / "demo"
    binary.write_bytes(b"elf")
    recent_ts = time.time() - 300
    os.utime(binary, (recent_ts, recent_ts))
    os.utime(proj_debug, (recent_ts, recent_ts))
    before, _, artifact_latest = m["_scan_target_details"](proj_target)
    assert artifact_latest < time.time() - 24 * 3600
    with patch.dict(run.__globals__, busy=lambda _: False):
        assert not run(root, budget, args, lambda _: None,
                       project_targets=[(proj_target, before, artifact_latest)])[1]
    assert not proj_unit.exists() and binary.exists()
    print("tier-2 pressure, workspace busy and project artifact sweep OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--unit", action="store_true", help="Run only sandbox-safe unit tests")
    parser.add_argument("--script", type=Path, default=script, help="Path to cargo_maintenance.py")
    parser.add_argument("versions", nargs="*", help="Rustup toolchains for integration tests")
    cli = parser.parse_args()
    script = cli.script.resolve()
    with tempfile.TemporaryDirectory() as temp:
        scratch(Path(temp).resolve())
    with tempfile.TemporaryDirectory() as temp:
        pressure(Path(temp).resolve())
    with tempfile.TemporaryDirectory() as temp:
        orphan_policy(Path(temp).resolve())
    with tempfile.TemporaryDirectory() as temp:
        compact_policy(Path(temp).resolve())
    with tempfile.TemporaryDirectory() as temp:
        sccache_policy(Path(temp).resolve())
    with tempfile.TemporaryDirectory() as temp:
        tier2_and_workspace_busy(Path(temp).resolve())
    if not cli.unit:
        for version in cli.versions or ["stable"]:
            with tempfile.TemporaryDirectory() as temp:
                exercise(version, Path(temp))
