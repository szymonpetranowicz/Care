import { STALE_DAYS } from "./labels";
import type { Difficulty, ListingSummary } from "./types";

export interface Filters {
  q: string;
  sources: string[];
  families: string[];
  difficulties: Difficulty[];
  priceMin: string;
  priceMax: string;
  minProfit: string;
  icloud: "any" | "not_locked" | "confirmed";
  maxAgeDays: string;
  seen: "any" | "unseen" | "seen";
  fresh: "any" | "fresh" | "stale";
  condition: "any" | "damaged" | "working" | "unknown";
}

export const EMPTY_FILTERS: Filters = {
  q: "",
  sources: [],
  families: [],
  difficulties: [],
  priceMin: "",
  priceMax: "",
  minProfit: "",
  icloud: "any",
  maxAgeDays: "",
  seen: "any",
  fresh: "any",
  condition: "any",
};

export const SOURCES: Record<string, string> = {
  olx: "OLX",
  allegro: "Allegro",
  allegro_lokalnie: "Allegro Lokalnie",
  manual: "Ręcznie",
  other: "Inne",
};

export const FAMILIES: Record<string, string> = {
  macbook_air: "MacBook Air",
  macbook_pro: "MacBook Pro",
  macbook: "MacBook",
  imac: "iMac",
  mac_mini: "Mac mini",
};

const num = (v: string): number | null => {
  const n = Number(v.replace(",", "."));
  return v.trim() === "" || Number.isNaN(n) ? null : n;
};

const fold = (s: string) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ł/g, "l");

export function applyFilters(items: ListingSummary[], f: Filters, modelName: (k: string | null) => string) {
  const q = fold(f.q.trim());
  const priceMin = num(f.priceMin);
  const priceMax = num(f.priceMax);
  const minProfit = num(f.minProfit);
  const maxAge = num(f.maxAgeDays);
  const now = Date.now();

  return items.filter((i) => {
    if (q && !fold(`${i.title} ${modelName(i.model_key)} ${i.location ?? ""}`).includes(q)) return false;
    if (f.sources.length && !f.sources.includes(i.source)) return false;
    if (f.families.length && !f.families.includes(i.family ?? "")) return false;
    if (f.difficulties.length && !(i.difficulty && f.difficulties.includes(i.difficulty))) return false;
    if (priceMin != null && (i.price_pln == null || i.price_pln < priceMin)) return false;
    if (priceMax != null && (i.price_pln == null || i.price_pln > priceMax)) return false;
    if (minProfit != null && (i.expected_profit_max == null || i.expected_profit_max < minProfit))
      return false;
    if (f.icloud === "not_locked" && i.icloud_lock === "yes") return false;
    if (f.icloud === "confirmed" && i.icloud_lock !== "no") return false;
    if (f.seen === "unseen" && i.viewed_at && !i.changed_since_view) return false;
    if (f.seen === "seen" && !i.viewed_at) return false;
    if (f.condition !== "any" && i.condition !== f.condition) return false;
    if (f.fresh !== "any") {
      const stale = (now - new Date(i.last_seen_at).getTime()) / 86_400_000 >= STALE_DAYS;
      if (f.fresh === "fresh" ? stale : !stale) return false;
    }
    if (maxAge != null) {
      if (!i.posted_at) return false;
      if ((now - new Date(i.posted_at).getTime()) / 86_400_000 > maxAge) return false;
    }
    return true;
  });
}

export function activeCount(f: Filters): number {
  return (
    (f.q.trim() ? 1 : 0) +
    (f.sources.length ? 1 : 0) +
    (f.families.length ? 1 : 0) +
    (f.difficulties.length ? 1 : 0) +
    (f.priceMin || f.priceMax ? 1 : 0) +
    (f.minProfit ? 1 : 0) +
    (f.icloud !== "any" ? 1 : 0) +
    (f.maxAgeDays ? 1 : 0) +
    (f.seen !== "any" ? 1 : 0) +
    (f.fresh !== "any" ? 1 : 0) +
    (f.condition !== "any" ? 1 : 0)
  );
}

const STORAGE_KEY = "care.filters";

export function loadFilters(): Filters {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? { ...EMPTY_FILTERS, ...JSON.parse(raw) } : EMPTY_FILTERS;
  } catch {
    return EMPTY_FILTERS;
  }
}

export function saveFilters(f: Filters) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(f));
  } catch {
    /* tryb prywatny / zablokowany storage – filtry działają, tylko nie są zapamiętywane */
  }
}
