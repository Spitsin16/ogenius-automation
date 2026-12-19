import io
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from app.core.settings import get_settings


router = APIRouter(tags=["assets"])
MAX_IMAGE_BYTES = 5 * 1024 * 1024
TYPES = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp")}


def store_image(data: bytes, directory: str) -> str:
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in TYPES or image.width > 4096 or image.height > 4096 or image.width < 1 or image.height < 1:
                raise ValueError("Поддерживаются JPEG, PNG и WebP до 4096 × 4096 пикселей.")
            cover = ImageOps.exif_transpose(image)
            cover.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            rgba = cover.convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            encoded = io.BytesIO()
            clean.save(encoded, format="JPEG", quality=88, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Не удалось прочитать изображение.") from exc
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.jpg"
    temporary = target / f".{name}.tmp"
    try:
        with temporary.open("xb") as output:
            output.write(encoded.getbuffer())
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(target / name)
    finally:
        temporary.unlink(missing_ok=True)
    return name


@router.post("/api/automation/assets", status_code=201)
async def upload_asset(request: Request):
    base = get_settings().public_asset_base_url.rstrip("/")
    parsed = urlparse(base)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.path not in {"", "/automation"} or parsed.query or parsed.fragment:
        raise HTTPException(503, "Укажите PUBLIC_ASSET_BASE_URL с постоянным HTTPS-доменом.")
    if request.headers.get("content-type", "").split(";")[0] not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(415, "Выберите JPEG, PNG или WebP.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_IMAGE_BYTES:
            raise HTTPException(413, "Изображение должно быть меньше 5 МБ.")
        body.extend(chunk)
    if not body:
        raise HTTPException(400, "Пустой файл.")
    try:
        name = await run_in_threadpool(store_image, bytes(body), get_settings().asset_directory)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return {"url": f"{base}/assets/{name}"}


@router.get("/assets/{name}")
async def get_asset(name: str):
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", name):
        raise HTTPException(404)
    path = Path(get_settings().asset_directory) / name
    if not path.is_file():
        raise HTTPException(404)
    content_type = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[name.rsplit(".", 1)[1]]
    return FileResponse(path, media_type=content_type, headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})
