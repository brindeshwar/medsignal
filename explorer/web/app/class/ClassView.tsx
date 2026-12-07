"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { StopReasons } from "@/components/StopReasons";
import { api, displayName, pct, ptLabel, type ClassEntry, type DrugEntry, page } from "@/lib/api";

export function ClassView() {
  const slug = useSearchParams().get("c") ?? "";
  const [c, setC] = useState<ClassEntry | null>(null);
  const [drugs, setDrugs] = useState<DrugEntry[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!slug) return;
    api<ClassEntry>(`/classes/${encodeURIComponent(slug)}`)
      .then((x) => {
        setC(x);
        document.title = `${x.epc} | MedSignal`;
      })
      .catch((e: Error) => setErr(e.message));
    api<DrugEntry[]>("/drugs?limit=500").then(setDrugs).catch(() => {});
  }, [slug]);

  if (err || !slug)
    return (
      <div className="mx-auto max-w-3xl px-5 sm:px-8 py-14">
        <h1 className="text-2xl font-semibold mb-2">Class not found</h1>
        <p className="text-muted">
          Pick one from the <Link href={page("/classes/")} className="underline">list of drug classes</Link>.
        </p>
      </div>
    );
  if (!c) return <p className="mx-auto max-w-6xl px-5 sm:px-8 py-14 text-muted">Loading</p>;

  const members = drugs.filter((d) => c.drugs.includes(d.slug)).sort((a, b) => b.reviews - a.reviews);

  return (
    <article className="mx-auto max-w-6xl px-5 sm:px-8 py-10">
      <p className="text-[14px]">
        <Link href={page("/classes/")} className="underline text-muted hover:text-ink">All drug classes</Link>
      </p>
      <h1 className="mt-3 text-[clamp(1.9rem,4.5vw,3rem)] leading-[1.08] font-semibold tracking-[-0.02em] max-w-[26ch]">
        {c.epc}
      </h1>
      <p className="mt-3 text-[16px] text-muted max-w-[70ch]">
        {c.reviews.toLocaleString()} reviews of {c.ingredients} drugs. {pct(c.stopped_rate)} say the person stopped or
        planned to; {pct(c.ae_stop_rate, 1)} ({pct(c.ae_stop_lo, 1)} to {pct(c.ae_stop_hi, 1)}) because of a side effect.
      </p>

      <div className="mt-10 grid gap-12 lg:grid-cols-2">
        <section aria-labelledby="why">
          <h2 id="why" className="text-[22px] font-semibold tracking-tight mb-4">Why people stopped</h2>
          <StopReasons stop={c} />
          {c.top_quit_pts.length > 0 && (
            <p className="mt-5 text-[14px]">
              <span className="text-muted">Most named in reviews that stopped because of side effects: </span>
              {c.top_quit_pts.map(([pt, n]) => `${ptLabel(pt)} (${n})`).join(", ")}
            </p>
          )}
        </section>
        <section aria-labelledby="members">
          <h2 id="members" className="text-[22px] font-semibold tracking-tight mb-4">Drugs in this class</h2>
          <table className="w-full text-[14px]">
            <thead>
              <tr className="text-muted text-[12.5px]">
                <th scope="col" className="text-left font-normal pb-1">Drug</th>
                <th scope="col" className="text-right font-normal pb-1">Reviews</th>
                <th scope="col" className="text-right font-normal pb-1">Stopped for side effects</th>
              </tr>
            </thead>
            <tbody>
              {members.map((d) => (
                <tr key={d.slug} className="border-t border-rule">
                  <th scope="row" className="text-left font-normal py-1.5">
                    <Link href={page(`/drug/?d=${d.slug}`)} className="hover:underline">{displayName(d)}</Link>
                  </th>
                  <td className="text-right py-1.5">{d.reviews.toLocaleString()}</td>
                  <td className="text-right py-1.5">{pct(d.ae_stop_rate, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </article>
  );
}
