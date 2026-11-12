// Zapytania do API idą przez service worker: strona OLX/Allegro jest na HTTPS, a Care w sieci lokalnej
// na HTTP – content script nie może go wołać bezpośrednio (mixed content, CORS).

const DEFAULT_API = "http://localhost:8080/api";

async function apiBase() {
  const { apiUrl } = await chrome.storage.sync.get({ apiUrl: DEFAULT_API });
  return apiUrl.replace(/\/+$/, "");
}

async function importListing(payload) {
  const base = await apiBase();
  let res;
  try {
    res = await fetch(`${base}/listings/import`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    return {
      ok: false,
      error: `Brak połączenia z Care (${base}). Czy kontenery działają i adres w ustawieniach rozszerzenia jest poprawny?`,
    };
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* brak JSON */
    }
    return { ok: false, error: `API odpowiedziało ${res.status}: ${detail}` };
  }
  return { ok: true, data: await res.json(), uiUrl: base.replace(/\/api$/, "/") };
}

/**
 * Zdjęcia pobieramy w przeglądarce użytkownika (te same, które właśnie ogląda) i wysyłamy plikami do Care.
 * Te, których przeglądarka nie zdoła pobrać, Care pobiera jednorazowo z linków.
 */
async function uploadPhotos(listingId, urls) {
  const base = await apiBase();
  const stats = { saved: 0, duplicate: 0, viaServer: 0, failed: 0 };
  const fallback = [];

  const one = async (url) => {
    let blob;
    try {
      const res = await fetch(url, { credentials: "omit" });
      if (!res.ok) throw new Error(String(res.status));
      blob = await res.blob();
    } catch {
      fallback.push(url);
      return;
    }
    const form = new FormData();
    form.append("file", blob, "photo");
    form.append("source_url", url);
    try {
      const res = await fetch(`${base}/listings/${listingId}/photos`, { method: "POST", body: form });
      if (!res.ok) throw new Error(String(res.status));
      const body = await res.json();
      stats[body.duplicate ? "duplicate" : "saved"] += 1;
    } catch {
      stats.failed += 1;
    }
  };

  // kilka naraz, żeby nie obciążać ani przeglądarki, ani serwisu
  const queue = urls.slice(0, 20);
  const workers = Array.from({ length: 3 }, async () => {
    while (queue.length) await one(queue.shift());
  });
  await Promise.all(workers);

  if (fallback.length) {
    try {
      await fetch(`${base}/listings/${listingId}/photos/fetch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ urls: fallback }),
      });
      stats.viaServer = fallback.length;
    } catch {
      stats.failed += fallback.length;
    }
  }
  return stats;
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "import") {
    importListing(msg.payload).then(sendResponse);
    return true; // odpowiedź asynchroniczna
  }
  if (msg?.type === "photos") {
    uploadPhotos(msg.listingId, msg.urls).then(sendResponse);
    return true;
  }
  return false;
});
