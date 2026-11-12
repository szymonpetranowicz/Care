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

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "import") {
    importListing(msg.payload).then(sendResponse);
    return true; // odpowiedź asynchroniczna
  }
  return false;
});
