// Fonctions sans accès à la page : elles sont testées avec `node --test`.

export const MAX_FILE_BYTES = 10 * 1024 * 1024;
const FILE_TYPES = ["image/png", "image/jpeg"];

/** Renvoie un message d'erreur, ou null si le fichier peut être envoyé. */
export function checkFile(file) {
  if (!file) return "Choisissez une image.";
  if (!FILE_TYPES.includes(file.type)) return "Seules les images PNG et JPEG sont acceptées.";
  if (file.size > MAX_FILE_BYTES) return "Image trop volumineuse (10 Mo maximum).";
  return null;
}

export function checkValue(value) {
  return value.trim() ? null : "Saisissez une valeur.";
}

/** Adresse cliquable seulement pour http et https (jamais javascript:, data:...). */
export function webLink(value) {
  if (!/^https?:\/\/\S+$/i.test(value)) return null;
  try {
    return new URL(value).href;
  } catch {
    return null;
  }
}

export function formatDate(iso) {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString("fr-FR");
}

export function typeLabel(type) {
  return type === "QRCODE" ? "QR code" : type;
}

/** D'où vient le scan, et quand. */
export function origin(scan) {
  const source = scan.source === "image" ? "image" : "saisie";
  return `${source} · ${formatDate(scan.createdAt)}`;
}

export function createApi(fetchFn = (...args) => fetch(...args)) {
  async function request(url, options) {
    let response;
    try {
      response = await fetchFn(url, options);
    } catch {
      throw new Error("Serveur injoignable. Vérifiez votre connexion.");
    }
    if (response.status === 204) return null;

    const body = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(body?.error ?? `Erreur ${response.status}.`);
    }
    if (body === null) throw new Error("Réponse du serveur illisible.");
    return body;
  }

  return {
    scanImage(file) {
      const form = new FormData();
      form.append("file", file);
      return request("/api/scan/image", { method: "POST", body: form });
    },
    scanValue(value) {
      return request("/api/scan/value", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ value }),
      });
    },
    list({ limit = 20, q = "", type = "" } = {}) {
      const params = new URLSearchParams({ limit });
      if (q) params.set("q", q);
      if (type) params.set("type", type);
      return request(`/api/scans?${params}`);
    },
    update(id, { type, value }) {
      return request(`/api/scans/${encodeURIComponent(id)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ type, value }),
      });
    },
    remove(id) {
      return request(`/api/scans/${encodeURIComponent(id)}`, { method: "DELETE" });
    },
  };
}
