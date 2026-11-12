import type { Names } from "../App";
import { assetUrl } from "../api";
import { age, DIFFICULTY, money, range, VERDICT } from "../labels";
import type { ListingSummary } from "../types";

interface Props {
  items: ListingSummary[];
  selected: number | null;
  onSelect: (id: number) => void;
  names: Names;
}

export function ListingList({ items, selected, onSelect, names }: Props) {
  if (items.length === 0) {
    return <p className="muted pad">Brak ogłoszeń w tym widoku.</p>;
  }
  return (
    <ul className="listing-list">
      {items.map((item) => (
        <li key={item.id}>
          <button
            className={`listing-row ${selected === item.id ? "selected" : ""}`}
            onClick={() => onSelect(item.id)}
          >
            <div className="row-main">
              {item.photo ? (
                <img className="thumb" src={assetUrl(item.photo)} alt="" loading="lazy" />
              ) : (
                <div className="thumb empty-thumb" />
              )}
              <div className="row-body">
                <div className="row-top">
                  <span className="row-title">{item.title}</span>
                  <span className="row-price">{money(item.price_pln)}</span>
                </div>
                <div className="row-meta">
                  {item.verdict && <span className={`badge v-${item.verdict}`}>{VERDICT[item.verdict]}</span>}
                  {item.difficulty && (
                    <span className={`badge d-${item.difficulty}`}>{DIFFICULTY[item.difficulty]}</span>
                  )}
                  <span className="muted">{names.model(item.model_key)}</span>
              <span className="muted posted" title="Data wystawienia ogłoszenia">
                {item.posted_at ? `· dodane ${age(item.posted_at)}` : "· data nieznana"}
              </span>
                </div>
                <div className="row-bottom">
                  <span className="muted">Zysk:</span>{" "}
                  <span className={profitClass(item.expected_profit_min, item.expected_profit_max)}>
                    {range(item.expected_profit_min, item.expected_profit_max)}
                  </span>
                  {item.icloud_lock === "unknown" && (
                    <span className="warn-dot" title="Nieznany status iCloud">
                      iCloud?
                    </span>
                  )}
                </div>
              </div>
            </div>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function profitClass(min: number | null, max: number | null): string {
  if (min == null || max == null) return "";
  if ((min + max) / 2 > 0) return "pos";
  if (max > 0) return "mixed";
  return "neg";
}
