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
async function openBatch({ exclude, suffix = "", filter = "all", count }) {
  const limit = Math.min(Number(count) || 10, 10);
  let items;
  try {
    const res = await careFetch(`/pending?filter=${encodeURIComponent(filter)}`);
    if (!res.ok) return { ok: false, error: `API odpowiedziało ${res.status}` };
    items = (await res.json()).items;
  } catch {
    return { ok: false, error: "Brak połączenia z Care" };
  }
  const { openedUrls = [] } = await chrome.storage.session.get("openedUrls");
  const opened = new Set(openedUrls);
  if (exclude) opened.add(exclude);
  const batch = items.filter((i) => !opened.has(i.url)).slice(0, limit);
  const mark = `#care-queue${suffix}`;
  const tabIds = [];
  for (const item of batch) {
    const tab = await chrome.tabs.create({ url: item.url + mark, active: false });
    tabIds.push(tab.id);
    opened.add(item.url);
  }
  await chrome.storage.session.set({ openedUrls: [...opened].slice(-500), batchTabs: tabIds });
  await chrome.storage.local.set({ queueSuffix: suffix }); // skrót klawiszowy użyje tego samego trybu
  await updateBadge();
  return { ok: true, opened: batch.length, remaining: Math.max(0, items.length - batch.length) };
}

// tryb kolejki po przyrostku znacznika (#care-queue-d itd.) – jak w content.js
const QUEUE_FILTERS = { "": "all", "-d": "damaged", "-o": "deals", "-w": "working", "-a": "everything" };

/** Skrót Alt+Shift+N: kolejne 10 z kolejki – zawsze na polecenie użytkownika, nigdy samo. */
async function openNextBatchFromShortcut() {
  const { queueSuffix = "" } = await chrome.storage.local.get("queueSuffix");
  const res = await openBatch({ suffix: queueSuffix, filter: QUEUE_FILTERS[queueSuffix] || "all", count: 10 });
  if (!res.ok || !res.opened) {
    await chrome.action.setBadgeBackgroundColor({ color: res.ok ? "#64748b" : "#b91c1c" });
    await chrome.action.setBadgeText({ text: res.ok ? "0" : "!" });
    await chrome.action.setTitle({ title: res.ok ? "Kolejka pusta" : `Care: ${res.error}` });
  }
}

/**
 * Licznik na ikonie rozszerzenia: ile kart z bieżącej porcji jeszcze nie zapisało danych.
 * "✓" – porcja zebrana, można wcisnąć Alt+Shift+N po kolejne 10.
 */
async function updateBadge() {
  const { batchTabs = [], collectedTabs = {} } = await chrome.storage.session.get(["batchTabs", "collectedTabs"]);
  if (!batchTabs.length) {
    await chrome.action.setBadgeText({ text: "" });
    return;
  }
  let left = 0;
  for (const id of batchTabs) {
    try {
      await chrome.tabs.get(id);
      if (!(id in collectedTabs)) left += 1;
    } catch {
      /* karta zamknięta – po zebraniu (automatycznie) albo przez użytkownika */
    }
  }
  await chrome.action.setBadgeBackgroundColor({ color: left ? "#2563eb" : "#15803d" });
  await chrome.action.setBadgeText({ text: left ? String(left) : "✓" });
  await chrome.action.setTitle({
    title: left ? `Care: zbieram – ${left} z porcji` : "Care: porcja zebrana – Alt+Shift+N po kolejne 10",
  });
}

/** Sprawdzanie aktualności: kolejne najdawniej potwierdzone ogłoszenia w kartach – na kliknięcie, maks. 10. */
async function openCheckBatch({ exclude, count }) {
  const { checkedIds = [] } = await chrome.storage.session.get("checkedIds");
  const skip = new Set(checkedIds);
  if (exclude) skip.add(Number(exclude));
  const limit = Math.min(Number(count) || 9, 10);
  let items;
  try {
    const res = await careFetch(`/listings/check-queue?limit=${limit}&exclude=${[...skip].join(",")}`);
    if (!res.ok) return { ok: false, error: `API odpowiedziało ${res.status}` };
    items = (await res.json()).items;
  } catch {
    return { ok: false, error: "Brak połączenia z Care" };
  }
  for (const item of items) {
    await chrome.tabs.create({ url: `${item.url}#care-check-${item.id}`, active: false });
    skip.add(item.id);
  }
  await chrome.storage.session.set({ checkedIds: [...skip].slice(-1000) });
  return { ok: true, opened: items.length };
}

/** Adresy ogłoszeń otwartych w tej sesji przeglądarki (porcje z kolejki + karty z zebranymi danymi). */
async function openedUrlsAll() {
  const { openedUrls = [], collectedTabs = {} } = await chrome.storage.session.get(["openedUrls", "collectedTabs"]);
  return [...new Set([...openedUrls, ...Object.values(collectedTabs)].map((u) => (u || "").split("#")[0]))].filter(
    (u) => /\/(d\/)?oferta\//.test(u),
  );
}

// ---------- karty, z których dane trafiły już do Care ----------
// Zamykane wyłącznie na kliknięcie użytkownika (przycisk w okienku rozszerzenia / skrót klawiszowy) i tylko,
// jeśli karta nadal pokazuje tę samą stronę, z której zebrano dane.

const pageKey = (url) => (url || "").split("#")[0];

async function markCollected(tab) {
  if (!tab?.id || !tab.url) return;
  const { collectedTabs = {} } = await chrome.storage.session.get("collectedTabs");
  collectedTabs[tab.id] = pageKey(tab.url);
  await chrome.storage.session.set({ collectedTabs });
  await updateBadge();
}

/** Karty nadal pokazujące zebraną stronę. */
async function collectedTabIds() {
  const { collectedTabs = {} } = await chrome.storage.session.get("collectedTabs");
  const ids = [];
  for (const [id, url] of Object.entries(collectedTabs)) {
    try {
      const tab = await chrome.tabs.get(Number(id));
      if (pageKey(tab.url) === url) ids.push(tab.id);
    } catch {
      /* karta już zamknięta */
    }
  }
  return ids;
}

async function closeCollected() {
  const ids = await collectedTabIds();
  if (ids.length) await chrome.tabs.remove(ids);
  await chrome.storage.session.set({ collectedTabs: {} });
  return { ok: true, closed: ids.length };
}

chrome.tabs.onRemoved.addListener(async (tabId) => {
  const { collectedTabs = {} } = await chrome.storage.session.get("collectedTabs");
  if (tabId in collectedTabs) {
    delete collectedTabs[tabId];
    await chrome.storage.session.set({ collectedTabs });
  }
  await updateBadge();
});

chrome.commands?.onCommand.addListener((command) => {
  if (command === "close-collected") closeCollected();
  if (command === "open-next-batch") openNextBatchFromShortcut();
});

/** Wywołanie API; po sukcesie karta, z której przyszło, jest oznaczana jako zebrana. */
function collect(promise, sender, sendResponse, type) {
  promise.then(async (res) => {
    if (res?.ok) {
      await markCollected(sender.tab);
      maybeAutoClose(type, sender.tab);
    }
    sendResponse(res);
  });
  return true; // odpowiedź asynchroniczna
}

/**
 * Opcjonalne automatyczne zamykanie karty ogłoszenia po zebraniu danych (ustawienie, domyślnie wyłączone).
 * Nigdy karty, na którą użytkownik patrzy (aktywnej), i nigdy list wyników – tylko pojedyncze ogłoszenia w tle.
 */
async function maybeAutoClose(type, tab) {
  if (!tab?.id || !["import", "alive", "gone", "goneByUrl"].includes(type)) return;
  const { autoClose, autoImport } = await chrome.storage.sync.get({ autoClose: false, autoImport: false });
  if (!autoClose) return;
  if (type === "alive" && autoImport) return; // za chwilę przyjdzie import tej strony – zamkniemy po nim
  const url = pageKey(tab.url);
  setTimeout(async () => {
    try {
      const t = await chrome.tabs.get(tab.id);
      if (!t.active && pageKey(t.url) === url) await chrome.tabs.remove(tab.id);
    } catch {
      /* karta już zamknięta */
    }
  }, 4000); // chwila na wysłanie zdjęć i podgląd znacznika
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type === "openedCount") {
    openedUrlsAll().then((urls) => sendResponse({ ok: true, count: urls.length }));
    return true;
  }
  if (msg?.type === "promoteOpened") {
    openedUrlsAll()
      .then((urls) => callJson("/pending/promote", { urls }))
      .then(sendResponse);
    return true;
  }
  if (msg?.type === "collectedCount") {
    collectedTabIds().then((ids) => sendResponse({ ok: true, count: ids.length }));
    return true;
  }
  if (msg?.type === "closeCollected") {
    closeCollected().then(sendResponse);
    return true;
  }
  if (msg?.type === "import") {
    return collect(callJson("/listings/import", msg.payload), sender, sendResponse, "import");
  }
  if (msg?.type === "alive") {
    return collect(callJson(`/listings/${Number(msg.id)}/alive`, {}), sender, sendResponse, "alive");
  }
  if (msg?.type === "gone") {
    return collect(callJson(`/listings/${Number(msg.id)}/gone`, {}), sender, sendResponse, "gone");
  }
  if (msg?.type === "goneByUrl") {
    return collect(callJson("/listings/gone-by-url", { url: msg.url }), sender, sendResponse, "goneByUrl");
  }
  if (msg?.type === "openCheckBatch") {
    openCheckBatch(msg).then(sendResponse);
    return true;
  }
  if (msg?.type === "openBatch") {
    openBatch(msg).then(sendResponse);
    return true;
  }
  if (msg?.type === "queueCount") {
    careFetch(`/pending?filter=${encodeURIComponent(msg.filter || "all")}`)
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
    return collect(callJson("/pending", msg.payload), sender, sendResponse);
  }
  if (msg?.type === "reference") {
    return collect(callJson("/reference-prices", msg.payload), sender, sendResponse);
  }
  if (msg?.type === "photos") {
    uploadPhotos(msg.listingId, msg.urls).then(sendResponse);
    return true;
  }
  return false;
});
