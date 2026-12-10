"""API HTTP interne du service decode (port 8001)."""

from fastapi import FastAPI, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.decoder import MAX_FILE_BYTES, InvalidImageError, NoCodeFoundError, decode_image
from app.normalize import Code, EmptyValueError, InvalidCodeError, normalize

app = FastAPI(title="decode")


class ValueIn(BaseModel):
    value: str


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message})


# Toutes les erreurs suivent le format du contrat : {"error": "..."}.
@app.exception_handler(RequestValidationError)
def _bad_request(_: Request, __: RequestValidationError) -> JSONResponse:
    return _error(400, "Requête invalide : fichier ou valeur manquant.")


@app.exception_handler(HTTPException)
def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return _error(exc.status_code, str(exc.detail))


@app.exception_handler(EmptyValueError)
@app.exception_handler(InvalidImageError)
def _unusable_input(_: Request, exc: ValueError) -> JSONResponse:
    return _error(400, str(exc))


@app.exception_handler(InvalidCodeError)
@app.exception_handler(NoCodeFoundError)
def _unprocessable(_: Request, exc: ValueError) -> JSONResponse:
    return _error(422, str(exc))


# Fonctions synchrones : FastAPI les exécute hors de la boucle d'événements.
@app.post("/decode")
def post_decode(file: UploadFile) -> Code:
    return decode_image(file.file.read(MAX_FILE_BYTES + 1))


@app.post("/normalize")
def post_normalize(body: ValueIn) -> Code:
    return normalize(body.value)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
