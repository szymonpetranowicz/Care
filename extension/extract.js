/*
 * Odczyt danych ogłoszenia z otwartej strony – tylko to, co użytkownik widzi.
 *
 * Kolejność źródeł: dane strukturalne (JSON-LD schema.org/Product) → meta OpenGraph → heurystyki DOM.
 * Serwisy zmieniają układ stron, więc wynik zawsze trafia do edytowalnego panelu przed wysłaniem.
 */

/* exported careExtract, careDetectSource */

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
    location: null,
    seller_name: null,
    params: {},
  };
}
