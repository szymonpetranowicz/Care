import type { CatalogFault, CatalogModel, ListingDetail, ListingSummary, Outcome } from "./types";

const BASE = "/api";

/** Ścieżka zwracana przez API (np. "/photos/3") → adres dla przeglądarki. */
export const assetUrl = (path: string) => BASE + path;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* brak treści JSON */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

export type SortKey = "profit" | "posted" | "seen";

export interface ImportInput {
  title: string;
  description: string;
  price_pln: number | null;
  url: string | null;
  posted_at: string | null;
}

export const api = {
  listings: (sort: SortKey = "profit") =>
    request<{ total: number; items: ListingSummary[] }>(`/listings?limit=500&sort=${sort}`),
  listing: (id: number) => request<ListingDetail>(`/listings/${id}`),
  importListing: (body: ImportInput) =>
    request<ListingDetail>("/listings/import", { method: "POST", body: JSON.stringify(body) }),
  addAnswer: (id: number, text: string) =>
    request<ListingDetail>(`/listings/${id}/answers`, { method: "POST", body: JSON.stringify({ text }) }),
  setNotes: (id: number, text: string) =>
    request<ListingDetail>(`/listings/${id}/notes`, { method: "PUT", body: JSON.stringify({ text }) }),
  reprocess: (id: number) => request<ListingDetail>(`/listings/${id}/reprocess`, { method: "POST" }),
  setQuestionStatus: (id: number, status: string) =>
    request(`/questions/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  setOutcome: (id: number, body: Outcome) =>
    request<ListingDetail>(`/listings/${id}/outcome`, { method: "PUT", body: JSON.stringify(body) }),
  models: () => request<CatalogModel[]>("/catalog/models"),
  faults: () => request<CatalogFault[]>("/catalog/faults"),
};
