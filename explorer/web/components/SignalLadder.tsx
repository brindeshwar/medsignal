"use client";

import { Fragment, useMemo, useState } from "react";
import { ptLabel, type Quote, type SignalRow } from "@/lib/api";

const MIN = 0.1;
const MAX = 1000;
const TICKS = [0.1, 0.3, 1, 3, 10, 30, 100, 300, 1000];

function domain(rows: SignalRow[]): [number, number] {
  let lo = 0.5;
  let hi = 4;
  for (const r of rows) {
    for (const v of [r.rev_prr_lo, r.faers_prr_lo]) if (v != null && v > 0) lo = Math.min(lo, v);
    for (const v of [r.rev_prr_hi, r.faers_prr_hi]) if (v != null) hi = Math.max(hi, v);
  }
  const t0 = [...TICKS].reverse().find((t) => t <= Math.max(lo, MIN)) ?? MIN;
  const t1 = TICKS.find((t) => t >= Math.min(hi, MAX)) ?? MAX;
  return [t0, t1];
}

function fmt(x: number | null | undefined): string {
  if (x == null) return "n/a";
  return x >= 10 ? x.toFixed(0) : x >= 1 ? x.toFixed(1) : x.toFixed(2);
}

function LabelStatus({ r }: { r: SignalRow }) {
  if (r.on_label === true)
    return (
      <span className="text-muted" title="This term (or its words) appears in the FDA label text">
        <span aria-hidden>●</span> On label
      </span>
    );
  if (r.on_label === false)
    return (
      <span className="text-ink font-medium" title="Not found in the FDA label text by string match">
        <span aria-hidden>○</span> Not found on label
      </span>
    );
  return <span className="text-muted">No label text</span>;
}

export function QuoteText({ q }: { q: Quote }) {
  const [s, e] = q.hl;
  return (
    <>
      {q.text.slice(0, s)}
      <mark>{q.text.slice(s, e)}</mark>
      {q.text.slice(e)}
    </>
  );
}

type Tip = { x: number; y: number; r: SignalRow } | null;

/**
 * Patient reviews vs FAERS, one row per side effect: PRR with 95% CI on a shared log axis.
 * PRR = how much more often this effect is reported for this drug than for all other drugs in the
 * same source. Click a row for the review quotes behind it.
 */
export function SignalLadder({
  rows,
  drugName,
  expandable = true,
}: {
  rows: SignalRow[];
  drugName: string;
  expandable?: boolean;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [tip, setTip] = useState<Tip>(null);
  const [d0, d1] = useMemo(() => domain(rows), [rows]);
  // Inset 4% each side so end ticks and dots are not clipped by the neighbouring columns.
  const x = (v: number) =>
    4 +
    ((Math.log10(Math.min(Math.max(v, d0), d1)) - Math.log10(d0)) /
      (Math.log10(d1) - Math.log10(d0))) *
      92;
  const ticks = TICKS.filter((t) => t >= d0 && t <= d1);

  const Interval = ({ lo, hi, mid, cls, y }: { lo: number | null; hi: number | null; mid: number | null; cls: string; y: number }) =>
    mid == null || lo == null ? null : (
      <g>
        <line x1={`${x(lo)}%`} x2={`${x(hi ?? mid)}%`} y1={y} y2={y} className={cls} strokeWidth={2} strokeLinecap="round" stroke="currentColor" />
        <circle cx={`${x(mid)}%`} cy={y} r={4.5} className={cls} fill="currentColor" stroke="var(--surface)" strokeWidth={2} />
      </g>
    );

  return (
    <div className="relative">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-[13px] text-muted mb-3">
        <span className="flex items-center gap-2">
          <svg width="22" height="10" aria-hidden><line x1="1" x2="21" y1="5" y2="5" stroke="var(--reviews)" strokeWidth="2" strokeLinecap="round" /><circle cx="11" cy="5" r="4" fill="var(--reviews)" stroke="var(--surface)" strokeWidth="2" /></svg>
          Patient reviews
        </span>
        <span className="flex items-center gap-2">
          <svg width="22" height="10" aria-hidden><line x1="1" x2="21" y1="5" y2="5" stroke="var(--faers)" strokeWidth="2" strokeLinecap="round" /><circle cx="11" cy="5" r="4" fill="var(--faers)" stroke="var(--surface)" strokeWidth="2" /></svg>
          FDA FAERS reports
        </span>
        <span>Dot: PRR. Line: 95% interval. Right of 1 = reported more often than for other drugs.</span>
      </div>

      <table className="w-full border-collapse text-[14px]">
        <caption className="sr-only">
          Side effects of {drugName}: proportional reporting ratio in patient reviews and in FAERS
        </caption>
        <thead>
          <tr className="text-muted text-[12.5px]">
            <th scope="col" className="text-left font-normal pb-2 w-[34%] sm:w-[24%]">Side effect (MedDRA)</th>
            <th scope="col" className="font-normal pb-2 hidden sm:table-cell px-2">
              <div className="relative h-4">
                {ticks.map((t) => (
                  <span key={t} className="absolute -translate-x-1/2" style={{ left: `${x(t)}%` }}>
                    {t}
                  </span>
                ))}
              </div>
            </th>
            <th scope="col" className="text-right font-normal pb-2 pl-3 w-[22%] sm:w-[10%]">Reviews</th>
            <th scope="col" className="text-right font-normal pb-2 w-[30%] sm:w-[15%]">FDA label</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const isOpen = open === r.pt;
            return (
              <Fragment key={r.pt}>
                <tr
                  className={`border-t border-rule ${expandable ? "cursor-pointer hover:bg-paper" : ""} ${isOpen ? "bg-paper" : ""}`}
                  onClick={() => expandable && setOpen(isOpen ? null : r.pt)}
                >
                  <th scope="row" className="text-left font-normal py-2 pr-3 align-middle">
                    {expandable ? (
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        className="text-left hover:underline"
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpen(isOpen ? null : r.pt);
                        }}
                      >
                        {ptLabel(r.pt)}
                      </button>
                    ) : (
                      ptLabel(r.pt)
                    )}
                    {r.rev_signal_evans && (
                      <span className="block text-[12px] text-muted">
                        Review signal{r.faers_signal_evans ? ", also in FAERS" : ""}
                      </span>
                    )}
                  </th>
                  <td
                    className="hidden sm:table-cell py-1 px-2 relative"
                    onMouseMove={(e) => {
                      const b = (e.currentTarget.offsetParent as HTMLElement).getBoundingClientRect();
                      setTip({ x: e.clientX - b.left, y: e.clientY - b.top, r });
                    }}
                    onMouseLeave={() => setTip(null)}
                  >
                    <svg width="100%" height="30" className="block overflow-visible" aria-hidden>
                      {ticks.map((t) => (
                        <line key={t} x1={`${x(t)}%`} x2={`${x(t)}%`} y1={0} y2={30} stroke={t === 1 ? "var(--muted)" : "var(--grid)"} strokeWidth={1} />
                      ))}
                      <Interval lo={r.rev_prr_lo} hi={r.rev_prr_hi} mid={r.rev_prr} cls="text-reviews" y={10} />
                      <Interval lo={r.faers_prr_lo} hi={r.faers_prr_hi} mid={r.faers_prr} cls="text-faers" y={21} />
                    </svg>
                  </td>
                  <td className="text-right py-2 align-middle">
                    {r.rev_a}
                    <span className="block text-[12px] text-muted">
                      of {r.rev_n_drug.toLocaleString()}
                    </span>
                  </td>
                  <td className="text-right py-2 align-middle text-[13px]">
                    <LabelStatus r={r} />
                  </td>
                </tr>
                {isOpen && (
                  <tr className="bg-paper">
                    <td colSpan={4} className="pb-5 pt-1 px-1">
                      <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[13px] text-muted mb-4 max-w-3xl">
                        <div>
                          <dt>PRR in reviews</dt>
                          <dd className="text-ink text-[15px]">
                            {fmt(r.rev_prr)} <span className="text-muted">({fmt(r.rev_prr_lo)} to {fmt(r.rev_prr_hi)})</span>
                          </dd>
                        </div>
                        <div>
                          <dt>PRR in FAERS</dt>
                          <dd className="text-ink text-[15px]">
                            {fmt(r.faers_prr)} <span className="text-muted">({fmt(r.faers_prr_lo)} to {fmt(r.faers_prr_hi)})</span>
                          </dd>
                        </div>
                        <div>
                          <dt>Reviews mentioning it</dt>
                          <dd className="text-ink text-[15px]">
                            {r.rev_a} of {r.rev_n_drug.toLocaleString()}
                          </dd>
                        </div>
                        <div>
                          <dt>FAERS reports</dt>
                          <dd className="text-ink text-[15px]">{r.faers_a?.toLocaleString() ?? "none"}</dd>
                        </div>
                      </dl>
                      {r.quotes.length ? (
                        <ul className="space-y-3 max-w-[70ch]">
                          {r.quotes.map((q, i) => (
                            <li key={i} className="border-l-2 border-reviews pl-4">
                              <blockquote className="font-voice text-[16px] leading-[1.65]">
                                <QuoteText q={q} />
                              </blockquote>
                              <p className="text-[12.5px] text-muted mt-1">
                                Rated {q.rating}/10, {q.date}
                              </p>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-[14px] text-muted">
                          No quotable review for this row: its reviews come from a source that may not be
                          redistributed.
                        </p>
                      )}
                      <p className="text-[12.5px] text-muted mt-4 max-w-[70ch]">
                        Highlighted words were found by the model and linked to this MedDRA term automatically.
                        Some links are wrong; the quotes let you check.
                      </p>
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>

      {tip && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-20 bg-surface border border-rule rounded-md px-3 py-2 text-[12.5px] shadow-[0_8px_24px_-12px_rgba(23,33,43,0.35)] whitespace-nowrap"
          style={{ left: tip.x + 14, top: tip.y + 14 }}
        >
          <div className="font-medium text-ink mb-1">{ptLabel(tip.r.pt)}</div>
          <div className="flex items-center gap-2">
            <span className="inline-block w-2 h-2 rounded-full bg-reviews" aria-hidden />
            Reviews PRR {fmt(tip.r.rev_prr)} ({fmt(tip.r.rev_prr_lo)} to {fmt(tip.r.rev_prr_hi)})
          </div>
          <div className="flex items-center gap-2">
            <span className="inline-block w-2 h-2 rounded-full bg-faers" aria-hidden />
            FAERS PRR {fmt(tip.r.faers_prr)} ({fmt(tip.r.faers_prr_lo)} to {fmt(tip.r.faers_prr_hi)})
          </div>
        </div>
      )}
    </div>
  );
}
