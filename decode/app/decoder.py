"""Lecture d'un QR code ou d'un EAN13 dans une image PNG ou JPEG."""

import io

import zxingcpp
from PIL import Image

from app.normalize import EAN13, QRCODE, Code, normalize_ean13, normalize_qr

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
FORMATS = [zxingcpp.BarcodeFormat.QRCode, zxingcpp.BarcodeFormat.EAN13]


class InvalidImageError(ValueError):
    """Le fichier n'est pas une image PNG/JPEG exploitable."""


class NoCodeFoundError(ValueError):
    """Aucun QR code ni EAN13 détecté."""


def _load_grayscale(data: bytes) -> Image.Image:
    if len(data) > MAX_FILE_BYTES:
        raise InvalidImageError("Fichier trop volumineux (10 Mo maximum).")
    try:
        image = Image.open(io.BytesIO(data), formats=["PNG", "JPEG"])
        width, height = image.size
        # La taille est vérifiée avant de décompresser les pixels en mémoire.
        if width * height <= MAX_PIXELS:
            image.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidImageError("Image PNG ou JPEG illisible.") from exc
    if width * height > MAX_PIXELS:
        raise InvalidImageError("Image trop grande (40 mégapixels maximum).")

    # Un fond transparent deviendrait noir en niveaux de gris : on le met en blanc.
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    return image.convert("L")


def decode_image(data: bytes) -> Code:
    """Renvoie le premier code trouvé, avec le type détecté dans l'image."""
    image = _load_grayscale(data)
    # Plain : le texte tel qu'il est encodé, sans mise en forme.
    found = zxingcpp.read_barcodes(image, formats=FORMATS, text_mode=zxingcpp.TextMode.Plain)
    if not found:
        raise NoCodeFoundError("Aucun QR code ni EAN13 détecté dans l'image.")

    first = found[0]
    if first.format == zxingcpp.BarcodeFormat.EAN13:
        return Code(EAN13, normalize_ean13(first.text))
    return Code(QRCODE, normalize_qr(first.text))
