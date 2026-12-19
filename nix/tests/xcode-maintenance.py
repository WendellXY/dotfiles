"""Exercise Xcode cleanup against synthetic files without invoking device tools."""
from pathlib import Path
import os
import plistlib
import runpy
import sys
import tempfile
from unittest.mock import patch

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "modules/darwin/xcode_maintenance.py"
sweep = runpy.run_path(str(source))["sweep"]


def age(path):
    for item in [*path.rglob("*"), path]:
        os.utime(item, (1, 1), follow_symlinks=False)


with tempfile.TemporaryDirectory() as temp:
    base = Path(temp).resolve()
    root = base / "DerivedData"
    app = root / ("Demo-" + "a" * 28)
    for name in ("Logs", "Build", "Index.noindex", "SourcePackages", "TestResults"):
        (app / name).mkdir(parents=True)
        (app / name / "payload").write_bytes(b"x" * 8192)
    outside = base / "Archives"
    outside.mkdir()
    (outside / "keep").touch()
    (app / "SymbolCache").symlink_to(outside, target_is_directory=True)
    (app / "Build/link").symlink_to(outside)
    idle = (set(), b"")
    busy = (set(), os.fsencode(app / "Build/payload"))
    age(root)

    def run(apply=True):
        return sweep(root, "derived", 14, apply, lambda msg: None)

    with patch.dict(sweep.__globals__, activity=lambda: idle):
        assert run(False) > 0 and (app / "Build").exists()
        os.utime(app / "Build/payload", None)
        (app / "Index.noindex/.git").mkdir()
        assert run() == 0
        (app / "Index.noindex/.git").rmdir()
        age(root)
    with patch.dict(sweep.__globals__, activity=lambda: ({"xcodebuild"}, b"")):
        assert run() == 0
    events = iter([idle, busy, busy])
    with patch.dict(sweep.__globals__, activity=lambda: next(events)):
        assert run() == 0
    with patch.dict(sweep.__globals__, activity=lambda: idle):
        assert run() > 0 and run() == 0
        assert not (app / "Build").exists() and not (app / "Index.noindex").exists()
        assert all((app / n / "payload").exists() for n in ["Logs", "TestResults", "SourcePackages"])
        assert (outside / "keep").exists()

    devices = base / "iOS DeviceSupport"
    for version in ("18.1 (22A1)", "18.1 (22A2)", "26.1 (23B1)"):
        folder = devices / ("iPhone13,4 " + version)
        (folder / "Symbols").mkdir(parents=True)
        (folder / ".finalized").touch()
        (folder / "Info.plist").write_bytes(plistlib.dumps({"DateCollected": "old"}))
        (folder / "Symbols/symbol").write_bytes(b"x" * 8192)
    age(devices)
    with patch.dict(sweep.__globals__, paired=lambda: {("iPhone13,4", "22A1")}, activity=lambda: idle):
        assert sweep(devices, "devices", 90, True) > 0
        assert {p.name for p in devices.iterdir()} == {"iPhone13,4 18.1 (22A1)", "iPhone13,4 26.1 (23B1)"}
    print("Xcode preview, activity recheck, age, sources, symlinks, paired device and idempotence OK")
