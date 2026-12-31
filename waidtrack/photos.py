"""Fotos der Strecke als Dateien in `data/photos` (die Datenbank kennt nur die Namen).

Nicht in der Datenbank, sonst enthielte jede tägliche Sicherung alle Bilder. Dateien werden nie überschrieben;
nach dem Löschen bleiben sie so lange liegen wie die Sicherungen, damit eine zurückgespielte sie noch findet.
Der Browser verkleinert vorher (`core/photo.ts`), der Server verlässt sich aber nicht darauf: Er prüft das Bild
und speichert es ohne Metadaten (Aufnahmeort!).
"""

import io
import secrets
import shutil
import threading
import time
import warnings
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import HarvestPhoto

MAX_BYTES = 5_000_000
MAX_PIXELS = 30_000_000
THUMB = 480
MIN_FREE = 500_000_000

# ein Bild braucht entpackt bis zu 90 MB
_decoding = threading.Semaphore(2)


class PhotoError(ValueError):
    """Meldung für den Benutzer"""


def photo_dir() -> Path:
    return get_settings().data_dir / "photos"


def photo_path(name: str, thumb: bool = False) -> Path:
    return photo_dir() / f"{name}{'-t' if thumb else ''}.jpg"


def _clean(data: bytes) -> tuple[bytes, bytes]:
    """Geprüftes Bild ohne Metadaten und Vorschaubild"""
    if len(data) > MAX_BYTES:
        raise PhotoError("Das Foto ist zu groß")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=["JPEG"]) as img:
                if img.width * img.height > MAX_PIXELS:
                    raise PhotoError("Das Foto ist zu groß")
                turned = img.getexif().get(0x0112, 1) != 1
                img.load()
                image, thumb = io.BytesIO(), io.BytesIO()
                if turned or img.mode != "RGB":
                    # die Drehung stand nur in den Metadaten
                    full = ImageOps.exif_transpose(img).convert("RGB")
                    full.save(image, "JPEG", quality=88, exif=b"", icc_profile=None)
                else:
                    full = img
                    # gleiche Quantisierung: praktisch kein weiterer Verlust
                    img.save(image, "JPEG", quality="keep", exif=b"", comment=b"", icc_profile=None)
                small = full.copy()
                small.thumbnail((THUMB, THUMB))
                small.info.clear()
                small.save(thumb, "JPEG", quality=78)
    except PhotoError:
        raise
    except Exception as e:
        raise PhotoError("Das Foto ist beschädigt oder kein JPEG") from e
    return image.getvalue(), thumb.getvalue()


def save(data: bytes) -> str:
    photo_dir().mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(photo_dir()).free < MIN_FREE:
        raise PhotoError("Auf dem Server ist zu wenig Speicherplatz frei")
    with _decoding:
        image, thumb = _clean(data)
    name = secrets.token_hex(16)
    photo_path(name).write_bytes(image)
    photo_path(name, thumb=True).write_bytes(thumb)
    return name


def discard(name: str) -> None:
    """Als gelöscht vormerken: ab jetzt läuft die Aufbewahrungsfrist"""
    for path in (photo_path(name), photo_path(name, thumb=True)):
        if path.is_file():
            path.touch()


def prune(db: Session, keep_days: int | None = None) -> list[Path]:
    """Dateien ohne Eintrag löschen, wenn sie älter als die Aufbewahrungsfrist sind"""
    keep_days = get_settings().backup_keep_days if keep_days is None else keep_days
    limit = time.time() - keep_days * 86400
    used = set(db.scalars(select(HarvestPhoto.name)))
    removed = []
    for f in sorted(photo_dir().glob("*.jpg")):
        if f.stem.removesuffix("-t") not in used and f.stat().st_mtime < limit:
            f.unlink()
            removed.append(f)
    return removed
