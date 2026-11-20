import type { ReactNode } from "react";
import { DIFFICULTY } from "../labels";
import { activeCount, EMPTY_FILTERS, FAMILIES, type Filters, SOURCES } from "../filters";
import type { Difficulty } from "../types";

interface Props {
  value: Filters;
  onChange: (f: Filters) => void;
  open: boolean;
  onToggle: () => void;
  shown: number;
  total: number;
}

const DIFFS: Difficulty[] = ["low", "medium", "high", "blocked", "unknown"];
const AGES = [
  ["", "dowolnie"],
  ["1", "ostatnia doba"],
  ["3", "3 dni"],
  ["7", "tydzień"],
  ["14", "2 tygodnie"],
  ["30", "miesiąc"],
] as const;

function toggle<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

export function FilterPanel({ value: f, onChange, open, onToggle, shown, total }: Props) {
  const set = <K extends keyof Filters>(key: K, v: Filters[K]) => onChange({ ...f, [key]: v });
  const active = activeCount(f);

  return (
    <div className="filter-panel">
      <div className="filter-head">
        <input
          className="search"
          type="search"
          placeholder="Szukaj: tytuł, model, miasto…"
          value={f.q}
          onChange={(e) => set("q", e.target.value)}
        />
        <button className={`chip ${open ? "active" : ""}`} onClick={onToggle}>
          Filtry{active > 0 && <span className="count">{active}</span>}
        </button>
      </div>

      {open && (
        <div className="filter-body">
          <Group label="Źródło">
            {Object.entries(SOURCES).map(([k, label]) => (
              <Pill key={k} on={f.sources.includes(k)} onClick={() => set("sources", toggle(f.sources, k))}>
                {label}
              </Pill>
            ))}
          </Group>

          <Group label="Sprzęt">
            {Object.entries(FAMILIES).map(([k, label]) => (
              <Pill
                key={k}
                on={f.families.includes(k)}
                onClick={() => set("families", toggle(f.families, k))}
              >
                {label}
              </Pill>
            ))}
          </Group>

          <Group label="Trudność">
            {DIFFS.map((d) => (
              <Pill
                key={d}
                on={f.difficulties.includes(d)}
                onClick={() => set("difficulties", toggle(f.difficulties, d))}
              >
                {DIFFICULTY[d]}
              </Pill>
            ))}
          </Group>

          <Group label="iCloud">
            <Pill on={f.icloud === "any"} onClick={() => set("icloud", "any")}>
              dowolnie
            </Pill>
            <Pill on={f.icloud === "not_locked"} onClick={() => set("icloud", "not_locked")}>
              bez potwierdzonej blokady
            </Pill>
            <Pill on={f.icloud === "confirmed"} onClick={() => set("icloud", "confirmed")}>
              tylko potwierdzone wylogowanie
            </Pill>
          </Group>

          <Group label="Stan">
            <Pill on={f.condition === "any"} onClick={() => set("condition", "any")}>
              wszystkie
            </Pill>
            <Pill on={f.condition === "damaged"} onClick={() => set("condition", "damaged")}>
              uszkodzone
            </Pill>
            <Pill on={f.condition === "working"} onClick={() => set("condition", "working")}>
              sprawne
            </Pill>
            <Pill on={f.condition === "unknown"} onClick={() => set("condition", "unknown")}>
              stan nieznany
            </Pill>
          </Group>

          <Group label="Aktualność">
            <Pill on={f.fresh === "any"} onClick={() => set("fresh", "any")}>
              wszystkie
            </Pill>
            <Pill on={f.fresh === "fresh"} onClick={() => set("fresh", "fresh")}>
              potwierdzone ≤ 7 dni
            </Pill>
            <Pill on={f.fresh === "stale"} onClick={() => set("fresh", "stale")}>
              niesprawdzane &gt; 7 dni
            </Pill>
          </Group>

          <Group label="Przeglądanie">
            <Pill on={f.seen === "any"} onClick={() => set("seen", "any")}>
              wszystkie
            </Pill>
            <Pill on={f.seen === "unseen"} onClick={() => set("seen", "unseen")}>
              nowe i zmienione
            </Pill>
            <Pill on={f.seen === "seen"} onClick={() => set("seen", "seen")}>
              sprawdzone
            </Pill>
          </Group>

          <div className="filter-grid">
            <label>
              Cena od (zł)
              <input
                inputMode="numeric"
                value={f.priceMin}
                onChange={(e) => set("priceMin", e.target.value)}
              />
            </label>
            <label>
              Cena do (zł)
              <input
                inputMode="numeric"
                value={f.priceMax}
                onChange={(e) => set("priceMax", e.target.value)}
              />
            </label>
            <label title="Optymistyczny zysk (górna granica przedziału) co najmniej">
              Zysk min. (zł)
              <input
                inputMode="numeric"
                value={f.minProfit}
                onChange={(e) => set("minProfit", e.target.value)}
              />
            </label>
            <label>
              Dodane w ciągu
              <select value={f.maxAgeDays} onChange={(e) => set("maxAgeDays", e.target.value)}>
                {AGES.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="filter-foot">
            <span className="muted small">
              Pokazano {shown} z {total}
            </span>
            <button className="ghost" disabled={active === 0} onClick={() => onChange(EMPTY_FILTERS)}>
              Wyczyść filtry
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="filter-group">
      <span className="filter-label">{label}</span>
      <div className="pills">{children}</div>
    </div>
  );
}

function Pill({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button className={`pill ${on ? "on" : ""}`} aria-pressed={on} onClick={onClick}>
      {children}
    </button>
  );
}
