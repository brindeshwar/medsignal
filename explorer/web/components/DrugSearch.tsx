"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { api, displayName, type DrugEntry, page } from "@/lib/api";

/** Combobox over ingredient and brand names; Enter opens the highlighted drug. */
export function DrugSearch({ autoFocus = false }: { autoFocus?: boolean }) {
  const router = useRouter();
  const listId = useId();
  const [q, setQ] = useState("");
  // Results are kept with the query they answer, so stale results are never shown.
  const [res, setRes] = useState<{ q: string; hits: DrugEntry[] }>({ q: "", hits: [] });
  const [active, setActive] = useState(0);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!q.trim()) return;
    const ctl = setTimeout(() => {
      api<DrugEntry[]>(`/drugs?q=${encodeURIComponent(q)}&limit=8`)
        .then((h) => {
          setRes({ q, hits: h });
          setActive(0);
          setError(false);
        })
        .catch(() => setError(true));
    }, 120);
    return () => clearTimeout(ctl);
  }, [q]);

  const answered = q.trim() !== "" && res.q === q;
  const hits = answered ? res.hits : [];
  const open = (d: DrugEntry) => router.push(page(`/drug/?d=${d.slug}`));
  const matched = (d: DrugEntry) => {
    const n = d.names.find((x) => x.toLowerCase().includes(q.trim().toLowerCase()));
    return n && n.toLowerCase() !== d.key ? n : null;
  };

  return (
    <div className="relative">
      <label htmlFor={`${listId}-input`} className="sr-only">
        Drug or brand name
      </label>
      <input
        id={`${listId}-input`}
        role="combobox"
        aria-expanded={hits.length > 0}
        aria-controls={listId}
        aria-activedescendant={hits.length ? `${listId}-${active}` : undefined}
        autoComplete="off"
        autoFocus={autoFocus}
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, hits.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && hits[active]) {
            open(hits[active]);
          } else if (e.key === "Escape") {
            setQ("");
          }
        }}
        placeholder="Type a drug or brand, e.g. Ambien, Mirena, lisinopril"
        className="w-full bg-surface border border-ink/70 rounded-md px-4 h-14 text-[18px] placeholder:text-muted/80 focus:outline-none focus-visible:outline-2"
      />
      {error && (
        <p className="mt-2 text-[14px] text-muted">
          Search is unavailable: the data server did not respond. Reload the page to try again.
        </p>
      )}
      {answered && !error && hits.length === 0 && (
        <p className="mt-2 text-[14px] text-muted">
          No drug with 100 or more reviews matches “{q.trim()}”. Try the generic name.
        </p>
      )}
      {hits.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-10 mt-1 w-full bg-surface border border-rule rounded-md shadow-[0_8px_24px_-12px_rgba(23,33,43,0.35)] py-1"
        >
          {hits.map((d, i) => (
            <li
              key={d.slug}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => {
                e.preventDefault();
                open(d);
              }}
              className={`px-4 py-2.5 cursor-pointer flex items-baseline gap-3 ${i === active ? "bg-paper" : ""}`}
            >
              <span className="font-medium">{displayName(d)}</span>
              {matched(d) && <span className="text-muted text-[14px]">as {matched(d)}</span>}
              <span className="ml-auto text-[13px] text-muted whitespace-nowrap">
                {d.reviews.toLocaleString()} reviews
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
