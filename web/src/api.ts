import type {
  CatalogFault,
  CatalogModel,
  ListingDetail,
  ListingStatus,
  ListingSummary,
  Outcome,
  Verdict,
} from "./types";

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
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export interface DonorPart {
  part: string;
  name: string;
}

export interface DonorMatch {
  id: number;
  title: string;
  url: string | null;
  price_pln: number | null;
  verdict: Verdict | null;
  covers: DonorPart[];
  missing: DonorPart[];
  parts_value_min: number;
  parts_value_max: number;
  donor_cost: number | null;
  net_min: number | null;
  net_max: number | null;
  warnings: string[];
}

export interface InventoryPart {
  part: string;
  name: string;
  status: "ok" | "unknown" | "check" | "locked" | "integrated" | "damaged";
  value_min: number | null;
  value_max: number | null;
  note: string | null;
}

export interface DonorsResponse {
  model_key: string | null;
  needs: DonorPart[];
  parts: InventoryPart[];
  donors: DonorMatch[];
  recipients: DonorMatch[];
}

export interface ReferenceModel {
  model_key: string;
  name: string;
  catalog: [number, number] | null;
  base: [number, number] | null;
  count: number;
  min: number | null;
  max: number | null;
  used: boolean;
}

export interface ReferencePrice {
  id: number;
  model_key: string;
  url: string | null;
  source: string;
  title: string;
  price_pln: number;
  ram_gb: number | null;
  storage_gb: number | null;
  base_price_pln: number;
  created_at: string;
  origin: "manual" | "results";
}

export interface PendingItem {
  id: number;
  source: string;
  url: string;
  title: string;
  price_pln: number | null;
  photo: string | null;
  location: string | null;
  posted_at: string | null;
  damaged: boolean;
  first_seen_at: string;
}

export type StatusView = "active" | "favorites" | "bought" | "archived";

export type SortKey = "profit" | "easy" | "posted" | "seen";

export interface ImportInput {
  title: string;
  description: string;
  price_pln: number | null;
  url: string | null;
  posted_at: string | null;
}

export const api = {
  listings: (sort: SortKey = "profit", status: StatusView = "active") =>
    request<{ total: number; items: ListingSummary[] }>(`/listings?limit=500&sort=${sort}&status=${status}`),
  setStatus: (id: number, status: Exclude<ListingStatus, "gone">) =>
    request<ListingDetail>(`/listings/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  pending: (damagedOnly = false) =>
    request<{ total: number; items: PendingItem[] }>(`/pending?damaged_only=${damagedOnly}`),
  dismissPending: (id: number) => request<void>(`/pending/${id}`, { method: "DELETE" }),
  dismissAllPending: (damagedOnly = false) =>
    request<void>(`/pending/dismiss-all?damaged_only=${damagedOnly}`, { method: "POST" }),
  markViewed: (id: number) =>
    request<{ id: number; viewed_at: string }>(`/listings/${id}/viewed`, { method: "POST" }),
  setFavorite: (id: number, favorite: boolean) =>
    request<ListingDetail>(`/listings/${id}`, { method: "PATCH", body: JSON.stringify({ favorite }) }),
  deleteListing: (id: number) => request<void>(`/listings/${id}`, { method: "DELETE" }),
  analyzePhotos: (id: number) => request<ListingDetail>(`/listings/${id}/vision`, { method: "POST" }),
  referencePrices: () => request<{ models: ReferenceModel[]; items: ReferencePrice[] }>("/reference-prices"),
  deleteReferencePrice: (id: number) => request<void>(`/reference-prices/${id}`, { method: "DELETE" }),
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
  donors: (id: number) => request<DonorsResponse>(`/listings/${id}/donors`),
  models: () => request<CatalogModel[]>("/catalog/models"),
  faults: () => request<CatalogFault[]>("/catalog/faults"),
};
