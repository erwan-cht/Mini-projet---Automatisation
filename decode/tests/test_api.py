import io

import barcode
import pytest
import qrcode
from barcode.writer import ImageWriter
from fastapi.testclient import TestClient
from PIL import Image

from app import decoder
from app.main import app

client = TestClient(app)


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def qr_image(text: str) -> Image.Image:
    return qrcode.make(text).get_image().convert("RGB")


def ean13_png(first_twelve: str) -> bytes:
    buffer = io.BytesIO()
    barcode.get("ean13", first_twelve, writer=ImageWriter()).write(buffer)
    return buffer.getvalue()


def upload(data: bytes):
    return client.post("/decode", files={"file": ("code.png", data, "image/png")})


@pytest.mark.parametrize(
    "text",
    [
        "https://www.u-picardie.fr",
        "Bonjour le monde\nligne 2",
        "Éléphant à Amiens : 3 € ça",
        # Textes courts accentués que zbar déformait.
        "é",
        "café",
        "à côté",
        "Prix : 5€",
        "l’été",
        "4006381333932",  # 13 chiffres dans un QR : reste un QR
    ],
)
def test_decode_qr(text):
    response = upload(png(qr_image(text)))
    assert response.status_code == 200
    assert response.json() == {"type": "QRCODE", "value": text}


def test_decode_jpeg():
    buffer = io.BytesIO()
    qr_image("jpeg").save(buffer, format="JPEG")
    assert upload(buffer.getvalue()).json() == {"type": "QRCODE", "value": "jpeg"}


def test_decode_ean13():
    response = upload(ean13_png("400638133393"))
    assert response.status_code == 200
    assert response.json() == {"type": "EAN13", "value": "4006381333931"}


def test_decode_transparent_background():
    black = qr_image("transparent").convert("L")
    image = Image.new("RGBA", black.size, (0, 0, 0, 0))
    image.paste((0, 0, 0, 255), mask=black.point(lambda pixel: 255 if pixel < 128 else 0))
    assert upload(png(image)).json() == {"type": "QRCODE", "value": "transparent"}


def test_image_without_code():
    response = upload(png(Image.new("RGB", (200, 200), "white")))
    assert response.status_code == 422
    assert "error" in response.json()


@pytest.mark.parametrize("data", [b"", b"pas une image", ean13_png("400638133393")[:50]])
def test_invalid_file(data):
    response = upload(data)
    assert response.status_code == 400
    assert "error" in response.json()


def test_gif_is_refused():
    buffer = io.BytesIO()
    qr_image("gif").save(buffer, format="GIF")
    assert upload(buffer.getvalue()).status_code == 400


def test_file_too_big(monkeypatch):
    monkeypatch.setattr(decoder, "MAX_FILE_BYTES", 10)
    assert upload(png(qr_image("gros"))).status_code == 400


def test_too_many_pixels(monkeypatch):
    monkeypatch.setattr(decoder, "MAX_PIXELS", 100)
    assert upload(png(qr_image("grand"))).status_code == 400


def test_missing_file():
    response = client.post("/decode")
    assert response.status_code == 400
    assert "error" in response.json()


def test_normalize():
    response = client.post("/normalize", json={"value": " 4006381 333931 "})
    assert response.status_code == 200
    assert response.json() == {"type": "EAN13", "value": "4006381333931"}


@pytest.mark.parametrize(
    "body, status",
    [({"value": ""}, 400), ({}, 400), ({"value": 12}, 400), ({"value": "4006381333932"}, 422)],
)
def test_normalize_errors(body, status):
    response = client.post("/normalize", json=body)
    assert response.status_code == status
    assert "error" in response.json()


def test_unknown_route_uses_contract_error_format():
    response = client.get("/inconnu")
    assert response.status_code == 404
    assert "error" in response.json()


def test_health():
    assert client.get("/health").json() == {"status": "ok"}
