"""Build and verify an optional patch from the preceding official light release."""
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from launcher import light_update as light, updater


def generate(program: Path, output: Path, scratch: Path):
    data = light.installed_manifest(program)
    current = output / f"maamaru-update-v{data['version']}-{data['runtime']}.zip"
    try:
        with urllib.request.urlopen(f"https://api.github.com/repos/{updater.REPOSITORY}/releases/latest",
                                    timeout=30) as response:
            release = json.load(response)
        tag = release["tag_name"]
        asset = updater._select_asset(release, f"maamaru-update-{tag}-{data['runtime']}.zip")
        asset["kind"] = "light"
        previous = Path(updater.download_installer(asset, scratch)["path"])
    except (OSError, updater.UpdateError) as exc:
        print(f"::warning::没有可验证的同环境旧包，本次仅提供轻量和完整更新。{exc}")
        return
    patch = light.build_patch(previous, current, scratch)
    if not patch or patch.stat().st_size >= current.stat().st_size:
        print("没有适用的较小补丁")
        return
    # Reconstruct the old installation without executing downloaded code.
    old = scratch / "base"
    old.mkdir()
    with zipfile.ZipFile(previous) as archive:
        manifest = archive.read(light.MANIFEST)
        base = light.validate_manifest(json.loads(manifest))
        if base["version"] != asset["version"]:
            raise ValueError("旧包版本与正式发布记录不符")
        (old / light.MANIFEST).write_bytes(manifest)
        for row in base["files"]:
            name = row["path"]
            dest = old / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if row["kind"] == "runtime":
                shutil.copy2(program / name, dest)
            else:
                dest.write_bytes(archive.read(name))
    rebuilt = light.stage(patch, old, scratch / "candidate", data["version"])
    if rebuilt != data:
        raise ValueError("增量补丁未还原目标版本")
    print(f"{patch.name}: {patch.stat().st_size} / {current.stat().st_size} bytes")
    shutil.copy2(patch, output / patch.name)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="maamaru-patch-") as root:
        generate(Path(sys.argv[1]), Path(sys.argv[2]), Path(root))
