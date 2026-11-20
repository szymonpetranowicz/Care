export type Verdict = "buy" | "maybe" | "ask" | "donor" | "skip";
export type Difficulty = "low" | "medium" | "high" | "blocked" | "unknown";
export type TriState = "yes" | "no" | "unknown";

export type ListingStatus = "active" | "bought" | "archived" | "gone";

export interface ListingSummary {
  id: number;
  source: string;
  url: string | null;
  title: string;
  price_pln: number | null;
  price_change: number | null;
  location: string | null;
  status: ListingStatus;
  favorite: boolean;
  kind: "device" | "part";
  title_only: boolean;
  viewed_at: string | null;
  last_seen_at: string;
  changed_since_view: boolean;
  photo: string | null;
  model_key: string | null;
  family: string | null;
  faults: string[];
  condition: "damaged" | "working" | "unknown";
  icloud_lock: TriState;
  verdict: Verdict | null;
  difficulty: Difficulty | null;
  confidence: number | null;
  expected_profit_min: number | null;
  expected_profit_max: number | null;
  posted_at: string | null;
  first_seen_at: string;
}

export interface Device {
  model_key: string | null;
  model_guessed: boolean;
  family: string | null;
  a_number: string | null;
  board_number: string | null;
  year: number | null;
  chip: string | null;
  ram_gb: number | null;
  storage_gb: number | null;
  icloud_lock: TriState;
  mdm_lock: TriState;
  firmware_lock: TriState;
  powers_on: TriState;
  faults: string[];
  is_for_parts: boolean;
  missing_fields: string[];
  extraction_method: string;
  extraction_notes: string | null;
}

export interface Assessment {
  id: number;
  scoring_version: string;
  verdict: Verdict;
  difficulty: Difficulty;
  confidence: number;
  resale_min: number | null;
  resale_max: number | null;
  parts_cost_min: number | null;
  parts_cost_max: number | null;
  labor_hours: number | null;
  success_probability: number | null;
  donor_value_min: number | null;
  donor_value_max: number | null;
  expected_profit_min: number | null;
  expected_profit_max: number | null;
  reasons: string[];
  created_at: string;
}

export interface Question {
  id: number;
  text: string;
  fields: string[];
  status: "draft" | "sent" | "answered" | "dismissed";
  created_at: string;
}

export interface Outcome {
  bought: boolean;
  purchase_price: number | null;
  actual_faults: string[];
  parts_cost: number | null;
  hours_spent: number | null;
  repaired: boolean | null;
  sold_price: number | null;
  sold_as: "working" | "parts" | "kept" | null;
  notes: string | null;
}

export interface HardwarePart {
  type: "soldered" | "removable" | "proprietary" | "varies";
  label: string;
  removable: boolean;
}

export interface ListingDetail extends ListingSummary {
  description: string;
  user_notes: string | null;
  hardware: { ram: HardwarePart; storage: HardwarePart };
  params: Record<string, string>;
  photos: string[];
  stored_photos: { id: number; url: string }[];
  seller_name: string | null;
  vision: VisionResult | null;
  device: Device | null;
  assessments: Assessment[];
  questions: Question[];
  answers: { id: number; text: string; created_at: string }[];
  price_history: { price_pln: number | null; at: string }[];
  outcome: Outcome | null;
}

export interface CatalogModel {
  key: string;
  name: string;
}

export interface CatalogFault {
  key: string;
  name: string;
  difficulty: Difficulty;
}

export interface VisionResult {
  model: string;
  at: string;
  a_numbers: string[];
  unknown_a_numbers: string[];
  faults: string[];
  photos: { photo_id: number; shows: string; model_text: string | null; damage: string[]; description: string }[];
}
