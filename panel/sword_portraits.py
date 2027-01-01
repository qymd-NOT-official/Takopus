"""刀帐显示专用的本地头像，不参与识别或编队。"""
from io import BytesIO
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool


def _thumbnail(data: bytes) -> bytes:
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 16_000_000 or getattr(image, "is_animated", False):
                raise HTTPException(400, "请用 1600 万像素以内的静态图片")
            image = ImageOps.exif_transpose(image).convert("RGBA")
            image.thumbnail((160, 160), Image.Resampling.LANCZOS)
            image.info.clear()
            out = BytesIO()
            image.save(out, "PNG")
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "请使用完整的 PNG、JPEG 或 WebP 图片") from exc


def _check(request: Request):
    origin = request.headers.get("origin")
    if ((origin and urlsplit(origin).netloc != request.headers.get("host"))
            or request.headers.get("sec-fetch-site") == "cross-site"):
        raise HTTPException(403, "请从本地面板访问头像库")


def create_portrait_router(folder: Path, builtins: Path):
    router = APIRouter(prefix="/api/sword-portraits")
    lock = Lock()

    def target(no: int):
        if not 1 <= no <= 9999:
            raise HTTPException(400, "刀帐番号不正确")
        return folder / f"{no:04d}.png"

    def version(path: Path):
        return str(path.stat().st_mtime_ns) if path.is_file() else ""

    @router.get("")
    def index(request: Request):
        from touken import resource_pack
        _check(request)
        return {
            "builtin": sorted({int(p.name[:4]) for p in builtins.glob("[0-9][0-9][0-9][0-9]_*.png")}
                              | resource_pack.current().portraits.keys()),
            "local": {int(p.stem): version(p) for p in folder.glob("[0-9][0-9][0-9][0-9].png")},
        }

    @router.get("/{no}")
    def get(no: int, request: Request):
        _check(request)
        path = target(no)
        if not path.is_file():
            raise HTTPException(404, "还没有本地头像")
        return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, no-cache"})

    def save(path, data, previous):
        png = _thumbnail(data)
        with lock:
            if version(path) != previous:
                raise HTTPException(409, "头像已变更，请重新打开刀帐")
            folder.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            temp.write_bytes(png)
            temp.replace(path)
            return {"version": version(path)}

    @router.post("/{no}")
    async def upload(no: int, request: Request):
        _check(request)
        path = target(no)
        previous = request.headers.get("x-portrait-version")
        if previous is None:
            raise HTTPException(400, "缺少头像版本")
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 5 * 1024 * 1024:
                raise HTTPException(413, "图片不能超过 5 MB")
            data.extend(chunk)
        return await run_in_threadpool(save, path, data, previous)

    return router
