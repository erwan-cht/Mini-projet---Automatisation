"""Règles de normalisation des codes (voir docs/contrat-api.md).

Les espaces et caractères de contrôle ne sont supprimés à l'intérieur de la
valeur que pour les EAN13 : le texte d'un QR code est conservé tel quel,
espaces et retours à la ligne compris.
"""

import re
import unicodedata
from dataclasses import dataclass

EAN13 = "EAN13"
QRCODE = "QRCODE"
MAX_QR_LENGTH = 2000


class EmptyValueError(ValueError):
    """La valeur ne contient rien d'exploitable."""


class InvalidCodeError(ValueError):
    """La valeur ne respecte pas les règles de son type."""


@dataclass(frozen=True)
class Code:
    type: str
    value: str


def ean13_check_digit(first_twelve: str) -> int:
    """Clé de contrôle : poids 1 et 3 alternés sur les 12 premiers chiffres."""
    total = sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(first_twelve))
    return (10 - total % 10) % 10


def _compact(value: str) -> str:
    """Retire tous les espaces et caractères invisibles (cas EAN13)."""
    return "".join(
        char
        for char in value
        if not char.isspace() and unicodedata.category(char) not in ("Cc", "Cf", "Cs")
    )


def normalize_ean13(value: str) -> str:
    digits = _compact(value)
    if not re.fullmatch(r"[0-9]{13}", digits):
        raise InvalidCodeError("Un EAN13 doit contenir exactement 13 chiffres.")
    if ean13_check_digit(digits[:12]) != int(digits[12]):
        raise InvalidCodeError("EAN13 invalide : la clé de contrôle est fausse.")
    return digits


def normalize_qr(value: str) -> str:
    text = "".join(
        char
        for char in value
        if char in "\t\n\r" or unicodedata.category(char) not in ("Cc", "Cs")
    )
    if not text.strip():
        raise EmptyValueError("La valeur est vide.")
    # Longueur comptée comme en C# (UTF-16) : un emoji vaut 2, comme dans data-access.
    if len(text.encode("utf-16-le")) // 2 > MAX_QR_LENGTH:
        raise InvalidCodeError(f"Texte trop long : {MAX_QR_LENGTH} caractères maximum.")
    return text


def normalize(value: str) -> Code:
    """Détermine le type d'une valeur saisie : 13 chiffres => EAN13, sinon QRCODE."""
    digits = _compact(value)
    if not digits:
        raise EmptyValueError("La valeur est vide.")
    if re.fullmatch(r"[0-9]{13}", digits):
        return Code(EAN13, normalize_ean13(digits))
    return Code(QRCODE, normalize_qr(value))
