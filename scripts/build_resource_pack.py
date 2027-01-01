"""从内置资料生成独立包。运行 python -m scripts.build_resource_pack 版本号 输出目录。"""
import sys
import zipfile
from pathlib import Path

from launcher.version import CURRENT_VERSION
from touken import resource_pack as packs


def build(revision: str, folder: Path, base_swords: Path | None = None) -> Path:
    if not revision.isascii() or not revision.isdigit() or len(revision) != 14:
        raise ValueError("请用 14 位 UTC 时间作为资源版本")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"resources-{CURRENT_VERSION}-{revision}.zip"
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as z:
        z.writestr("version.txt", f"{CURRENT_VERSION}/{revision}")
        for name in packs.TABLES:
            z.write(packs.BUNDLE_ROOT / "touken/data" / name, name)
        for path in sorted(packs.PORTRAITS.glob("*.png")):
            z.write(path, "avatars/" + path.name)
    packs.read_pack(target.read_bytes(), revision, base_swords)
    return target


if __name__ == "__main__":
    print(build(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None))
