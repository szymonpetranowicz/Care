import type { Difficulty, TriState, Verdict } from "./types";

export const VERDICT: Record<Verdict, string> = {
  buy: "Kupuj",
  maybe: "Może",
  ask: "Dopytaj",
  donor: "Dawca",
  skip: "Pomiń",
};

export const DIFFICULTY: Record<Difficulty, string> = {
  low: "Łatwa",
  medium: "Średnia",
  high: "Trudna (płyta)",
  blocked: "Zablokowany",
  unknown: "Nieznana",
};

export const TRI: Record<TriState, string> = { yes: "tak", no: "nie", unknown: "?" };

export const MISSING: Record<string, string> = {
  price: "cena",
  model: "model",
  icloud_lock: "status iCloud",
  firmware_lock: "hasło EFI",
  powers_on: "czy się włącza",
  fault_description: "opis usterki",
  liquid_details: "szczegóły zalania",
};

const pln = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 0 });

export function money(v: number | null | undefined): string {
  return v == null ? "–" : `${pln.format(v)} zł`;
}

export function range(min: number | null | undefined, max: number | null | undefined): string {
  if (min == null && max == null) return "–";
  return `${pln.format(min ?? 0)} – ${pln.format(max ?? 0)} zł`;
}

const dateFmt = new Intl.DateTimeFormat("pl-PL", { day: "numeric", month: "long", year: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat("pl-PL", {
  day: "numeric",
  month: "long",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** "dzisiaj", "wczoraj", "5 dni temu", "3 tyg. temu", "4 mies. temu" */
export function age(iso: string | null | undefined): string {
  if (!iso) return "";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) return "dzisiaj";
  if (days === 1) return "wczoraj";
  if (days < 14) return `${days} dni temu`;
  if (days < 60) return `${Math.floor(days / 7)} tyg. temu`;
  return `${Math.floor(days / 30)} mies. temu`;
}

export function date(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "–";
  return (withTime ? dateTimeFmt : dateFmt).format(new Date(iso));
}

const DAY = 86_400_000;

/** Ile dni temu ostatnio potwierdzono, że ogłoszenie istnieje. */
export function daysSince(iso: string | null | undefined): number {
  return iso ? Math.floor((Date.now() - new Date(iso).getTime()) / DAY) : Infinity;
}

export const STALE_DAYS = 7;

/** Dawno niepotwierdzone i dawno wystawione – prawdopodobnie już sprzedane. */
export function likelyOutdated(lastSeen: string | null | undefined, posted: string | null | undefined): boolean {
  return daysSince(lastSeen) >= STALE_DAYS && (daysSince(posted) >= 30 || daysSince(lastSeen) >= 21);
}
