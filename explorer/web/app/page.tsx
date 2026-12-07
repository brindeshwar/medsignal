"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DrugSearch } from "@/components/DrugSearch";
import { SignalLadder } from "@/components/SignalLadder";
import { api, pct, type DrugDetail, type Meta, page } from "@/lib/api";

const EXAMPLES = [
  { slug: "zolpidem", label: "Ambien" },
  { slug: "levonorgestrel", label: "Mirena" },
  { slug: "lisinopril", label: "Lisinopril" },
  { slug: "empagliflozin", label: "Jardiance" },
  { slug: "sertraline", label: "Zoloft" },
];

// Pre-specified in configs/signals.yaml before any signal was computed (ADR-0026).
const CASE_PTS = ["AMNESIA", "SOMNAMBULISM", "HALLUCINATION", "MEMORY IMPAIRMENT", "HEADACHE", "DIZZINESS"];

const STEPS = [
  ["Read the reviews", "A local language model labelled 9,956 reviews for side effects and reasons for stopping. A small encoder model learned from those labels and read all 249,449 reviews."],
  ["Name the side effects", "Each phrase a patient wrote (“couldn't remember anything”) is linked to a standard MedDRA term, the vocabulary FDA uses for adverse event reports."],
  ["Compare like with like", "For every drug and term, the proportional reporting ratio says how much more often it comes up than for other drugs, in reviews and separately in FAERS."],
  ["Show the evidence", "Every number links back to the reviews it came from, so you can judge whether the model read them correctly."],
];

export default function Home() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [zol, setZol] = useState<DrugDetail | null>(null);
  useEffect(() => {
    api<Meta>("/meta").then(setMeta).catch(() => {});
    api<DrugDetail>("/drugs/zolpidem").then(setZol).catch(() => {});
  }, []);
  const s = meta?.signals;
  const rows = zol
    ? CASE_PTS.map((pt) => zol.signals.find((r) => r.pt === pt)).filter((r) => r !== undefined)
    : [];

  return (
    <>
      <section className="mx-auto max-w-6xl px-5 sm:px-8 pt-16 pb-14">
        <h1 className="max-w-[18ch] text-[clamp(2.3rem,6vw,4.3rem)] leading-[1.02] font-semibold tracking-[-0.03em]">
          What patients say about their medicines, next to what FDA hears.
        </h1>
        <p className="mt-5 max-w-[62ch] text-[18px] leading-relaxed text-muted">
          Side effects and reasons for stopping, read from 249,449 drug reviews and set beside FDA adverse event
          reports and drug labels, with the patients’ own words behind every number.
        </p>
        <div className="mt-8 max-w-2xl">
          <DrugSearch />
          <p className="mt-3 text-[14px] text-muted">
            Try{" "}
            {EXAMPLES.map((e, i) => (
              <span key={e.slug}>
                <Link href={page(`/drug/?d=${e.slug}`)} className="underline hover:text-ink">
                  {e.label}
                </Link>
                {i < EXAMPLES.length - 1 ? ", " : ""}
              </span>
            ))}
          </p>
        </div>
      </section>

      <section aria-labelledby="case" className="border-y border-rule bg-surface">
        <div className="mx-auto max-w-6xl px-5 sm:px-8 py-12 grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)]">
          <div>
            <h2 id="case" className="text-[26px] leading-tight font-semibold tracking-tight">
              Reviewers of zolpidem describe memory loss and sleepwalking far more than other reviewers.
            </h2>
            <p className="mt-4 text-[16px] leading-relaxed text-muted max-w-[52ch]">
              In 2019 FDA added a boxed warning to zolpidem (Ambien) for complex sleep behaviours such as
              sleepwalking. We chose these terms before computing anything. Both sources flag amnesia,
              sleepwalking and hallucinations, while headache and dizziness, common with most drugs, are not
              disproportionate. Select a row to read the reviews.
            </p>
            <Link href={page("/drug/?d=zolpidem")} className="inline-block mt-5 underline text-[15px]">
              All side effects of zolpidem
            </Link>
          </div>
          <div className="min-w-0">
            {rows.length ? (
              <SignalLadder rows={rows} drugName="Zolpidem" />
            ) : (
              <p className="text-muted">Loading the zolpidem case study</p>
            )}
          </div>
        </div>
      </section>

      <section aria-labelledby="how" className="mx-auto max-w-6xl px-5 sm:px-8 py-14">
        <h2 id="how" className="text-[26px] font-semibold tracking-tight">How the numbers are made</h2>
        <ol className="mt-8 grid gap-8 md:grid-cols-4">
          {STEPS.map(([t, body], i) => (
            <li key={t}>
              <span className="text-[15px] text-muted">Step {i + 1}</span>
              <h3 className="mt-1 text-[17px] font-semibold">{t}</h3>
              <p className="mt-2 text-[15px] leading-relaxed text-muted">{body}</p>
            </li>
          ))}
        </ol>
        {s && meta && (
          <p className="mt-12 max-w-[76ch] text-[17px] leading-relaxed">
            Across {s.ingredients} drugs with at least 100 reviews, reviews flag{" "}
            {s.review_signals_evans.toLocaleString()} drug–side effect signals.{" "}
            {s.review_signals_also_faers_signal.toLocaleString()} of them are also signals in FAERS, and{" "}
            {s.review_signals_on_label.toLocaleString()} of the {s.review_signals_with_label_checked.toLocaleString()}{" "}
            we could check appear in the drug’s FDA label text. Of{" "}
            {meta.stop_profiles.reviews.toLocaleString()} reviews,{" "}
            {meta.stop_profiles.stopped_or_planned.toLocaleString()} say the person stopped or planned to stop, and{" "}
            {pct(meta.stop_profiles.reason_shares_of_stops.adverse_event)} of those name side effects as a reason.{" "}
            <Link href={page("/method/")} className="underline">
              Method and limitations
            </Link>
          </p>
        )}
      </section>
    </>
  );
}
