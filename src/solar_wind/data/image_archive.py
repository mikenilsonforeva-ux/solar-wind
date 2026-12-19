"""Локальный ограниченный архив изображений SDO/AIA."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from solar_wind.config import app_data_dir

CHANNELS = frozenset({"0171", "0193", "0304", "0211"})
IMAGES_PER_CHANNEL = 5


def _archive_dir():
    return app_data_dir() / "sdo_images"


def save_image(channel: str, data: bytes, modified: str = ""):
    """Атомарно сохраняет JPEG и оставляет не более пяти кадров на канал."""
    if channel not in CHANNELS:
        raise ValueError(f"Неизвестный канал AIA: {channel}")
    if not data or not data.startswith(bytes((255, 216, 255))):
        raise ValueError("Архив принимает только корректные JPEG-данные")
    directory = _archive_dir()
    directory.mkdir(parents=True, exist_ok=True)
    saved_at = datetime.now(timezone.utc)
    stem = f"aia_{channel}_{saved_at.strftime('%Y%m%dT%H%M%S_%fZ')}_{uuid4().hex[:8]}"
    image_path = directory / f"{stem}.jpg"
    metadata_path = directory / f"{stem}.json"
    temporary = image_path.with_suffix(".jpg.tmp")
    temporary.write_bytes(data)
    temporary.replace(image_path)
    metadata = {
        "channel": channel,
        "modified": modified or "",
        "saved_at": saved_at.isoformat(timespec="seconds"),
    }
    metadata_tmp = metadata_path.with_suffix(".json.tmp")
    metadata_tmp.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metadata_tmp.replace(metadata_path)
    images = sorted(directory.glob(f"aia_{channel}_*.jpg"), key=lambda item: item.name, reverse=True)
    for old_image in images[IMAGES_PER_CHANNEL:]:
        old_image.unlink(missing_ok=True)
        old_image.with_suffix(".json").unlink(missing_ok=True)
    return image_path


def load_latest_image(channel: str):
    """Возвращает последний сохранённый кадр канала или None."""
    if channel not in CHANNELS:
        raise ValueError(f"Неизвестный канал AIA: {channel}")
    directory = _archive_dir()
    images = sorted(directory.glob(f"aia_{channel}_*.jpg"), key=lambda item: item.name, reverse=True) if directory.exists() else []
    if not images:
        return None
    image_path = images[0]
    try:
        metadata = json.loads(image_path.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        metadata = {}
    return {
        "data": image_path.read_bytes(),
        "modified": str(metadata.get("modified") or ""),
        "saved_at": str(metadata.get("saved_at") or ""),
    }


def list_images(channel: str):
    """Возвращает архив канала от нового кадра к старому."""
    if channel not in CHANNELS:
        raise ValueError(f"Неизвестный канал AIA: {channel}")
    directory = _archive_dir()
    if not directory.exists():
        return []
    images = sorted(
        directory.glob(f"aia_{channel}_*.jpg"),
        key=lambda item: item.name,
        reverse=True,
    )
    frames = []
    for image_path in images:
        try:
            data = image_path.read_bytes()
            metadata = json.loads(
                image_path.with_suffix(".json").read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            metadata = {}
            try:
                data = image_path.read_bytes()
            except OSError:
                continue
        frames.append({
            "data": data,
            "modified": str(metadata.get("modified") or ""),
            "saved_at": str(metadata.get("saved_at") or ""),
        })
    return frames
