import assert from "node:assert/strict";
import test from "node:test";

import {
  MAX_FILE_BYTES,
  checkFile,
  checkValue,
  createApi,
  formatDate,
  origin,
  typeLabel,
  webLink,
} from "../public/api.js";

/** Faux fetch : mémorise l'appel et renvoie la réponse prévue. */
function fakeApi(response) {
  const calls = [];
  const api = createApi(async (url, options) => {
    calls.push({ url, options });
    if (response instanceof Error) throw response;
    return response;
  });
  return { api, calls };
}

const json = (status, body) => new Response(JSON.stringify(body), { status });

test("checkFile", () => {
  assert.equal(checkFile({ type: "image/png", size: 10 }), null);
  assert.equal(checkFile({ type: "image/jpeg", size: MAX_FILE_BYTES }), null);
  assert.match(checkFile(undefined), /Choisissez/);
  assert.match(checkFile({ type: "image/gif", size: 10 }), /PNG et JPEG/);
  assert.match(checkFile({ type: "image/png", size: MAX_FILE_BYTES + 1 }), /volumineuse/);
});

test("checkValue", () => {
  assert.equal(checkValue("4006381333931"), null);
  assert.match(checkValue("   "), /Saisissez/);
});

test("webLink n'accepte que http et https", () => {
  assert.equal(webLink("https://www.u-picardie.fr"), "https://www.u-picardie.fr/");
  assert.equal(webLink("javascript:alert(1)"), null);
  assert.equal(webLink("data:text/html,<script></script>"), null);
  assert.equal(webLink("https://a b"), null);
  assert.equal(webLink("http://"), null);
  assert.equal(webLink("bonjour"), null);
});

test("formatDate, typeLabel et origin", () => {
  assert.equal(formatDate("pas une date"), "pas une date");
  assert.equal(typeLabel("QRCODE"), "QR code");
  assert.equal(typeLabel("EAN13"), "EAN13");
  assert.match(
    origin({ source: "image", createdAt: "2026-12-10T10:00:00Z" }),
    /^image · 10\/12\/2026/,
  );
});

test("scanValue envoie du JSON", async () => {
  const { api, calls } = fakeApi(json(201, { id: 1 }));
  assert.deepEqual(await api.scanValue("abc"), { id: 1 });
  assert.equal(calls[0].url, "/api/scan/value");
  assert.equal(calls[0].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[0].options.body), { value: "abc" });
});

test("scanImage envoie le champ multipart file", async () => {
  const { api, calls } = fakeApi(json(201, { id: 2 }));
  await api.scanImage(new Blob(["x"], { type: "image/png" }));
  assert.equal(calls[0].url, "/api/scan/image");
  assert.ok(calls[0].options.body.get("file"));
});

test("list et remove", async () => {
  const list = fakeApi(json(200, []));
  assert.deepEqual(await list.api.list({ limit: 5 }), []);
  assert.equal(list.calls[0].url, "/api/scans?limit=5");

  const remove = fakeApi(new Response(null, { status: 204 }));
  assert.equal(await remove.api.remove(3), null);
  assert.equal(remove.calls[0].url, "/api/scans/3");
  assert.equal(remove.calls[0].options.method, "DELETE");
});

test("la recherche encode le texte et le type", async () => {
  const { api, calls } = fakeApi(json(200, []));
  await api.list({ q: "a&b é", type: "QRCODE" });
  const url = new URL(calls[0].url, "http://x");
  assert.equal(url.searchParams.get("q"), "a&b é");
  assert.equal(url.searchParams.get("type"), "QRCODE");
  assert.equal(url.searchParams.get("limit"), "20");
});

test("update envoie le type et la valeur", async () => {
  const { api, calls } = fakeApi(json(200, { id: 3 }));
  await api.update(3, { type: "QRCODE", value: "neuf", source: "ignorée" });
  assert.equal(calls[0].url, "/api/scans/3");
  assert.equal(calls[0].options.method, "PUT");
  assert.deepEqual(JSON.parse(calls[0].options.body), { type: "QRCODE", value: "neuf" });
});

test("le message d'erreur du serveur est repris", async () => {
  const { api } = fakeApi(json(422, { error: "EAN13 invalide" }));
  await assert.rejects(api.scanValue("1"), { message: "EAN13 invalide" });
});

test("erreurs sans JSON et panne réseau", async () => {
  await assert.rejects(fakeApi(new Response("<html>", { status: 500 })).api.list(), {
    message: "Erreur 500.",
  });
  await assert.rejects(fakeApi(new Response("<html>", { status: 200 })).api.list(), {
    message: "Réponse du serveur illisible.",
  });
  await assert.rejects(fakeApi(new TypeError("fetch failed")).api.list(), /injoignable/);
});
