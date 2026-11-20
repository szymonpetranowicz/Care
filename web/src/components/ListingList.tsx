import type { Names } from "../App";
import { assetUrl } from "../api";
import { age, daysSince, DIFFICULTY, likelyOutdated, money, range, STALE_DAYS, VERDICT } from "../labels";
import type { ListingSummary } from "../types";

interface Props {
  items: ListingSummary[];
  selected: number | null;
  onSelect: (id: number) => void;
  names: Names;
  onFavorite: (id: number, favorite: boolean) => void;
}

export function ListingList({ items, selected, onSelect, names, onFavorite }: Props) {
  if (items.length === 0) {
    return <p className="muted pad">Brak ogłoszeń w tym widoku.</p>;
  }
  return (
    <ul className="listing-list">
      {items.map((item) => (
        <li key={item.id}>
          <button
            className={`listing-row ${selected === item.id ? "selected" : ""} ${
              item.viewed_at ? "viewed" : "unseen"
            }`}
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
                  <span className="row-title">
                    <FavoriteStar
                      on={item.favorite}
                      onToggle={() => onFavorite(item.id, !item.favorite)}
                    />
                    {item.title}
                  </span>
                  <span className="row-price">
                    {item.price_change != null && (
                      <span
                        className={`price-change ${item.price_change < 0 ? "down" : "up"}`}
                        title="Zmiana od pierwszej zanotowanej ceny"
                      >
                        {item.price_change < 0 ? "↓" : "↑"} {money(Math.abs(item.price_change))}
                      </span>
                    )}
                    {money(item.price_pln)}
                  </span>
                </div>
                <div className="row-meta">
                  {item.verdict && <span className={`badge v-${item.verdict}`}>{VERDICT[item.verdict]}</span>}
                  {item.difficulty && (
                    <span className={`badge d-${item.difficulty}`}>{DIFFICULTY[item.difficulty]}</span>
                  )}
                  {!item.viewed_at && (
                    <span className="badge seen-new" title="Jeszcze nie otwierane">
                      nowe
                    </span>
                  )}
                  {item.changed_since_view && (
                    <span className="badge seen-changed" title="Cena lub opis zmieniły się od ostatniego przejrzenia">
                      zmiana
                    </span>
                  )}
                  {item.viewed_at && !item.changed_since_view && (
                    <span className="muted seen-ok" title={`Sprawdzone ${age(item.viewed_at)}`}>
                      ✓
                    </span>
                  )}
                  {item.status === "gone" && <span className="badge">zniknęło</span>}
                  {item.title_only && (
                    <span className="badge" title="Ocena tylko z tytułu – otwórz ogłoszenie, żeby uzupełnić opis">
                      tylko z tytułu
                    </span>
                  )}
                  {item.status === "active" && likelyOutdated(item.last_seen_at, item.posted_at) ? (
                    <span className="badge seen-changed" title="Dawno wystawione i dawno niepotwierdzone">
                      nieaktualne?
                    </span>
                  ) : (
                    item.status === "active" &&
                    daysSince(item.last_seen_at) >= STALE_DAYS && (
                      <span className="muted small" title="Ostatnie potwierdzenie, że ogłoszenie istnieje">
                        niesprawdzane {daysSince(item.last_seen_at)} dni
                      </span>
                    )
                  )}
                  <span className="muted">{names.model(item.model_key)}</span>
                  <span className="muted posted" title="Data wystawienia ogłoszenia">
                    {item.posted_at ? `· dodane ${age(item.posted_at)}` : "· data nieznana"}
                  </span>
                </div>
                <div className="row-bottom">
                  <span className="muted">Zysk:</span>{" "}
                  <span className={profitClass(item.expected_profit_min, item.expected_profit_max)}>
                    {item.expected_profit_max == null && item.verdict ? "brak wyceny" : range(item.expected_profit_min, item.expected_profit_max)}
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

/** Gwiazdka wewnątrz przycisku wiersza – span z rolą przycisku (zagnieżdżony <button> jest niedozwolony). */
export function FavoriteStar({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <span
      role="button"
      tabIndex={0}
      className={`fav ${on ? "on" : ""}`}
      title={on ? "Usuń z ulubionych" : "Dodaj do ulubionych"}
      aria-pressed={on}
      onClick={(e) => {
        e.stopPropagation();
        onToggle();
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          e.stopPropagation();
          onToggle();
        }
      }}
    >
      {on ? "★" : "☆"}
    </span>
  );
}
