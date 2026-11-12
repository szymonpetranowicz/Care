const DEFAULT_API = "http://localhost:8080/api";
const input = document.getElementById("api");
const status = document.getElementById("status");

function show(text, ok) {
  status.textContent = text;
  status.className = `status ${ok ? "ok" : "bad"}`;
}

chrome.storage.sync.get({ apiUrl: DEFAULT_API }).then(({ apiUrl }) => {
  input.value = apiUrl;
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

  await chrome.storage.sync.set({ apiUrl });
  try {
    const res = await fetch(`${apiUrl}/health`);
    const body = await res.json();
    show(body.status === "ok" ? "Połączono z Care ✓" : `Odpowiedź: ${JSON.stringify(body)}`, body.status === "ok");
  } catch {
    show(`Zapisano, ale brak połączenia z ${apiUrl}. Czy Care działa?`, false);
  }
};
