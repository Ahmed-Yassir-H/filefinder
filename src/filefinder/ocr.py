"""Reads text in pictures with Tesseract, on this computer."""

import io
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from PIL import Image, ImageOps

from filefinder.models import OCR_LANGUAGES

if TYPE_CHECKING:
    import tesserocr

# Tesseract works best when letters are about as large as in a 300 dpi scan.
LONGEST_SIDE = 4500
SHORT_IMAGE_SIDE = 1600
MAX_PIXELS = 100_000_000
PAGE_SECONDS = 60
# Below this the "text" is usually noise found in a photo of something else.
MIN_CONFIDENCE = 50


class PictureTooLarge(Exception):
    pass


class Ocr(Protocol):
    def read(self, image: Image.Image) -> str:
        """The text in a picture, or "" if there is none that can be trusted."""
        ...


class TesseractOcr:
    def __init__(self, language_dir: Path) -> None:
        self._language_dir = language_dir
        self._lock = threading.Lock()
        self._engine: tesserocr.PyTessBaseAPI | None = None

    def read(self, image: Image.Image) -> str:
        with self._lock:
            if self._engine is None:
                import tesserocr

                self._engine = tesserocr.PyTessBaseAPI(
                    path=str(self._language_dir),
                    lang="+".join(language.name.split(".")[0] for language in OCR_LANGUAGES),
                )
            self._engine.SetImage(prepare(image))
            try:
                if not self._engine.Recognize(timeout=PAGE_SECONDS * 1000):
                    return ""
                if self._engine.MeanTextConf() < MIN_CONFIDENCE:
                    return ""
                return str(self._engine.GetUTF8Text())
            finally:
                self._engine.Clear()


def open_picture(data: bytes) -> Image.Image:
    """Open a JPG or PNG. Other formats hiding behind those names are refused."""
    image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG"))
    if image.width * image.height > MAX_PIXELS:
        # Checked before the pixels are unpacked, so a tiny file cannot fill the memory.
        raise PictureTooLarge
    image.load()
    # Phones store photos sideways, with a note saying how to turn them.
    return ImageOps.exif_transpose(image)


def prepare(image: Image.Image) -> Image.Image:
    """Grey, on white, and a sensible size."""
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(white, image)
    image = image.convert("L")
    longest = max(image.size)
    if longest > LONGEST_SIDE:
        image.thumbnail((LONGEST_SIDE, LONGEST_SIDE), Image.Resampling.LANCZOS)
    elif longest < SHORT_IMAGE_SIDE:
        # Screenshots have small letters, so enlarge them.
        image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    return image
