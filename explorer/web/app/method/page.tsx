"use client";

import { useEffect, useState } from "react";
import { api, type Meta } from "@/lib/api";

type Eval = {
  span_relaxed_f1: {
    student_mean: number;
    student_std: number;
    student_seeds: number;
    teacher: number;
    gliner_zero_shot: number;
    student_docs_per_second: number;
    teacher_docs_per_second: number;
  };
  normalisation_b3_f1: Record<"string" | "sapbert" | "sapbert_rewrite", { f1: number; lo: number; hi: number }>;
};

const f2 = (x: number) => x.toFixed(2);

export default function Method() {
  const [meta, setMeta] = useState<(Meta & { evaluation: Eval }) | null>(null);
  useEffect(() => {
    api<Meta & { evaluation: Eval }>("/meta").then(setMeta).catch(() => {});
  }, []);
  const e = meta?.evaluation;

  return (
    <article className="mx-auto max-w-3xl px-5 sm:px-8 py-12 text-[16.5px] leading-[1.7]">
      <h1 className="text-[clamp(1.9rem,4vw,2.8rem)] leading-tight font-semibold tracking-[-0.02em]">
        How it works, and where it can be wrong
      </h1>

      <h2 className="mt-10 text-[21px] font-semibold">Data</h2>
      <p className="mt-2">
        249,449 de-duplicated patient reviews from Drugs.com (2008 to 2023), from the DrugRev dataset (CC BY 4.0) and
        the UCI Drug Review dataset. FDA adverse event reports come from FAERS through openFDA; drug labels from openFDA;
        drug classes from NLM RxClass. Only drugs with at least 100 reviews are shown. Quotes are shown only from
        DrugRev, whose licence allows it.
      </p>

      <h2 className="mt-10 text-[21px] font-semibold">Finding side effects in reviews</h2>
      <p className="mt-2">
        A language model running locally (Gemma 4) labelled 9,956 reviews. A small encoder (BioClinical ModernBERT)
        learned from those labels and tagged every review. On CADEC, an expert-annotated set of patient posts that
        neither model saw in training, the encoder finds side-effect phrases with F1{" "}
        {e ? `${f2(e.span_relaxed_f1.student_mean)} ± ${e.span_relaxed_f1.student_std.toFixed(3)} over ${e.span_relaxed_f1.student_seeds} seeds` : "(loading)"}
        , close to the language model ({e ? f2(e.span_relaxed_f1.teacher) : "…"}) and about{" "}
        {e ? Math.round(e.span_relaxed_f1.student_docs_per_second / e.span_relaxed_f1.teacher_docs_per_second) : "…"}{" "}
        times faster. A general biomedical tagger with no training on reviews scores{" "}
        {e ? f2(e.span_relaxed_f1.gliner_zero_shot) : "…"}. F1 counts a phrase as found when it overlaps the expert’s.
      </p>

      <h2 className="mt-10 text-[21px] font-semibold">Naming them</h2>
      <p className="mt-2">
        Each phrase is linked to a MedDRA Preferred Term, the vocabulary of FAERS, by embedding similarity
        (SapBERT). When the match is weak, the language model first rewrites the phrase in clinical words. On CADEC this
        scores {e ? f2(e.normalisation_b3_f1.sapbert_rewrite.f1) : "…"} (B-cubed F1), against{" "}
        {e ? f2(e.normalisation_b3_f1.sapbert.f1) : "…"} without rewriting and{" "}
        {e ? f2(e.normalisation_b3_f1.string.f1) : "…"} for exact string matching. Many links are still wrong or
        too coarse, which is why every row shows the words that were linked.
      </p>

      <h2 className="mt-10 text-[21px] font-semibold">Comparing drugs</h2>
      <p className="mt-2">
        The proportional reporting ratio (PRR) divides the share of a drug’s reviews mentioning a side effect by the
        same share for all other drugs. It is computed separately for reviews and for FAERS reports. A signal follows
        the Evans criteria: at least 3 cases, PRR of 2 or more, chi-squared of 4 or more. The label check is a text
        search of the latest FDA label for the term or its words, so synonyms are missed and “not found on label”
        overstates what is new.
      </p>

      <h2 className="mt-10 text-[21px] font-semibold">What this cannot tell you</h2>
      <ul className="mt-2 list-disc pl-5 space-y-2">
        <li>A signal is a reason to look closer, not evidence that a drug causes the effect.</li>
        <li>
          Reviewers choose to write. People with a bad experience, or who quit, may be more likely to post, and each drug
          is reviewed by people with different conditions.
        </li>
        <li>FAERS counts every drug listed on a report, not only the one suspected, and reporting rises after news coverage.</li>
        <li>
          Stop reasons are model predictions checked only against the language model, not against human labels. About
          half of reviews saying a drug did not work do not say whether the person stopped.
        </li>
      </ul>

      {meta && (
        <p className="mt-12 text-[13px] text-muted">
          Data bundle built {meta.built_utc.slice(0, 10)} from commit {meta.git_sha}. {meta.attribution}
        </p>
      )}
    </article>
  );
}
