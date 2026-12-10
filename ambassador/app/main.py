"""API publique, atteinte par le navigateur via le proxy : /api/..."""

import os
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, FastAPI, Path, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.backend import ApiError, Backend
from app.models import Code, CodeIn, CodeType, Scan, Source, ValueIn

MAX_FILE_BYTES = 10 * 1024 * 1024
TIMEOUT = httpx.Timeout(10.0, connect=2.0)

ScanId = Annotated[int, Path(ge=1, le=2_147_483_647)]

router = APIRouter(prefix="/api")


def decode_service(request: Request) -> Backend:
    return request.app.state.decode


def data_service(request: Request) -> Backend:
    return request.app.state.data


Decode = Annotated[Backend, Depends(decode_service)]
Data = Annotated[Backend, Depends(data_service)]


async def _save(data: Backend, code: Code, source: Source) -> Scan:
    response = await data.call(
        "POST", "/scans", expected=201, json={**code.model_dump(), "source": source}
    )
    return data.parse(response, Scan)


@router.post("/scan/image", status_code=201)
async def scan_image(file: UploadFile, decode: Decode, data: Data) -> Scan:
    content = await file.read(MAX_FILE_BYTES + 1)
    if not content:
        raise ApiError(400, "Le fichier est vide.")
    if len(content) > MAX_FILE_BYTES:
        raise ApiError(400, "Fichier trop volumineux (10 Mo maximum).")
    response = await decode.call(
        "POST",
        "/decode",
        expected=200,
        relay=(400, 422),
        files={"file": ("image", content, "application/octet-stream")},
    )
    return await _save(data, decode.parse(response, Code), "image")


@router.post("/scan/value", status_code=201)
async def scan_value(body: ValueIn, decode: Decode, data: Data) -> Scan:
    response = await decode.call(
        "POST", "/normalize", expected=200, relay=(400, 422), json=body.model_dump()
    )
    return await _save(data, decode.parse(response, Code), "saisie")


@router.get("/scans")
async def list_scans(
    data: Data,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str, Query(max_length=2000)] = "",
    code_type: Annotated[CodeType | None, Query(alias="type")] = None,
) -> list[Scan]:
    """Derniers scans ; `q` (texte contenu) et `type` filtrent la recherche."""
    params = {"limit": limit}
    if q:
        params["q"] = q
    if code_type:
        params["type"] = code_type
    response = await data.call("GET", "/scans", expected=200, relay=(400,), params=params)
    return data.parse(response, list[Scan])


@router.get("/scans/{scan_id}")
async def get_scan(scan_id: ScanId, data: Data) -> Scan:
    response = await data.call("GET", f"/scans/{scan_id}", expected=200, relay=(404,))
    return data.parse(response, Scan)


@router.put("/scans/{scan_id}")
async def update_scan(scan_id: ScanId, body: CodeIn, decode: Decode, data: Data) -> Scan:
    if body.type == "EAN13":
        # La clé de contrôle est vérifiée par decode, comme à la saisie.
        response = await decode.call(
            "POST", "/normalize", expected=200, relay=(400, 422), json={"value": body.value}
        )
        code = decode.parse(response, Code)
        if code.type != "EAN13":
            raise ApiError(422, "Un EAN13 doit contenir exactement 13 chiffres.")
    elif not body.value.strip() or "\x00" in body.value:
        raise ApiError(400, "La valeur est vide ou contient un caractère interdit.")
    else:
        code = Code(type=body.type, value=body.value)
    response = await data.call(
        "PUT", f"/scans/{scan_id}", expected=200, relay=(400, 404), json=code.model_dump()
    )
    return data.parse(response, Scan)


@router.delete("/scans/{scan_id}", status_code=204)
async def delete_scan(scan_id: ScanId, data: Data) -> Response:
    await data.call("DELETE", f"/scans/{scan_id}", expected=204, relay=(404,))
    return Response(status_code=204)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message})


def create_app(transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """`transport` permet aux tests de simuler les services internes."""

    def connect(name: str, variable: str, default: str) -> Backend:
        client = httpx.AsyncClient(
            base_url=os.getenv(variable, default),
            timeout=TIMEOUT,
            # retries : nouvelle tentative seulement si la connexion échoue.
            transport=transport or httpx.AsyncHTTPTransport(retries=1),
            trust_env=False,
        )
        return Backend(name, client)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.decode = connect("decode", "DECODE_URL", "http://decode:8001")
        app.state.data = connect("data-access", "DATA_ACCESS_URL", "http://data-access:8080")
        yield
        await app.state.decode.close()
        await app.state.data.close()

    # Pas de documentation interactive exposée : seuls les flux de l'IHM passent par 8080.
    app = FastAPI(title="ambassador", lifespan=lifespan, openapi_url=None)
    app.include_router(router)

    # Toutes les erreurs suivent le format du contrat : {"error": "..."}.
    app.add_exception_handler(ApiError, lambda _, exc: _error(exc.status, exc.message))
    app.add_exception_handler(
        RequestValidationError,
        lambda _, __: _error(400, "Requête invalide : fichier, valeur ou paramètre incorrect."),
    )
    app.add_exception_handler(
        HTTPException, lambda _, exc: _error(exc.status_code, str(exc.detail))
    )
    return app


app = create_app()
