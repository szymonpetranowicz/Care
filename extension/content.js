/* global careExtract, careDetectSource */

(() => {
  const VERDICT = { buy: "Kupuj", maybe: "Może", ask: "Dopytaj", donor: "Dawca", skip: "Pomiń" };
  const DIFFICULTY = {
    low: "łatwa",
    medium: "średnia",
    high: "trudna (płyta)",
    blocked: "zablokowany",
    unknown: "nieznana",
  };

  const host = document.createElement("div");
  host.id = "ill-take-care-root";
  const root = host.attachShadow({ mode: "closed" });
  root.innerHTML = `
    <style>
      :host { all: initial; }
      * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
      .fab {
        position: fixed; right: 20px; bottom: 20px; z-index: 2147483646;
        background: #15803d; color: #fff; border: none; border-radius: 999px;
        padding: 12px 18px; font-size: 15px; font-weight: 600; cursor: pointer;
        box-shadow: 0 6px 20px rgba(0,0,0,.25);
      }
      .fab:hover { filter: brightness(1.08); }
      .panel {
        position: fixed; right: 20px; bottom: 76px; z-index: 2147483647;
        width: min(420px, calc(100vw - 32px)); max-height: calc(100vh - 110px); overflow: auto;
        background: #fff; color: #1b1f24; border: 1px solid #e2e5ea; border-radius: 12px;
        padding: 16px; box-shadow: 0 12px 40px rgba(0,0,0,.25); font-size: 14px; line-height: 1.45;
      }
      .panel[hidden] { display: none; }
      h2 { font-size: 16px; margin: 0 0 12px; }
      label { display: block; color: #6a7380; font-size: 12px; margin-bottom: 10px; }
      input, textarea {
        width: 100%; margin-top: 3px; padding: 7px 9px; font-size: 13px; color: #1b1f24;
        border: 1px solid #d4d8de; border-radius: 7px; background: #fff;
      }
      textarea { resize: vertical; }
      .row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
      button.b { border: 1px solid #d4d8de; background: #fff; color: #1b1f24; border-radius: 7px; padding: 7px 12px; cursor: pointer; font-size: 13px; }
      button.primary { background: #15803d; border-color: #15803d; color: #fff; }
      button:disabled { opacity: .6; cursor: progress; }
      .hint { color: #6a7380; font-size: 12px; margin: 0 0 10px; }
      .err { background: #fee2e2; color: #991b1b; padding: 8px 10px; border-radius: 7px; margin: 8px 0; }
      .verdict { display: inline-block; font-weight: 700; padding: 3px 10px; border-radius: 999px; font-size: 14px; }
      .v-buy { background: #dcfce7; color: #166534; } .v-maybe { background: #fef9c3; color: #854d0e; }
      .v-ask { background: #dbeafe; color: #1e40af; } .v-donor { background: #f3e8ff; color: #6b21a8; }
      .v-skip { background: #f1f5f9; color: #475569; }
      .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin: 10px 0; }
      .stat { background: #f3f4f6; border-radius: 7px; padding: 6px 8px; }
      .stat small { display: block; color: #6a7380; font-size: 11px; }
      .quote { white-space: pre-wrap; background: #f3f4f6; border-radius: 7px; padding: 8px 10px; font-size: 13px; }
      ul { margin: 6px 0; padding-left: 18px; color: #4b5563; font-size: 12px; }
      a { color: #2563eb; }
    </style>
    <button class="fab" part="fab">I'll take care</button>
    <div class="panel" hidden></div>
  `;
  const fab = root.querySelector(".fab");
  const panel = root.querySelector(".panel");

  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const num = (v) => (v == null ? "?" : Math.round(v).toLocaleString("pl-PL"));
  const range = (min, max) => (min == null && max == null ? "–" : `${num(min)} – ${num(max)} zł`);

  /** ISO → "RRRR-MM-DD" w czasie lokalnym (dla <input type="date">). */
  const localDate = (iso) => {
    if (!iso) return "";
    const x = new Date(iso);
    return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
  };

  function showForm() {
    const d = careExtract();
    const origDate = localDate(d.posted_at);
    panel.innerHTML = `
      <h2>Wyślij do Care</h2>
      <p class="hint">Sprawdź i popraw dane. Jeśli opis się nie wczytał, zaznacz go na stronie myszką i kliknij przycisk ponownie.</p>
      <label>Tytuł <input name="title" value="${esc(d.title)}"></label>
      <label>Cena (zł) <input name="price" inputmode="decimal" value="${esc(d.price_pln ?? "")}"></label>
      <label>Data dodania ogłoszenia ${origDate ? "" : "(nie odczytano – uzupełnij)"}
        <input name="posted" type="date" value="${origDate}"></label>
      <label>Opis <textarea name="description" rows="8">${esc(d.description)}</textarea></label>
      <p class="hint">Źródło: ${esc(d.source)} · zdjęć: ${d.photos.length}</p>
      <div class="err" hidden></div>
      <div class="row">
        <button class="b primary send">Oceń</button>
        <button class="b cancel">Anuluj</button>
      </div>`;
    panel.hidden = false;

    panel.querySelector(".cancel").onclick = () => (panel.hidden = true);
    panel.querySelector(".send").onclick = async (ev) => {
      const btn = ev.currentTarget;
      const err = panel.querySelector(".err");
      const price = panel.querySelector('[name="price"]').value.trim().replace(",", ".");
      const payload = {
        ...d,
        title: panel.querySelector('[name="title"]').value.trim(),
        description: panel.querySelector('[name="description"]').value.trim(),
        price_pln: price ? Number(price) : null,
      };
      const posted = panel.querySelector('[name="posted"]').value;
      // niezmieniona data → zachowujemy dokładną godzinę ze strony
      payload.posted_at = !posted ? null : posted === origDate ? d.posted_at : new Date(`${posted}T12:00`).toISOString();
      if (!payload.title) {
        err.textContent = "Tytuł jest wymagany.";
        err.hidden = false;
        return;
      }
      btn.disabled = true;
      btn.textContent = "Analizuję… (do ~1 min)";
      err.hidden = true;
      const res = await chrome.runtime.sendMessage({ type: "import", payload });
      if (!res?.ok) {
        err.textContent = res?.error || "Nieznany błąd";
        err.hidden = false;
        btn.disabled = false;
        btn.textContent = "Oceń";
        return;
      }
      showResult(res.data, res.uiUrl);
      savePhotos(res.data.id, d.photos);
    };
  }

  async function savePhotos(listingId, urls) {
    const line = panel.querySelector(".photos");
    if (!line) return;
    if (!urls.length) {
      line.textContent = "Zdjęcia: nie znaleziono na stronie.";
      return;
    }
    line.textContent = `Zdjęcia: zapisuję ${urls.length}…`;
    const s = await chrome.runtime.sendMessage({ type: "photos", listingId, urls });
    const parts = [`zapisane ${s.saved}`];
    if (s.duplicate) parts.push(`już były ${s.duplicate}`);
    if (s.viaServer) parts.push(`pobiera Care ${s.viaServer}`);
    if (s.failed) parts.push(`błąd ${s.failed}`);
    line.textContent = `Zdjęcia: ${parts.join(", ")}.`;
  }

  function showResult(d, uiUrl) {
    const a = d.assessments?.[0];
    const q = d.questions?.find((x) => x.status === "draft" || x.status === "sent");
    panel.innerHTML = `
      <h2>${esc(d.title)}</h2>
      ${
        a
          ? `<span class="verdict v-${a.verdict}">${VERDICT[a.verdict] ?? a.verdict}</span>
        <div class="stats">
          <div class="stat"><small>Oczekiwany zysk</small>${range(a.expected_profit_min, a.expected_profit_max)}</div>
          <div class="stat"><small>Trudność</small>${DIFFICULTY[a.difficulty] ?? a.difficulty}</div>
          <div class="stat"><small>Szansa naprawy</small>${a.success_probability != null ? Math.round(a.success_probability * 100) + "%" : "–"}</div>
          <div class="stat"><small>Pewność oceny</small>${Math.round(a.confidence * 100)}%</div>
        </div>
        <ul>${a.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`
          : "<p>Brak oceny.</p>"
      }
      ${
        q
          ? `<p><strong>Pytanie do sprzedającego:</strong></p>
        <div class="quote">${esc(q.text)}</div>
        <div class="row"><button class="b primary copy">Kopiuj pytanie</button></div>`
          : ""
      }
      <p class="hint photos"></p>
      <div class="row">
        <a href="${esc(uiUrl)}#/listing/${d.id}" target="_blank" rel="noreferrer">Otwórz w Care ↗</a>
        <button class="b close">Zamknij</button>
      </div>`;
    panel.querySelector(".close").onclick = () => (panel.hidden = true);
    const copy = panel.querySelector(".copy");
    if (copy) {
      copy.onclick = async () => {
        await navigator.clipboard.writeText(q.text);
        copy.textContent = "Skopiowano ✓";
      };
    }
  }

  // preventDefault na mousedown – kliknięcie nie kasuje zaznaczenia tekstu na stronie
  fab.addEventListener("mousedown", (e) => e.preventDefault());
  fab.onclick = showForm;

  // Serwisy to aplikacje SPA – URL zmienia się bez przeładowania, więc przycisk pokazujemy tylko na stronie oferty.
  let lastHref = "";
  const sync = () => {
    if (location.href === lastHref) return;
    lastHref = location.href;
    const isOffer = !!careDetectSource(location.href);
    if (isOffer && !host.isConnected) document.documentElement.appendChild(host);
    if (!isOffer && host.isConnected) host.remove();
    panel.hidden = true;
  };
  sync();
  setInterval(sync, 1000);
})();
