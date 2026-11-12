/* global careExtract, careDetectSource, careExtractResults, careIsResultsPage */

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
      .dock {
        position: fixed; right: 20px; bottom: 20px; z-index: 2147483646;
        display: flex; align-items: center; gap: 8px;
      }
      .chip {
        max-width: min(360px, calc(100vw - 200px)); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        border: 1px solid rgba(0,0,0,.08); border-radius: 999px; padding: 8px 12px; font-size: 13px; font-weight: 600;
        background: #fff; color: #1b1f24; cursor: pointer; box-shadow: 0 4px 14px rgba(0,0,0,.18);
      }
      .chip[hidden] { display: none; }
      .chip.busy { color: #6a7380; font-weight: 500; cursor: progress; }
      .chip.muted { color: #6a7380; font-weight: 500; }
      .chip.err { background: #fee2e2; color: #991b1b; }
      .queue {
        display: flex; align-items: center; gap: 6px; padding: 5px 6px 5px 12px; border-radius: 999px;
        background: #1e3a8a; color: #fff; font-size: 13px; box-shadow: 0 4px 14px rgba(0,0,0,.25);
      }
      .queue[hidden] { display: none; }
      .queue button {
        border: none; border-radius: 999px; padding: 6px 12px; font-size: 13px; font-weight: 600; cursor: pointer;
        background: #fff; color: #1e3a8a;
      }
      .queue button.batch { background: #c7d2fe; }
      .queue button.end { background: transparent; color: #c7d2fe; padding: 6px 8px; }
      .queue button:disabled { opacity: .6; cursor: progress; }
      .fab {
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
    <div class="dock">
      <div class="queue" hidden>
        <span class="qtext">Kolejka</span>
        <button class="next" title="Następne ogłoszenie z kolejki „Nowe w wynikach” (to znika z kolejki)">Następne →</button>
        <button class="batch" title="Otwórz 10 kolejnych ogłoszeń z kolejki w nowych kartach (karty zostają otwarte)">+10 kart</button>
        <button class="end" title="Zakończ przeglądanie kolejki">✕</button>
      </div>
      <button class="chip" hidden></button>
      <button class="fab" part="fab">I'll take care</button>
    </div>
    <div class="panel" hidden></div>
  `;
  const fab = root.querySelector(".fab");
  const chip = root.querySelector(".chip");
  const queueBar = root.querySelector(".queue");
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
        <button class="b ref" title="To ogłoszenie SPRAWNEGO egzemplarza – zapisz jego cenę do kalibracji wycen">Sprawny – zapisz cenę</button>
        <button class="b cancel">Anuluj</button>
      </div>`;
    panel.hidden = false;

    panel.querySelector(".cancel").onclick = () => (panel.hidden = true);
    panel.querySelector(".ref").onclick = async (ev) => {
      const btn = ev.currentTarget;
      const err = panel.querySelector(".err");
      const price = Number(panel.querySelector('[name="price"]').value.trim().replace(",", "."));
      const title = panel.querySelector('[name="title"]').value.trim();
      if (!title || !price) {
        err.textContent = "Do ceny referencyjnej potrzebny jest tytuł i cena.";
        err.hidden = false;
        return;
      }
      btn.disabled = true;
      btn.textContent = "Zapisuję…";
      err.hidden = true;
      const res = await chrome.runtime.sendMessage({
        type: "reference",
        payload: {
          source: d.source,
          url: d.url,
          title,
          description: panel.querySelector('[name="description"]').value.trim(),
          price_pln: price,
          params: d.params || {},
        },
      });
      if (!res?.ok) {
        err.textContent = res?.error || "Nieznany błąd";
        err.hidden = false;
        btn.disabled = false;
        btn.textContent = "Sprawny – zapisz cenę";
        return;
      }
      showReference(res.data);
    };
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

  function showReference({ reference: r, model: m }) {
    const conf = [r.ram_gb && `${r.ram_gb} GB RAM`, r.storage_gb && `${r.storage_gb} GB`].filter(Boolean).join(", ");
    const status = m.used
      ? `Wyceny tego modelu liczone z rynku: <strong>${range(m.min, m.max)}</strong> (z ${m.count} cen).`
      : `Cen dla tego modelu: ${m.count}/3 – od 3 wyceny zaczną korzystać z rynku zamiast katalogu.`;
    panel.innerHTML = `
      <h2>Zapisano cenę sprawnego ✓</h2>
      <p><strong>${esc(m.name)}</strong><br>
        ${num(r.price_pln)} zł${conf ? ` · ${esc(conf)}` : ""}
        ${r.base_price_pln !== r.price_pln ? ` · w konfiguracji bazowej ≈ ${num(r.base_price_pln)} zł` : ""}</p>
      <p class="hint">${status}<br>Katalog: ${m.catalog ? range(m.catalog[0], m.catalog[1]) : "–"}</p>
      <div class="row"><button class="b close">Zamknij</button></div>`;
    panel.querySelector(".close").onclick = () => (panel.hidden = true);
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
          <div class="stat"><small>Oczekiwany zysk</small>${a.expected_profit_max == null ? "brak wyceny" : range(a.expected_profit_min, a.expected_profit_max)}</div>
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

  // ---------- automatyczne dodawanie (opcja w ustawieniach rozszerzenia) ----------
  // Czyta wyłącznie stronę, którą użytkownik sam otworzył – żadnych dodatkowych zapytań do serwisu.

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function setChip(text, cls, title, onClick) {
    chip.textContent = text;
    chip.className = `chip ${cls || ""}`;
    chip.title = title || "";
    chip.onclick = onClick || null;
    chip.hidden = false;
  }

  async function autoImport(href) {
    const { autoImport: enabled } = await chrome.storage.sync.get({ autoImport: false });
    if (!enabled) return;
    await sleep(2500); // strony SPA dorysowują treść po zmianie adresu
    if (location.href.replace(/#care-queue(-d)?(-b)?$/, "") !== href) return;
    let d = careExtract();
    if (!d.title || !d.description) {
      await sleep(2500);
      if (location.href.replace(/#care-queue(-d)?(-b)?$/, "") !== href) return;
      d = careExtract();
    }
    if (!d.title) return;

    setChip("Care: sprawdzam…", "busy");
    const res = await chrome.runtime.sendMessage({ type: "import", payload: { ...d, auto: true } });
    if (location.href.replace(/#care-queue(-d)?(-b)?$/, "") !== href) return; // użytkownik przeszedł już do innego ogłoszenia
    if (!res?.ok) {
      setChip("Care: błąd", "err", res?.error, () => setChip(res?.error || "błąd", "err"));
      return;
    }
    const data = res.data;
    if (data.skipped) {
      setChip("Care: pominięto", "muted", `Nie dodano – ${data.skipped}. Możesz dodać ręcznie przyciskiem.`);
      setTimeout(() => location.href.replace(/#care-queue(-d)?(-b)?$/, "") === href && (chip.hidden = true), 6000);
      return;
    }
    const a = data.assessments?.[0];
    const profit = !a ? "" : a.expected_profit_max == null ? " · brak wyceny" : ` · ${range(a.expected_profit_min, a.expected_profit_max)}`;
    const label = `${data.created ? "+ dodano" : "✓ w Care"}${a ? ` · ${VERDICT[a.verdict]}` : ""}${profit}`;
    setChip(label, a ? `v-${a.verdict}` : "", "Kliknij, aby zobaczyć ocenę", () => {
      showResult(data, res.uiUrl);
      panel.hidden = false;
    });
    // zdjęcia tylko dla nowych ogłoszeń albo gdy jeszcze żadnych nie ma
    if ((data.created || !data.stored_photos?.length) && d.photos.length) {
      chrome.runtime.sendMessage({ type: "photos", listingId: data.id, urls: d.photos });
    }
  }

  // ---------- strona wyników wyszukiwania → kolejka "Nowe w wynikach" w Care ----------
  // Czytamy tylko wyniki, które użytkownik ma otwarte (także dociągnięte przy jego przewijaniu).

  let resultsObserver = null;
  const sentUrls = new Set();
  let resultsStats = { seen: 0, fresh: 0, pending: null };

  async function scanResults(href) {
    if (location.href !== href || !careIsResultsPage()) return;
    const items = careExtractResults().filter((i) => !sentUrls.has(i.url));
    if (!items.length) return;
    items.forEach((i) => sentUrls.add(i.url));
    const source = careDetectSource(items[0].url) || "other";
    const res = await chrome.runtime.sendMessage({
      type: "pending",
      payload: { source, items, page_url: location.href },
    });
    if (location.href !== href) return;
    if (!res?.ok) {
      setChip("Care: błąd", "err", res?.error);
      return;
    }
    resultsStats.seen += res.data.received;
    resultsStats.fresh += res.data.new;
    resultsStats.pending = res.data.pending;
    resultsStats.market = (resultsStats.market || 0) + (res.data.market || 0);
    const uiUrl = res.uiUrl;
    setChip(
      resultsStats.market
        ? `Care: ${resultsStats.market} cen rynkowych zapisanych · ${resultsStats.pending} w kolejce`
        : `Care: ${resultsStats.seen} w wynikach · ${resultsStats.fresh} nowych · ${resultsStats.pending} do sprawdzenia`,
      resultsStats.fresh || resultsStats.market ? "v-buy" : "muted",
      "Kliknij, aby otworzyć listę „Nowe w wynikach” w Care",
      () => window.open(`${uiUrl}#/pending`, "_blank", "noopener"),
    );
  }

  async function watchResults(href) {
    const { collectResults } = await chrome.storage.sync.get({ collectResults: true });
    if (!collectResults) return;
    await sleep(2500);
    if (location.href !== href || !careIsResultsPage()) return;
    if (!host.isConnected) document.documentElement.appendChild(host);
    fab.hidden = true; // przycisk "I'll take care" dotyczy pojedynczej oferty
    sentUrls.clear();
    resultsStats = { seen: 0, fresh: 0, pending: null };
    await scanResults(href);
    // kolejne wyniki dociągane przy przewijaniu – sprawdzamy po chwili ciszy
    let timer = null;
    resultsObserver?.disconnect();
    resultsObserver = new MutationObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(() => scanResults(href), 3000);
    });
    resultsObserver.observe(document.body, { childList: true, subtree: true });
  }

  // ---------- przeglądanie kolejki "Nowe w wynikach" ----------
  // Tryb włącza znacznik #care-queue w adresie (dodaje go aplikacja Care). Każde przejście dalej to kliknięcie
  // użytkownika – rozszerzenie niczego nie otwiera samo.

  const QUEUE_MARK = /#care-queue(-d)?(-b)?$/;
  const queueMode = () => location.hash.match(/^#care-queue(-d)?(-b)?$/);

  async function advanceQueue(currentUrl) {
    const m = queueMode();
    const damagedOnly = !!(m && m[1]);
    const next = queueBar.querySelector(".next");
    next.disabled = true;
    const res = await chrome.runtime.sendMessage({
      type: "queue",
      payload: { current_url: currentUrl, damaged_only: damagedOnly },
    });
    next.disabled = false;
    if (!res?.ok) {
      setChip("Care: błąd", "err", res?.error);
      return;
    }
    if (!res.data.next) {
      queueBar.querySelector(".qtext").textContent = "Kolejka pusta ✓";
      next.hidden = true;
      return;
    }
    location.href = `${res.data.next.url}#care-queue${damagedOnly ? "-d" : ""}`;
  }

  const BATCH_SIZE = 10; // górna granica: tyle, ile człowiek otwiera ręcznie z Ctrl – nie masowe pobieranie

  async function openBatch(currentUrl, damagedOnly, count = BATCH_SIZE) {
    const btn = queueBar.querySelector(".batch");
    btn.disabled = true;
    const res = await chrome.runtime.sendMessage({
      type: "openBatch",
      exclude: currentUrl,
      damagedOnly,
      count,
    });
    btn.disabled = false;
    if (!res?.ok) {
      setChip("Care: błąd", "err", res?.error);
      return;
    }
    btn.textContent = res.opened ? `otwarto ${res.opened} ✓` : "brak kolejnych";
    setTimeout(() => (btn.textContent = "+10 kart"), 4000);
  }

  async function showQueueBar() {
    if (!queueMode()) {
      queueBar.hidden = true;
      return;
    }
    const m = queueMode();
    queueBar.hidden = false;
    const next = queueBar.querySelector(".next");
    next.hidden = false;
    const currentUrl = location.href.replace(QUEUE_MARK, "");
    next.onclick = () => advanceQueue(currentUrl);
    queueBar.querySelector(".batch").onclick = () => openBatch(currentUrl, !!m[1]);
    if (m[2]) {
      // start z aplikacji ("Otwórz 10 →"): to ogłoszenie + 9 kolejnych; znacznik -b usuwamy od razu,
      // żeby odświeżenie strony nie otworzyło kart ponownie
      history.replaceState(null, "", `${currentUrl}#care-queue${m[1] ? "-d" : ""}`);
      lastHref = location.href;
      openBatch(currentUrl, !!m[1], BATCH_SIZE - 1); // ta karta + 9 = 10
    }
    queueBar.querySelector(".end").onclick = () => {
      queueBar.hidden = true;
      history.replaceState(null, "", currentUrl);
    };
    // ile zostało (bez bieżącego) – tylko podgląd, bez zmian w kolejce
    const res = await chrome.runtime.sendMessage({ type: "queueCount", damagedOnly: !!m[1] });
    const left = res?.ok ? res.data.total : null;
    queueBar.querySelector(".qtext").textContent = left == null ? "Kolejka" : `Kolejka: ${left} w kolejce`;
  }

  // Serwisy to aplikacje SPA – URL zmienia się bez przeładowania, więc przycisk pokazujemy tylko na stronie oferty.
  let lastHref = "";
  const sync = () => {
    if (location.href === lastHref) return;
    lastHref = location.href;
    resultsObserver?.disconnect();
    resultsObserver = null;
    const isOffer = !!careDetectSource(location.href);
    if (isOffer && !host.isConnected) document.documentElement.appendChild(host);
    if (!isOffer && host.isConnected) host.remove();
    fab.hidden = !isOffer;
    panel.hidden = true;
    chip.hidden = true;
    if (isOffer) {
      showQueueBar();
      autoImport(location.href.replace(/#care-queue(-d)?(-b)?$/, ""));
    } else {
      queueBar.hidden = true;
      watchResults(location.href);
    }
  };
  sync();
  setInterval(sync, 1000);
})();
