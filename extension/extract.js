/*
 * Odczyt danych ogłoszenia z otwartej strony – tylko to, co użytkownik widzi.
 *
 * Kolejność źródeł: dane strukturalne (JSON-LD schema.org/Product) → meta OpenGraph → heurystyki DOM.
 * Serwisy zmieniają układ stron, więc wynik zawsze trafia do edytowalnego panelu przed wysłaniem.
 */

/* exported careExtract, careDetectSource, careParsePostedAt, careIsEndedOffer */

const OFFER_PATTERNS = {
  olx: /^https:\/\/www\.olx\.pl\/d\/oferta\//,
  allegro: /^https:\/\/allegro\.pl\/(oferta|produkt)\//,
  allegro_lokalnie: /^https:\/\/allegrolokalnie\.pl\/oferta\//,
};

function careDetectSource(href) {
  for (const [source, rx] of Object.entries(OFFER_PATTERNS)) {
    if (rx.test(href)) return source;
  }
  return null;
}

function jsonLdNodes() {
  const out = [];
  const visit = (node) => {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) return node.forEach(visit);
    out.push(node);
    if (node["@graph"]) visit(node["@graph"]);
  };
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      visit(JSON.parse(s.textContent));
    } catch {
      /* uszkodzony JSON-LD – pomijamy */
    }
  }
  return out;
}

function isType(node, type) {
  const t = node["@type"];
  return t === type || (Array.isArray(t) && t.includes(type));
}

function meta(prop) {
  const el = document.querySelector(`meta[property="${prop}"], meta[name="${prop}"]`);
  return el?.getAttribute("content")?.trim() || null;
}

function parsePrice(value) {
  if (value == null) return null;
  if (typeof value === "number") return value;
  const m = String(value).replace(/\s| /g, "").replace(",", ".").match(/\d+(\.\d+)?/);
  return m ? Number(m[0]) : null;
}

function images(value) {
  if (!value) return [];
  const list = Array.isArray(value) ? value : [value];
  return list.map((v) => (typeof v === "string" ? v : v?.url || v?.contentUrl)).filter(Boolean);
}

/** Najdłuższy blok tekstu w elemencie, którego atrybuty sugerują opis. */
function guessDescription() {
  const candidates = document.querySelectorAll(
    '[data-cy*="description" i], [data-testid*="description" i], [data-box-name*="description" i],' +
      ' [id*="description" i], [class*="description" i], [itemprop="description"]',
  );
  let best = "";
  for (const el of candidates) {
    if (el.closest("header, footer, nav")) continue;
    const text = el.innerText?.trim() || "";
    if (text.length > best.length && text.length < 20000) best = text;
  }
  return best;
}

function guessPrice() {
  const amount = meta("product:price:amount") || meta("og:price:amount");
  if (amount) return parsePrice(amount);
  for (const el of document.querySelectorAll('[data-testid*="price" i], [data-cy*="price" i], [class*="price" i]')) {
    const m = el.innerText?.match(/(\d[\d\s ]*(?:[.,]\d{1,2})?)\s*zł/i);
    if (m) return parsePrice(m[1]);
  }
  return null;
}

const MONTHS = {
  stycznia: 0, lutego: 1, marca: 2, kwietnia: 3, maja: 4, czerwca: 5, lipca: 6, sierpnia: 7,
  wrzesnia: 8, pazdziernika: 9, listopada: 10, grudnia: 11,
};
const foldPl = (s) =>
  s.toLowerCase().replace(/[ąćęłńóśźż]/g, (c) => ({ ą: "a", ć: "c", ę: "e", ł: "l", ń: "n", ó: "o", ś: "s", ź: "z", ż: "z" })[c]);

/**
 * Data wystawienia z tekstu typu "Dodane dzisiaj o 14:32", "Dodano wczoraj", "Dodane 10 listopada 2026",
 * "10.11.2026". Zwraca ISO (UTC) albo null. `now` – do testów.
 */
function careParsePostedAt(raw, now = new Date()) {
  if (!raw) return null;
  const t = foldPl(raw);
  const time = t.match(/\b(\d{1,2}):(\d{2})\b/);
  const [h, mi] = time ? [Number(time[1]), Number(time[2])] : [12, 0];
  let date = null;
  if (/\bdzisiaj|\bdzis\b/.test(t)) date = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  else if (/\bwczoraj/.test(t)) date = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  else {
    const named = t.match(/\b(\d{1,2})\s+([a-z]+)\s+(\d{4})\b/);
    const numeric = t.match(/\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b/);
    if (named && named[2] in MONTHS) date = new Date(Number(named[3]), MONTHS[named[2]], Number(named[1]));
    else if (numeric) date = new Date(Number(numeric[3]), Number(numeric[2]) - 1, Number(numeric[1]));
  }
  if (!date || isNaN(date)) return null;
  date.setHours(h, mi, 0, 0);
  return date > now ? null : date.toISOString();
}

function guessPostedAt(product) {
  // 1) dane strukturalne, 2) znane atrybuty, 3) element <time>, 4) tekst "Dodane ..." gdziekolwiek na stronie
  const ld = product?.datePosted || product?.datePublished || product?.offers?.validFrom;
  if (ld && !isNaN(new Date(ld))) return new Date(ld).toISOString();
  const el = document.querySelector('[data-cy="ad-posted-at"], [data-testid*="posted" i], [data-testid*="date" i]');
  const fromEl = careParsePostedAt(el?.innerText);
  if (fromEl) return fromEl;
  const timeEl = document.querySelector("main time[datetime], article time[datetime]");
  if (timeEl && !isNaN(new Date(timeEl.getAttribute("datetime")))) {
    return new Date(timeEl.getAttribute("datetime")).toISOString();
  }
  const m = document.body.innerText.match(/Dodan[eoay]\s+[^\n]{3,40}/i);
  return careParsePostedAt(m?.[0]);
}

const IMAGE_CDN = /(olxcdn\.com|olx\.cdn\.com|allegroimg\.com|allegrolokalnie\.pl)/i;

/** Zdjęcia z galerii ogłoszenia: obrazki z CDN serwisu, z pominięciem miniaturek i ikon. */
function galleryImages() {
  const out = [];
  for (const img of document.images) {
    const src = img.currentSrc || img.src || img.getAttribute("data-src") || "";
    if (!IMAGE_CDN.test(src)) continue;
    if (img.closest("header, footer, nav, aside")) continue;
    if (img.complete && img.naturalWidth && img.naturalWidth < 200) continue; // miniaturki, awatary
    out.push(src);
  }
  return out;
}

function careExtract() {
  const product = jsonLdNodes().find((n) => isType(n, "Product"));
  let offer = product?.offers;
  if (Array.isArray(offer)) offer = offer[0];

  const selection = window.getSelection()?.toString().trim() || "";
  const ldDescription = typeof product?.description === "string" ? product.description.trim() : "";
  const domDescription = guessDescription();
  // Zaznaczony tekst ma pierwszeństwo – to ręczna korekta użytkownika.
  const description =
    selection.length > 40
      ? selection
      : [ldDescription, domDescription].sort((a, b) => b.length - a.length)[0] || meta("og:description") || "";

  const photos = [
    ...new Set([...images(product?.image), ...images(meta("og:image")), ...galleryImages()]),
  ].slice(0, 20);

  return {
    source: careDetectSource(location.href) || "other",
    url: location.href,
    title: (product?.name || meta("og:title") || document.querySelector("h1")?.innerText || document.title).trim(),
    price_pln: parsePrice(offer?.price ?? offer?.lowPrice) ?? guessPrice(),
    description,
    photos,
    posted_at: guessPostedAt(product),
    location: null,
    seller_name: null,
    params: {},
  };
}

/*
 * Zakończone / usunięte ogłoszenie. Serwisy pokazują wtedy komunikat zamiast oferty. Szukamy tylko na początku
 * głównej treści, żeby nie złapać np. "oferta zakończona" z sekcji polecanych.
 */
const ENDED_PATTERNS = [
  /to ogłoszenie (nie jest już dostępne|jest (już )?nieaktywne|zostało zakończone|wygasło)/i,
  /ogłoszenie (jest )?(nieaktywne|zakończone|wygasło|zostało (usunięte|zakończone))/i,
  /ta oferta (została zakończona|jest nieaktywna|nie jest już dostępna)/i,
  /\b(sprzedaż|oferta) zakończona\b|\boferta nieaktywna\b/i,
  /nie znaleźliśmy (tego ogłoszenia|tej oferty|strony)|strona(, której szukasz,)? nie istnieje/i,
];

function careIsEndedOffer() {
  const main = document.querySelector("main") || document.body;
  const text = (main?.innerText || "").slice(0, 4000);
  return ENDED_PATTERNS.some((rx) => rx.test(text));
}
