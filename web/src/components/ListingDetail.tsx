import { useCallback, useEffect, useState } from "react";
import type { Names } from "../App";
import { api, assetUrl } from "../api";
import { age, date, DIFFICULTY, MISSING, money, range, TRI, VERDICT } from "../labels";
import type { ListingDetail, Question } from "../types";
import { profitClass } from "./ListingList";
import { OutcomeForm } from "./OutcomeForm";

interface Props {
  id: number;
  names: Names;
  onBack: () => void;
  onChanged: () => void;
}

export function ListingDetailView({ id, names, onBack, onChanged }: Props) {
  const [data, setData] = useState<ListingDetail | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api.listing(id));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  /** Wykonuje akcję zwracającą nowy stan ogłoszenia (albo nic – wtedy przeładowuje). */
  const run = async (label: string, action: () => Promise<ListingDetail | unknown>): Promise<boolean> => {
    setBusy(label);
    setError(null);
    try {
      const result = await action();
      if (result && typeof result === "object" && "assessments" in result) setData(result as ListingDetail);
      else await load();
      onChanged();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(null);
    }
  };

  if (!data) {
    return <div className="pad muted">{error ?? "Ładowanie…"}</div>;
  }

  const a = data.assessments[0];
  const d = data.device;
  const openQuestion = data.questions.find((q) => q.status === "draft" || q.status === "sent");

  return (
    <article className="detail">
      <button className="link back" onClick={onBack}>
        ← Lista
      </button>

      <header className="detail-head">
        <div>
          <h2>{data.title}</h2>
          <p className="muted">
            {money(data.price_pln)}
            {data.location && ` · ${data.location}`} · {data.source}
            {data.url && (
              <>
                {" · "}
                <a href={data.url} target="_blank" rel="noreferrer">
                  otwórz ogłoszenie ↗
                </a>
              </>
            )}
          </p>
          <p className="muted small">
            Dodane:{" "}
            {data.posted_at ? (
              <strong className="text">
                {date(data.posted_at, true)} ({age(data.posted_at)})
              </strong>
            ) : (
              "nieznana – kliknij „I'll take care” na ogłoszeniu ponownie"
            )}
            {" · w Care od "}
            {date(data.first_seen_at)}
          </p>
        </div>
        {a && <span className={`badge big v-${a.verdict}`}>{VERDICT[a.verdict]}</span>}
      </header>

      {error && <div className="banner error">{error}</div>}

      {data.stored_photos.length > 0 && (
        <div className="gallery">
          {data.stored_photos.map((p) => (
            <a key={p.id} href={assetUrl(p.url)} target="_blank" rel="noreferrer">
              <img src={assetUrl(p.url)} alt="" loading="lazy" />
            </a>
          ))}
        </div>
      )}

      {a && (
        <section className="card">
          <h3>Ocena</h3>
          <div className="stats">
            <Stat label="Oczekiwany zysk" value={range(a.expected_profit_min, a.expected_profit_max)} cls={profitClass(a.expected_profit_min, a.expected_profit_max)} />
            <Stat label="Trudność" value={DIFFICULTY[a.difficulty]} />
            <Stat label="Szansa naprawy" value={a.success_probability != null ? `${Math.round(a.success_probability * 100)}%` : "–"} />
            <Stat label="Pewność oceny" value={`${Math.round(a.confidence * 100)}%`} />
            <Stat label="Części" value={range(a.parts_cost_min, a.parts_cost_max)} />
            <Stat label="Praca" value={a.labor_hours != null ? `${a.labor_hours} h` : "–"} />
            <Stat label="Sprawny sprzedasz za" value={range(a.resale_min, a.resale_max)} />
            <Stat label="Wartość jako dawca" value={range(a.donor_value_min, a.donor_value_max)} />
          </div>
          <ul className="reasons">
            {a.reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
          <div className="actions">
            <button disabled={!!busy} onClick={() => run("reprocess", () => api.reprocess(id))}>
              {busy === "reprocess" ? "Przeliczam…" : "Przelicz ponownie"}
            </button>
          </div>
        </section>
      )}

      <NotesCard
        initial={data.user_notes ?? ""}
        busy={busy === "notes"}
        disabled={!!busy}
        onSubmit={(text) => run("notes", () => api.setNotes(id, text))}
      />

      {openQuestion && (
        <QuestionCard
          q={openQuestion}
          busy={!!busy}
          onStatus={(status) => run("question", () => api.setQuestionStatus(openQuestion.id, status))}
        />
      )}

      <AnswerCard
        answers={data.answers}
        busy={busy === "answer"}
        disabled={!!busy}
        onSubmit={(text) => run("answer", () => api.addAnswer(id, text))}
      />

      {d && (
        <section className="card">
          <h3>Egzemplarz</h3>
          <dl className="facts">
            <Fact k="Model" v={names.model(d.model_key)} />
            <Fact k="Numer A" v={d.a_number} />
            <Fact k="Płyta" v={d.board_number} />
            <Fact k="Rok" v={d.year} />
            <Fact k="Procesor" v={d.chip} />
            <Fact k="RAM" v={d.ram_gb && `${d.ram_gb} GB`} />
            <Fact k="Dysk" v={d.storage_gb && `${d.storage_gb} GB`} />
            <Fact k="Włącza się" v={TRI[d.powers_on]} />
            <Fact k="Blokada iCloud" v={TRI[d.icloud_lock]} warn={d.icloud_lock !== "no"} />
            <Fact k="MDM" v={TRI[d.mdm_lock]} />
            <Fact k="Hasło EFI" v={TRI[d.firmware_lock]} />
            <Fact k="Na części" v={d.is_for_parts ? "tak" : "nie"} />
          </dl>
          <p>
            <strong>Usterki: </strong>
            {d.faults.length ? d.faults.map(names.fault).join(", ") : <span className="muted">nie rozpoznano</span>}
          </p>
          {d.missing_fields.length > 0 && (
            <p>
              <strong>Brakuje: </strong>
              {d.missing_fields.map((f) => MISSING[f] ?? f).join(", ")}
            </p>
          )}
          {d.extraction_notes && <p className="muted">Notatka LLM: {d.extraction_notes}</p>}
          <p className="muted small">Ekstrakcja: {d.extraction_method}</p>
        </section>
      )}

      <section className="card">
        <details>
          <summary>
            <h3 className="inline">Opis z ogłoszenia</h3>
          </summary>
          <p className="prewrap">{data.description || <span className="muted">brak</span>}</p>
          {Object.keys(data.params).length > 0 && (
            <dl className="facts">
              {Object.entries(data.params).map(([k, v]) => (
                <Fact key={k} k={k} v={v} />
              ))}
            </dl>
          )}
        </details>
      </section>

      <OutcomeForm
        outcome={data.outcome}
        price={data.price_pln}
        busy={busy === "outcome"}
        onSave={(o) => run("outcome", () => api.setOutcome(id, o))}
      />
    </article>
  );
}

function Stat({ label, value, cls }: { label: string; value: string; cls?: string }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className={`stat-value ${cls ?? ""}`}>{value}</span>
    </div>
  );
}

function Fact({ k, v, warn }: { k: string; v: string | number | null | undefined | false; warn?: boolean }) {
  return (
    <>
      <dt>{k}</dt>
      <dd className={warn ? "warn" : ""}>{v || v === 0 ? v : "–"}</dd>
    </>
  );
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Clipboard API wymaga HTTPS albo localhost – w sieci lokalnej po HTTP używamy starej metody
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

function QuestionCard({ q, busy, onStatus }: { q: Question; busy: boolean; onStatus: (s: string) => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <section className="card accent">
      <h3>
        Pytanie do sprzedającego <span className="badge">{q.status === "sent" ? "wysłane" : "szkic"}</span>
      </h3>
      <p className="prewrap quote">{q.text}</p>
      <div className="actions">
        <button
          className="primary"
          onClick={async () => {
            setCopied(await copyText(q.text));
            setTimeout(() => setCopied(false), 2000);
          }}
        >
          {copied ? "Skopiowano ✓" : "Kopiuj"}
        </button>
        {q.status === "draft" && (
          <button disabled={busy} onClick={() => onStatus("sent")}>
            Oznacz jako wysłane
          </button>
        )}
        <button className="ghost" disabled={busy} onClick={() => onStatus("dismissed")}>
          Odrzuć
        </button>
      </div>
    </section>
  );
}

function AnswerCard({
  answers,
  busy,
  disabled,
  onSubmit,
}: {
  answers: ListingDetail["answers"];
  busy: boolean;
  disabled: boolean;
  onSubmit: (text: string) => Promise<boolean>;
}) {
  const [text, setText] = useState("");
  return (
    <section className="card">
      <h3>Odpowiedź sprzedającego</h3>
      {answers.map((a) => (
        <p key={a.id} className="prewrap quote">
          {a.text}
        </p>
      ))}
      <textarea
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Wklej odpowiedź – ocena zostanie przeliczona"
      />
      <div className="actions">
        <button
          className="primary"
          disabled={disabled || !text.trim()}
          onClick={async () => {
            if (await onSubmit(text.trim())) setText("");
          }}
        >
          {busy ? "Analizuję…" : "Dodaj i przelicz"}
        </button>
      </div>
    </section>
  );
}

function NotesCard({
  initial,
  busy,
  disabled,
  onSubmit,
}: {
  initial: string;
  busy: boolean;
  disabled: boolean;
  onSubmit: (text: string) => Promise<boolean>;
}) {
  const [text, setText] = useState(initial);
  useEffect(() => setText(initial), [initial]);
  const changed = text.trim() !== initial.trim();
  return (
    <section className="card">
      <h3>Twoje uwagi</h3>
      <p className="muted small">
        Popraw to, co aplikacja źle odczytała. Uwagi są ważniejsze od treści ogłoszenia, np. „model A2338, nie był
        zalany, włącza się, iCloud wylogowany, ekran cały”.
      </p>
      <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Twoje korekty…" />
      <div className="actions">
        <button className="primary" disabled={disabled || !changed} onClick={() => onSubmit(text)}>
          {busy ? "Przeliczam…" : "Zapisz i przelicz"}
        </button>
      </div>
    </section>
  );
}
