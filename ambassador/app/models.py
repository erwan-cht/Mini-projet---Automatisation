"""Formats JSON échangés (voir docs/contrat-api.md)."""

from typing import Literal

from pydantic import BaseModel, Field

CodeType = Literal["EAN13", "QRCODE"]
Source = Literal["image", "saisie"]


class ValueIn(BaseModel):
    value: str


class CodeIn(BaseModel):
    """Nouveau contenu d'un scan existant (PUT)."""

    type: CodeType
    value: str = Field(min_length=1, max_length=2000)


class Code(BaseModel):
    """Réponse du service decode."""

    type: CodeType
    value: str = Field(min_length=1, max_length=2000)


class Scan(BaseModel):
    """Scan enregistré, renvoyé par data-access."""

    id: int
    type: CodeType
    value: str
    source: Source
    createdAt: str
