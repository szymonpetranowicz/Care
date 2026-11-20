const DEFAULT_API = "http://localhost:8080/api";
const input = document.getElementById("api");
const userInput = document.getElementById("user");
const passInput = document.getElementById("pass");
const status = document.getElementById("status");

function show(text, ok) {
  status.textContent = text;
  status.className = `status ${ok ? "ok" : "bad"}`;
}

/** Nagłówek HTTP Basic; TextEncoder, bo btoa nie przyjmuje polskich znaków. */
function basicAuth(user, pass) {
  const bytes = new TextEncoder().encode(`${user}:${pass}`);
  return "Basic " + btoa(String.fromCharCode(...bytes));
}

const closeBtn = document.getElementById("close-collected");
const closeInfo = document.getElementById("close-info");

async function refreshCollected() {
  const res = await chrome.runtime.sendMessage({ type: "collectedCount" });
  const n = res?.count ?? 0;
  closeBtn.textContent = `Zamknij zebrane karty (${n})`;
  closeBtn.disabled = n === 0;
}
refreshCollected();
closeBtn.onclick = async () => {
  closeBtn.disabled = true;
  const res = await chrome.runtime.sendMessage({ type: "closeCollected" });
  closeInfo.textContent = `Zamknięto ${res?.closed ?? 0} kart.`;
  refreshCollected();
};

const promoteBtn = document.getElementById("promote-opened");
const promoteInfo = document.getElementById("promote-info");
chrome.runtime.sendMessage({ type: "openedCount" }).then((res) => {
  const n = res?.count ?? 0;
  promoteBtn.textContent = `Dodaj do Care otwarte wcześniej (${n})`;
  promoteBtn.disabled = n === 0;
});
promoteBtn.onclick = async () => {
  promoteBtn.disabled = true;
  promoteInfo.textContent = "Dodaję…";
  const res = await chrome.runtime.sendMessage({ type: "promoteOpened" });
  if (!res?.ok) {
    promoteInfo.textContent = res?.error || "Błąd";
    promoteBtn.disabled = false;
    return;
  }
  const d = res.data;
  promoteInfo.textContent =
    `Dodano ${d.added}. Już w Care: ${d.already}. Poza kolejką: ${d.not_in_queue}. Pominięte (akcesoria itp.): ${d.excluded}.`;
};

const uiMode = document.getElementById("ui-mode");
const uiSide = document.getElementById("ui-side");
chrome.storage.sync.get({ uiMode: "full", uiSide: "right" }).then((v) => {
  uiMode.value = v.uiMode;
  uiSide.value = v.uiSide;
});
uiMode.onchange = () => chrome.storage.sync.set({ uiMode: uiMode.value });
uiSide.onchange = () => chrome.storage.sync.set({ uiSide: uiSide.value });

const autoInput = document.getElementById("auto");

chrome.storage.sync.get({ apiUrl: DEFAULT_API, autoImport: false }).then(({ apiUrl, autoImport }) => {
  input.value = apiUrl;
  autoInput.checked = autoImport;
});

const collectInput = document.getElementById("collect");
chrome.storage.sync.get({ collectResults: true }).then(({ collectResults }) => {
  collectInput.checked = collectResults;
});
collectInput.onchange = async () => {
  await chrome.storage.sync.set({ collectResults: collectInput.checked });
  show(collectInput.checked ? "Zbieranie z wyników włączone ✓" : "Zbieranie z wyników wyłączone", true);
};

const autoCloseInput = document.getElementById("autoclose");
chrome.storage.sync.get({ autoClose: false }).then(({ autoClose }) => {
  autoCloseInput.checked = autoClose;
});
autoCloseInput.onchange = async () => {
  await chrome.storage.sync.set({ autoClose: autoCloseInput.checked });
  show(autoCloseInput.checked ? "Automatyczne zamykanie włączone ✓" : "Automatyczne zamykanie wyłączone", true);
};

// Przełącznik działa od razu, bez klikania "Zapisz"
autoInput.onchange = async () => {
  await chrome.storage.sync.set({ autoImport: autoInput.checked });
  show(autoInput.checked ? "Automatyczne dodawanie włączone ✓" : "Automatyczne dodawanie wyłączone", true);
};
// Dane logowania tylko lokalnie (storage.local) – nie synchronizujemy ich z kontem Google
chrome.storage.local.get({ authUser: "care", authPass: "" }).then(({ authUser, authPass }) => {
  userInput.value = authUser;
  passInput.value = authPass;
});

document.getElementById("save").onclick = async () => {
  const apiUrl = (input.value.trim() || DEFAULT_API).replace(/\/+$/, "");
  let origin;
  try {
    origin = new URL(apiUrl).origin;
  } catch {
    return show("Nieprawidłowy adres.", false);
  }
  // Adres inny niż localhost wymaga zgody użytkownika na dostęp do tego hosta
  const granted = await chrome.permissions.request({ origins: [`${origin}/*`] });
  if (!granted) return show("Bez uprawnienia do tego adresu rozszerzenie nie połączy się z Care.", false);

  const authUser = userInput.value.trim();
  const authPass = passInput.value;
  await chrome.storage.sync.set({ apiUrl });
  await chrome.storage.local.set({ authUser, authPass });
  try {
    const headers = authPass ? { Authorization: basicAuth(authUser, authPass) } : {};
    const res = await fetch(`${apiUrl}/health`, { headers });
    if (res.status === 401) return show("Care wymaga hasła – sprawdź użytkownika i hasło.", false);
    const body = await res.json();
    show(body.status === "ok" ? "Połączono z Care ✓" : `Odpowiedź: ${JSON.stringify(body)}`, body.status === "ok");
  } catch {
    show(`Zapisano, ale brak połączenia z ${apiUrl}. Czy Care działa?`, false);
  }
};
