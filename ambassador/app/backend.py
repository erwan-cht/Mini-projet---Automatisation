"""Appels vers les services internes et traduction de leurs erreurs."""

import logging

import httpx
from pydantic import TypeAdapter, ValidationError

logger = logging.getLogger("uvicorn.error")

UNAVAILABLE = "Service momentanément indisponible, réessayez plus tard."
DEFAULT_MESSAGES = {
    400: "Requête invalide.",
    404: "Scan introuvable.",
    422: "Code non reconnu.",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Backend:
    """Un service interne, joint par son nom Docker."""

    def __init__(self, name: str, client: httpx.AsyncClient):
        self.name = name
        self.client = client

    async def call(
        self,
        method: str,
        path: str,
        *,
        expected: int,
        relay: tuple[int, ...] = (),
        **kwargs,
    ) -> httpx.Response:
        """Renvoie la réponse attendue.

        Les codes listés dans `relay` sont transmis au client ; tout le reste
        (panne, délai dépassé, code imprévu) devient une erreur 503.
        """
        try:
            response = await self.client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            logger.warning("%s injoignable : %s %s (%r)", self.name, method, path, exc)
            raise ApiError(503, UNAVAILABLE) from exc

        if response.status_code == expected:
            return response
        if response.status_code in relay:
            raise ApiError(response.status_code, _error_message(response))
        logger.warning(
            "%s : réponse imprévue %s pour %s %s", self.name, response.status_code, method, path
        )
        raise ApiError(503, UNAVAILABLE)

    def parse(self, response: httpx.Response, schema):
        """Valide le JSON reçu : une réponse non conforme devient une erreur 503."""
        try:
            return TypeAdapter(schema).validate_json(response.content)
        except ValidationError as exc:
            logger.warning("%s : réponse non conforme au contrat (%s)", self.name, exc)
            raise ApiError(503, UNAVAILABLE) from exc

    async def close(self) -> None:
        await self.client.aclose()


def _error_message(response: httpx.Response) -> str:
    try:
        message = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        message = None
    if isinstance(message, str) and message:
        return message
    return DEFAULT_MESSAGES.get(response.status_code, UNAVAILABLE)
