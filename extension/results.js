/*
 * Odczyt listy wyników wyszukiwania (OLX / Allegro / Allegro Lokalnie) – tylko to, co jest na otwartej stronie.
 *
 * Heurystyka niezależna od klas CSS (serwisy często je zmieniają): zbieramy linki do ofert, dla każdego
 * szukamy najbliższego "kafelka" (przodka z jednym linkiem do oferty) i czytamy z niego tytuł, cenę,
 * miniaturę, lokalizację i datę.
 */

/* global careDetectSource, careParsePostedAt */
/* exported careExtractResults, careIsResultsPage */

const RESULT_HOSTS = /^https:\/\/(www\.olx\.pl|allegro\.pl|allegrolokalnie\.pl)\//;

function cleanOfferUrl(href) {
  try {
    const u = new URL(href, location.href);
    return `${u.origin}${u.pathname}`;
  } catch {
    return null;
  }
}

function offerLinks() {
  const byUrl = new Map();
  for (const a of document.querySelectorAll("a[href]")) {
    const url = cleanOfferUrl(a.href);
    if (!url || !careDetectSource(url)) continue;
    if (!byUrl.has(url)) byUrl.set(url, []);
    byUrl.get(url).push(a);
  }
  return byUrl;
}

/** Strona wyników = serwis z listą, a nie pojedyncza oferta, i co najmniej kilka linków do ofert. */
function careIsResultsPage() {
  return RESULT_HOSTS.test(location.href) && !careDetectSource(location.href) && offerLinks().size >= 3;
}

function cardFor(anchor, url) {
  let el = anchor;
  for (let i = 0; i < 8 && el.parentElement; i++) {
    const parent = el.parentElement;
    const urls = new Set(
      [...parent.querySelectorAll("a[href]")].map((a) => cleanOfferUrl(a.href)).filter((u) => u && careDetectSource(u)),
    );
    if (urls.size > 1 || (urls.size === 1 && !urls.has(url))) break; // rodzic obejmuje już inne oferty
    el = parent;
  }
  return el;
}

const PRICE = /(\d[\d\s .]*(?:,\d{1,2})?)\s*zł/i;

function parseCardPrice(text) {
  const m = text.match(PRICE);
  if (!m) return null;
  const n = Number(m[1].replace(/[\s .]/g, "").replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n : null;
}

function cardPhoto(card) {
  for (const img of card.querySelectorAll("img")) {
    const src = img.currentSrc || img.src || "";
    if (src.startsWith("http") && !/\.svg(\?|$)/i.test(src)) return src;
    const set = img.getAttribute("srcset") || img.getAttribute("data-srcset");
    if (set) return set.split(",")[0].trim().split(" ")[0];
  }
  return null;
}

function cardTitle(card, anchors) {
  const heading = card.querySelector("h2, h3, h4, h5, h6, [data-cy='ad-card-title']");
  const candidates = [heading?.textContent, ...anchors.map((a) => a.textContent), card.querySelector("img")?.alt];
  return (candidates.map((t) => (t || "").replace(/\s+/g, " ").trim()).find((t) => t.length >= 5) || "").slice(0, 300);
}

/** OLX: "Warszawa, Mokotów - Dzisiaj o 12:30" / "Kraków - 10 listopada 2026". */
function cardLocationDate(card) {
  const el = card.querySelector("[data-testid='location-date']");
  if (!el) return { location: null, posted_at: null };
  const [loc, ...rest] = el.textContent.split(" - ");
  const raw = rest.join(" - ");
  return { location: loc.trim().slice(0, 255) || null, posted_at: careParsePostedAt(raw.replace(/\bo\b/, "")) };
}

function careExtractResults() {
  const out = [];
  for (const [url, anchors] of offerLinks()) {
    const card = cardFor(anchors[0], url);
    const title = cardTitle(card, anchors);
    if (!title) continue;
    out.push({
      url,
      title,
      price_pln: parseCardPrice(card.textContent || ""),
      photo: cardPhoto(card),
      ...cardLocationDate(card),
    });
  }
  return out.slice(0, 200);
}
