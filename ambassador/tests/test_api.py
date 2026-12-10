import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main

SCAN = {
    "id": 1,
    "type": "EAN13",
    "value": "4006381333931",
    "source": "saisie",
    "createdAt": "2026-12-10T10:00:00Z",
}
CODE = {"type": "EAN13", "value": "4006381333931"}


class FakeServices:
    """Remplace decode et data-access : une réponse programmée par route."""

    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.routes[(request.method, request.url.host, request.url.path)]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        if body is None:
            return httpx.Response(status)
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)


@pytest.fixture
def call():
    """call(routes, method, url, **kwargs) -> (réponse, services simulés)."""

    def run(routes, method, url, **kwargs):
        services = FakeServices(routes)
        app = main.create_app(transport=httpx.MockTransport(services))
        with TestClient(app) as client:
            return client.request(method, url, **kwargs), services

    return run


NORMALIZE = ("POST", "decode", "/normalize")
DECODE = ("POST", "decode", "/decode")
SAVE = ("POST", "data-access", "/scans")
LIST = ("GET", "data-access", "/scans")
ONE = ("GET", "data-access", "/scans/1")
DELETE = ("DELETE", "data-access", "/scans/1")
UPDATE = ("PUT", "data-access", "/scans/1")


def test_scan_value(call):
    routes = {NORMALIZE: (200, CODE), SAVE: (201, SCAN)}
    response, services = call(routes, "POST", "/api/scan/value", json={"value": "4006381 333931"})

    assert response.status_code == 201
    assert response.json() == SCAN
    assert json.loads(services.requests[0].content) == {"value": "4006381 333931"}
    assert json.loads(services.requests[1].content) == {**CODE, "source": "saisie"}


def test_scan_image(call):
    saved = {**SCAN, "source": "image"}
    routes = {DECODE: (200, CODE), SAVE: (201, saved)}
    response, services = call(
        routes, "POST", "/api/scan/image", files={"file": ("a.png", b"octets", "image/png")}
    )

    assert response.status_code == 201
    assert response.json() == saved
    assert b"octets" in services.requests[0].content
    assert json.loads(services.requests[1].content) == {**CODE, "source": "image"}


@pytest.mark.parametrize("status", [400, 422])
def test_decode_errors_are_relayed_and_nothing_is_saved(call, status):
    routes = {NORMALIZE: (status, {"error": "EAN13 invalide"})}
    response, services = call(routes, "POST", "/api/scan/value", json={"value": "x"})

    assert response.status_code == status
    assert response.json() == {"error": "EAN13 invalide"}
    assert len(services.requests) == 1


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("refusé"),
        httpx.ReadTimeout("trop long"),
        (500, "Internal Server Error"),
        (404, {"detail": "Not Found"}),
        (200, "<html>pas du JSON</html>"),
        (200, {"type": "AUTRE", "value": "1"}),
    ],
)
def test_decode_unavailable_or_invalid(call, answer):
    response, _ = call({NORMALIZE: answer}, "POST", "/api/scan/value", json={"value": "x"})
    assert response.status_code == 503
    assert "error" in response.json()


@pytest.mark.parametrize(
    "answer", [httpx.ConnectError("refusé"), (500, None), (400, None), (201, {"id": 1})]
)
def test_save_failure(call, answer):
    routes = {NORMALIZE: (200, CODE), SAVE: answer}
    response, _ = call(routes, "POST", "/api/scan/value", json={"value": "x"})
    assert response.status_code == 503


def test_list_scans(call):
    response, services = call({LIST: (200, [SCAN])}, "GET", "/api/scans?limit=5")
    assert response.status_code == 200
    assert response.json() == [SCAN]
    assert services.requests[0].url.params["limit"] == "5"


def test_list_default_limit(call):
    _, services = call({LIST: (200, [])}, "GET", "/api/scans")
    assert services.requests[0].url.params["limit"] == "20"


def test_search_is_forwarded(call):
    response, services = call({LIST: (200, [SCAN])}, "GET", "/api/scans?q=caf%C3%A9&type=QRCODE")
    assert response.status_code == 200
    assert dict(services.requests[0].url.params) == {"limit": "20", "q": "café", "type": "QRCODE"}


def test_empty_search_is_not_forwarded(call):
    _, services = call({LIST: (200, [])}, "GET", "/api/scans?q=")
    assert dict(services.requests[0].url.params) == {"limit": "20"}


def test_update_ean13_is_checked_by_decode(call):
    routes = {NORMALIZE: (200, CODE), UPDATE: (200, SCAN)}
    body = {"type": "EAN13", "value": "4006381 333931"}
    response, services = call(routes, "PUT", "/api/scans/1", json=body)

    assert response.status_code == 200
    assert response.json() == SCAN
    assert json.loads(services.requests[1].content) == CODE


def test_update_qr_keeps_the_text(call):
    saved = {**SCAN, "type": "QRCODE", "value": "  deux\nlignes  "}
    body = {"type": "QRCODE", "value": "  deux\nlignes  "}
    response, services = call({UPDATE: (200, saved)}, "PUT", "/api/scans/1", json=body)

    assert response.status_code == 200
    assert len(services.requests) == 1
    assert json.loads(services.requests[0].content) == body


@pytest.mark.parametrize(
    "normalized", [(422, {"error": "clé fausse"}), (200, {"type": "QRCODE", "value": "abc"})]
)
def test_update_with_invalid_ean13_changes_nothing(call, normalized):
    body = {"type": "EAN13", "value": "abc"}
    response, services = call({NORMALIZE: normalized}, "PUT", "/api/scans/1", json=body)
    assert response.status_code == 422
    assert len(services.requests) == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"type": "AUTRE", "value": "x"},
        {"type": "QRCODE", "value": ""},
        {"type": "QRCODE", "value": "   "},
        {"type": "QRCODE", "value": "a\x00b"},
        {"type": "QRCODE", "value": "a" * 2001},
    ],
)
def test_invalid_update(call, body):
    response, services = call({}, "PUT", "/api/scans/1", json=body)
    assert response.status_code == 400
    assert services.requests == []


@pytest.mark.parametrize("status", [400, 404])
def test_update_errors_are_relayed(call, status):
    body = {"type": "QRCODE", "value": "x"}
    response, _ = call({UPDATE: (status, {"error": "refus"})}, "PUT", "/api/scans/1", json=body)
    assert response.status_code == status
    assert response.json() == {"error": "refus"}


@pytest.mark.parametrize(
    "url",
    [
        "/api/scans?limit=0",
        "/api/scans?limit=101",
        "/api/scans?limit=a",
        "/api/scans?type=UPC",
        "/api/scans/abc",
    ],
)
def test_invalid_parameters(call, url):
    response, services = call({}, "GET", url)
    assert response.status_code == 400
    assert services.requests == []


def test_get_scan(call):
    response, _ = call({ONE: (200, SCAN)}, "GET", "/api/scans/1")
    assert response.json() == SCAN


@pytest.mark.parametrize("method, route", [("GET", ONE), ("DELETE", DELETE)])
def test_unknown_scan(call, method, route):
    response, _ = call({route: (404, None)}, method, "/api/scans/1")
    assert response.status_code == 404
    assert response.json() == {"error": "Scan introuvable."}


def test_delete_scan(call):
    response, _ = call({DELETE: (204, None)}, "DELETE", "/api/scans/1")
    assert response.status_code == 204
    assert response.content == b""


@pytest.mark.parametrize("content", [b"", b"x" * 11])
def test_empty_or_oversized_file_is_not_forwarded(call, monkeypatch, content):
    monkeypatch.setattr(main, "MAX_FILE_BYTES", 10)
    response, services = call(
        {}, "POST", "/api/scan/image", files={"file": ("a.png", content, "image/png")}
    )
    assert response.status_code == 400
    assert services.requests == []


@pytest.mark.parametrize("url", ["/api/scan/image", "/api/scan/value"])
def test_missing_input(call, url):
    response, _ = call({}, "POST", url)
    assert response.status_code == 400
    assert "error" in response.json()


def test_unknown_route(call):
    response, _ = call({}, "GET", "/api/inconnu")
    assert response.status_code == 404
    assert "error" in response.json()


def test_health_does_not_depend_on_other_services(call):
    response, services = call({}, "GET", "/api/health")
    assert response.json() == {"status": "ok"}
    assert services.requests == []
