"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { DrugSearch } from "@/components/DrugSearch";
import { SignalLadder } from "@/components/SignalLadder";
import { StopReasons } from "@/components/StopReasons";
import { api, displayName, pct, ptLabel, type DrugDetail, type SignalRow } from "@/lib/api";

const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

const FILTERS: { id: string; label: string; keep: (r: SignalRow) => boolean }[] = [
  { id: "signals", label: "Review signals", keep: (r) => r.rev_signal_evans },
  { id: "shared", label: "Also a FAERS signal", keep: (r) => r.rev_signal_evans && !!r.faers_signal_evans },
  { id: "unlabelled", label: "Signal not found on label", keep: (r) => r.rev_signal_evans && r.on_label === false },
  { id: "all", label: "Everything mentioned 3+ times", keep: () => true },
];

const SORTS: { id: string; label: string; cmp: (a: SignalRow, b: SignalRow) => number }[] = [
  { id: "count", label: "Most mentioned", cmp: (a, b) => b.rev_a - a.rev_a },
  { id: "prr", label: "Most disproportionate", cmp: (a, b) => b.rev_prr_lo - a.rev_prr_lo },
];

export function DrugView() {
  const slug = useSearchParams().get("d") ?? "";
  // Loaded data is kept with its slug, so a new slug shows "Loading" instead of the old drug.
  const [got, setGot] = useState<{ slug: string; d?: DrugDetail; err?: string }>({ slug: "" });
  const d = got.slug === slug ? (got.d ?? null) : null;
  const err = got.slug === slug ? (got.err ?? null) : null;
  const [filter, setFilter] = useState("signals");
  const [sort, setSort] = useState("count");

  useEffect(() => {
    if (!slug) return;
    api<DrugDetail>(`/drugs/${encodeURIComponent(slug)}`)
      .then((x) => {
        setGot({ slug, d: x });
        document.title = `${displayName(x)} | MedSignal`;
      })
      .catch((e: Error) => setGot({ slug, err: e.message }));
  }, [slug]);

  const rows = useMemo(() => {
    if (!d) return [];
    const f = FILTERS.find((x) => x.id === filter)!;
    const s = SORTS.find((x) => x.id === sort)!;
    return d.signals.filter(f.keep).sort(s.cmp);
  }, [d, filter, sort]);

  if (!slug || err === "not-found")
    return (
      <div className="mx-auto max-w-3xl px-5 sm:px-8 py-14">
        <h1 className="text-2xl font-semibold mb-2">Choose a drug</h1>
        <p className="text-muted mb-6">
          {slug ? `There is no drug called “${slug}” in the data. ` : ""}Search by generic or brand name.
        </p>
        <DrugSearch autoFocus />
      </div>
    );
  if (err)
    return (
      <p className="mx-auto max-w-6xl px-5 sm:px-8 py-14 text-muted">
        The data server did not respond ({err}). Reload the page to try again.
      </p>
    );
  if (!d) return <p className="mx-auto max-w-6xl px-5 sm:px-8 py-14 text-muted">Loading</p>;

  const name = displayName(d);
  const brands = d.names.filter((n) => n.toLowerCase() !== d.key).slice(0, 8);
  const s = d.stop;
  const counts = Object.fromEntries(FILTERS.map((f) => [f.id, d.signals.filter(f.keep).length]));

  return (
    <article className="mx-auto max-w-6xl px-5 sm:px-8 py-10">
      <header className="grid gap-6 lg:grid-cols-[1fr_320px] lg:items-end border-b border-rule pb-8">
        <div>
          <h1 className="text-[clamp(2rem,5vw,3.4rem)] leading-[1.05] font-semibold tracking-[-0.02em]">
            {name}
          </h1>
          {brands.length > 0 && <p className="mt-2 text-muted text-[15px]">Reviewed as {brands.join(", ")}</p>}
          {d.epc && (
            <p className="mt-1 text-[15px]">
              Class:{" "}
              <Link className="underline" href={`/class/?c=${slugify(d.epc)}`}>
                {d.epc}
              </Link>
            </p>
          )}
        </div>
        <dl className="grid grid-cols-3 gap-4 text-[13px] text-muted">
          <div>
            <dt>Reviews</dt>
            <dd className="text-ink text-[22px] font-semibold">{d.reviews.toLocaleString()}</dd>
          </div>
          <div>
            <dt>Mean rating</dt>
            <dd className="text-ink text-[22px] font-semibold">{d.mean_rating?.toFixed(1) ?? "n/a"}</dd>
          </div>
          <div>
            <dt>Stopped</dt>
            <dd className="text-ink text-[22px] font-semibold">{pct(s.stopped_rate)}</dd>
          </div>
        </dl>
      </header>

      <section aria-labelledby="sx" className="mt-10">
        <h2 id="sx" className="text-[22px] font-semibold tracking-tight">Side effects patients describe</h2>
        <p className="mt-1 text-muted text-[15px] max-w-[72ch]">
          Each row compares how disproportionately a side effect is reported for {name} in patient reviews and in
          FDA FAERS. A review signal needs at least 3 reviews, PRR of 2 or more and chi-squared of 4 or more (Evans
          criteria). Select a row to read what patients wrote.
        </p>

        <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
          <div role="radiogroup" aria-label="Show" className="flex flex-wrap gap-1.5">
            {FILTERS.map((f) => (
              <button
                key={f.id}
                role="radio"
                aria-checked={filter === f.id}
                onClick={() => setFilter(f.id)}
                className={`px-3 h-9 rounded-md border text-[14px] ${filter === f.id ? "bg-ink text-paper border-ink" : "border-rule hover:border-ink/50"}`}
              >
                {f.label} <span className={filter === f.id ? "opacity-70" : "text-muted"}>{counts[f.id]}</span>
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-[14px] text-muted">
            Sort
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="bg-surface border border-rule rounded-md h-9 px-2 text-ink"
            >
              {SORTS.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mt-6">
          {rows.length ? (
            <SignalLadder rows={rows} drugName={name} />
          ) : (
            <p className="text-muted">
              Nothing in this view. Choose “Everything mentioned 3+ times” to see all side effects reviewers named.
            </p>
          )}
        </div>
      </section>

      <div className="mt-14 grid gap-12 lg:grid-cols-2">
        <section aria-labelledby="stop">
          <h2 id="stop" className="text-[22px] font-semibold tracking-tight">Why people stopped</h2>
          <p className="mt-1 mb-5 text-muted text-[15px] max-w-[60ch]">
            {s.stopped.toLocaleString()} of {s.reviews.toLocaleString()} reviews ({pct(s.stopped_rate)}, 95% interval{" "}
            {pct(s.stopped_lo)} to {pct(s.stopped_hi)}) say the person stopped or planned to. Share of those stops,
            by reason; a review can give more than one.
          </p>
          <StopReasons stop={s} />
          {d.top_quit_pts.length > 0 && (
            <p className="mt-5 text-[14px] max-w-[60ch]">
              <span className="text-muted">Most named in reviews that stopped because of side effects: </span>
              {d.top_quit_pts.map(([pt, n]) => `${ptLabel(pt)} (${n})`).join(", ")}
            </p>
          )}
        </section>

        <section aria-labelledby="faers">
          <h2 id="faers" className="text-[22px] font-semibold tracking-tight">Most reported to FDA</h2>
          <p className="mt-1 mb-5 text-muted text-[15px] max-w-[60ch]">
            The FAERS signals for {name} with the most reports. Reports come from patients, clinicians and
            manufacturers; many concern the condition treated, not the drug.
          </p>
          <table className="w-full text-[14px]">
            <thead>
              <tr className="text-muted text-[12.5px]">
                <th scope="col" className="text-left font-normal pb-1">MedDRA term</th>
                <th scope="col" className="text-right font-normal pb-1">Reports</th>
                <th scope="col" className="text-right font-normal pb-1">PRR</th>
              </tr>
            </thead>
            <tbody>
              {d.faers_top.map((f) => (
                <tr key={f.pt} className="border-t border-rule">
                  <th scope="row" className="text-left font-normal py-1.5">{ptLabel(f.pt)}</th>
                  <td className="text-right py-1.5">{f.a.toLocaleString()}</td>
                  <td className="text-right py-1.5">{f.prr.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </article>
  );
}
