// Zapytania do API idą przez service worker: strona OLX/Allegro jest na HTTPS, a Care w sieci lokalnej
// na HTTP – content script nie może go wołać bezpośrednio (mixed content, CORS).

const DEFAULT_API = "http://localhost:8080/api";

async function apiBase() {
  const { apiUrl } = await chrome.storage.sync.get({ apiUrl: DEFAULT_API });
  return apiUrl.replace(/\/+$/, "");
}

/** Nagłówek HTTP Basic, gdy w ustawieniach jest hasło (Care za hasłem w sieci lokalnej). */
async function authHeaders() {
  const { authUser, authPass } = await chrome.storage.local.get({ authUser: "care", authPass: "" });
  if (!authPass) return {};
  const bytes = new TextEncoder().encode(`${authUser}:${authPass}`);
  return { Authorization: "Basic " + btoa(String.fromCharCode(...bytes)) };
}

/** fetch do Care z logowaniem. `init.headers` są dokładane do nagłówka autoryzacji. */
async function careFetch(path, init = {}) {
  const base = await apiBase();
  const headers = { ...(await authHeaders()), ...(init.headers || {}) };
  return fetch(`${base}${path}`, { ...init, headers });
}

/** Wywołanie JSON z czytelnym komunikatem błędu dla panelu. */
async function callJson(path, payload) {
  const base = await apiBase();
  let res;
  try {
    res = await careFetch(path, {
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
  if (res.status === 401) {
    return { ok: false, error: "Care wymaga hasła – wpisz je w ustawieniach rozszerzenia (kliknij ikonę)." };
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
      const res = await careFetch(`/listings/${listingId}/photos`, { method: "POST", body: form });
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
      await careFetch(`/listings/${listingId}/photos/fetch`, {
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

/**
 * Otwiera kolejne ogłoszenia z kolejki w kartach w tle – na wyraźne kliknięcie użytkownika, maks. 10 naraz.
 * Karty zostają otwarte (nic nie zamykamy samo); już otwarte w tej sesji przeglądarki pomijamy.
 */
async function openBatch({ exclude, damagedOnly, count }) {
  const limit = Math.min(Number(count) || 10, 10);
  let items;
  try {
    const res = await careFetch(`/pending?damaged_only=${!!damagedOnly}`);
    if (!res.ok) return { ok: false, error: `API odpowiedziało ${res.status}` };
    items = (await res.json()).items;
  } catch {
    return { ok: false, error: "Brak połączenia z Care" };
  }
  const { openedUrls = [] } = await chrome.storage.session.get("openedUrls");
  const opened = new Set(openedUrls);
  if (exclude) opened.add(exclude);
  const batch = items.filter((i) => !opened.has(i.url)).slice(0, limit);
  const mark = `#care-queue${damagedOnly ? "-d" : ""}`;
  for (const item of batch) {
    await chrome.tabs.create({ url: item.url + mark, active: false });
    opened.add(item.url);
  }
  await chrome.storage.session.set({ openedUrls: [...opened].slice(-500) });
  return { ok: true, opened: batch.length };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "import") {
    callJson("/listings/import", msg.payload).then(sendResponse);
    return true; // odpowiedź asynchroniczna
  }
  if (msg?.type === "openBatch") {
    openBatch(msg).then(sendResponse);
    return true;
  }
  if (msg?.type === "queueCount") {
    careFetch(`/pending?damaged_only=${!!msg.damagedOnly}`)
      .then(async (r) => (r.ok ? { ok: true, data: await r.json() } : { ok: false }))
      .catch(() => ({ ok: false }))
      .then(sendResponse);
    return true;
  }
  if (msg?.type === "queue") {
    callJson("/pending/advance", msg.payload).then(sendResponse);
    return true;
  }
  if (msg?.type === "pending") {
    callJson("/pending", msg.payload).then(sendResponse);
    return true;
  }
  if (msg?.type === "reference") {
    callJson("/reference-prices", msg.payload).then(sendResponse);
    return true;
  }
  if (msg?.type === "photos") {
    uploadPhotos(msg.listingId, msg.urls).then(sendResponse);
    return true;
  }
  return false;
});
