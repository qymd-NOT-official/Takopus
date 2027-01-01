"""从官方单独标记的资源发布检查资料，不改变软件的 latest。"""
import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from touken import resource_pack
from .updater import REPOSITORY
from .version import CURRENT_VERSION


@dataclass(frozen=True)
class Offer:
    revision: str
    url: str
    size: int
    digest: str


def check() -> Offer | None:
    endpoint = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"
    with urllib.request.urlopen(endpoint, timeout=10) as response:
        releases = json.loads(response.read(8 * 1024 * 1024))
    if not isinstance(releases, list):
        raise ValueError("无法读取发布列表")
    prefix = f"resources-{CURRENT_VERSION}-"
    options = {}
    for release in releases:
        tag = release["tag_name"]
        if (release["draft"] or not release["prerelease"]
                or not re.fullmatch(re.escape(prefix) + "[0-9]{14}", tag)):
            continue
        options[tag] = release
    if not options:
        return None
    tag = max(options)
    revision = tag[len(prefix):]
    datetime.strptime(revision, "%Y%m%d%H%M%S")
    if revision <= resource_pack.current().revision:
        return None
    name = f"{tag}.zip"
    url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"
    for asset in options[tag]["assets"]:
        if (asset["name"] == name and asset["browser_download_url"] == url
                and asset["state"] == "uploaded" and 0 < asset["size"] <= resource_pack.MAX_SIZE
                and re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or "")):
            return Offer(revision, url, asset["size"], asset["digest"][7:])
    raise ValueError("官方资源包尚未就绪")


def download(offer: Offer):
    with urllib.request.urlopen(offer.url, timeout=30) as response:
        raw = response.read(offer.size + 1)
    if len(raw) != offer.size:
        raise ValueError("下载不完整")
    resource_pack.install(raw, offer.revision, offer.digest)
