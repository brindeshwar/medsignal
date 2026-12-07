"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, pct, type ClassEntry } from "@/lib/api";

const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

/** Classes ranked by the lower 95% bound of the side-effect stop rate (ADR-0027). */
export default function Classes() {
  const [cls, setCls] = useState<ClassEntry[] | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    api<ClassEntry[]>("/classes").then(setCls).catch(() => setErr(true));
  }, []);
  const rows = useMemo(() => (cls ? [...cls].sort((a, b) => b.ae_stop_lo - a.ae_stop_lo) : []), [cls]);
  const max = Math.max(0.05, ...rows.map((r) => r.ae_stop_hi));

  return (
    <div className="mx-auto max-w-6xl px-5 sm:px-8 py-12">
      <h1 className="text-[clamp(1.9rem,4vw,2.8rem)] leading-tight font-semibold tracking-[-0.02em] max-w-[24ch]">
        Which drug classes do reviewers quit because of side effects?
      </h1>
      <p className="mt-4 max-w-[70ch] text-[16px] leading-relaxed text-muted">
        Share of reviews saying the person stopped, or planned to stop, because of a side effect. Classes are FDA
        Established Pharmacologic Classes with at least two drugs. Sorted by the lower end of the 95% interval, so
        small classes do not top the list by chance. People who quit may be more likely to write a review, so these
        rates describe reviewers, not all patients.
      </p>
      {err && <p className="mt-8 text-muted">The data server did not respond. Reload the page to try again.</p>}
      {cls && (
        <table className="mt-8 w-full text-[14px]">
          <caption className="sr-only">Drug classes by share of reviews that stopped because of side effects</caption>
          <thead>
            <tr className="text-muted text-[12.5px]">
              <th scope="col" className="text-left font-normal pb-2">Class</th>
              <th scope="col" className="text-left font-normal pb-2 hidden md:table-cell w-[36%]">
                Stopped because of side effects (95% interval)
              </th>
              <th scope="col" className="text-right font-normal pb-2 pl-4">Rate</th>
              <th scope="col" className="text-right font-normal pb-2 pl-4">Reviews</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.epc} className="border-t border-rule">
                <th scope="row" className="text-left font-normal py-2 pr-3">
                  <Link href={`/class/?c=${slugify(c.epc)}`} className="hover:underline">
                    {c.epc}
                  </Link>
                  <span className="block text-[12px] text-muted">{c.ingredients} drugs</span>
                </th>
                <td className="py-2 pl-2 hidden md:table-cell">
                  <svg width="100%" height="14" aria-hidden className="block overflow-visible">
                    <line
                      x1={`${(c.ae_stop_lo / max) * 100}%`}
                      x2={`${(c.ae_stop_hi / max) * 100}%`}
                      y1={7}
                      y2={7}
                      stroke="var(--reviews)"
                      strokeWidth={2}
                      strokeLinecap="round"
                    />
                    <circle cx={`${(c.ae_stop_rate / max) * 100}%`} cy={7} r={4.5} fill="var(--reviews)" stroke="var(--surface)" strokeWidth={2} />
                  </svg>
                </td>
                <td className="text-right py-2 pl-4">{pct(c.ae_stop_rate, 1)}</td>
                <td className="text-right py-2 pl-4 text-muted">{c.reviews.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
