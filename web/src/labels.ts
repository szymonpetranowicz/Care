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
  return `${pln.format(min ?? 0)} … ${pln.format(max ?? 0)} zł`;
}
