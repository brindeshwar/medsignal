
# MedSignal: patient drug reviews as drug-safety evidence

**Technical report, v1.0.0, December 2026.**
Code: <https://github.com/brindeshwar/medsignal> · Demo: <https://huggingface.co/spaces/brindeshwar/medsignal-explorer>

> Research prototype, not medical advice. Signals are hypotheses from self-selected reviews and spontaneous
> reports; neither shows that a drug causes an effect.

*Authorship note: this report was drafted by an AI coding agent (Claude Code) at the project owner's request
(ADR-0030). Every number is copied from a saved output file in the repository, named next to it.*

## Abstract

Patients describe side effects, and their reasons for stopping a medicine, in online reviews. Drug labels and FDA
adverse event reports (FAERS) capture only part of that experience. MedSignal processes 249,449 de-duplicated
Drugs.com reviews (2008-2023) on one 8 GB laptop GPU at no cost. A local LLM (Gemma 4 E4B) labels 9,956 reviews with
side-effect spans, discontinuation and stop reasons; BioClinical ModernBERT students learn those labels and process
every review. On the expert-annotated CADEC test set the student reaches a relaxed F1 of 0.795 ± 0.003 for
side-effect spans, against 0.806 for its teacher, while running about 50 times faster. Mentions are linked to
MedDRA Preferred Terms (B-cubed F1 0.671) and compared with 21 million FAERS reports using proportional reporting
ratios. Of 10,171 review signals across 370 drugs, 4,303 are also FAERS signals. A pre-specified zolpidem case study
recovers the complex sleep behaviours behind its 2019 boxed warning. Side effects account for 88.3% of stopping
decisions. All results are shown with their source quotes in a public explorer.

## 1. Introduction

Pharmacovigilance relies mainly on spontaneous reports such as FAERS, which clinicians, manufacturers and patients
file after a suspected reaction. These reports undercount mild but persistent effects, and they rarely say whether
the patient kept taking the drug. Review sites hold a different kind of evidence: people describe, in their own
words, what happened to them and whether they stopped. Earlier work compared reviews with FAERS by hand for single
drugs or small drug sets (`docs/RESEARCH.md`).

MedSignal asks: **what do patients report in reviews that FAERS and labels under-represent, measured
systematically across every drug with enough reviews?** It makes three contributions:

1. A pipeline that extracts side effects, discontinuation and stop reasons from every review, with each model
   scored on held-out expert-annotated data rather than on its own training labels.
2. Side-by-side disproportionality statistics from reviews and FAERS for 370 drugs, plus a label-text check.
3. An evidence explorer that puts the patients' own words behind every number, so a reader can check the
   extraction.

Two constraints shaped every choice: a budget of $0 (no paid APIs; local models only) and a single RTX 4060 Laptop
GPU with 8 GB of memory. The project is also a rebuild of an earlier college project whose reported results could
not be reproduced (ADR-0001). For that reason every number in this report is produced by code in the repository
and traced to a saved file.

## 2. Data

**Reviews.** The corpus merges two copies of Drugs.com reviews (ADR-0011): the UCI Drug Review dataset (161,297
training rows; the original UCI page has been withdrawn) and DrugRev from Mendeley Data (392,510 rows, CC BY 4.0,
2008-2023). The copies overlap heavily and DrugRev truncates many long reviews: of 106,854 matched pairs, 34.6% of
DrugRev texts are more than 10% shorter than the UCI text (`reports/data/build_report.json`).

**De-duplication before splitting.** Duplicates are removed within each source, then matched across sources on the
same date, rating and opening letters and digits (ADR-0023); a matched UCI review absorbs its DrugRev copies,
since the UCI text is the untruncated one. After dropping 629 ID collisions
and 5,112 very short reviews, **249,449 reviews** remain, covering 3,595 drug names. Duplicates matter: in the legacy
setup, 48.2% of test reviews also appeared in training, and a sentiment baseline scored 0.727 macro-F1; on
de-duplicated data the same model scores 0.631 (`reports/baselines/README.md`).

**Splits** are made after de-duplication (ADR-0013). Whole brand/generic drug groups (214 of 1,570) are held out as
an unseen-drug test set of 25,066 reviews; the rest is split 80/10/10 into train (179,507), validation (22,438) and
test (22,438), stratified by sentiment and source, with zero leakage of review IDs or held-out drug groups
(`reports/data/splits_report.json`).

**Expert evaluation data.** The plan originally included a 300-review gold set annotated by the owner (ADR-0004).
It was replaced by published expert-annotated corpora (ADR-0018), chiefly CADEC v2: 1,250 AskaPatient posts with
6,318 expert side-effect spans and MedDRA codes. Its test split (937 posts) was scored once, at the end; prompt and
threshold tuning used only its dev split.

**Reference data.** FAERS counts come from openFDA (21,054,159 reports, data as of 2026-10-28;
`reports/signals/faers.json`), drug labels from openFDA, and active ingredients and drug classes from NLM RxNav and
RxClass. Only DrugRev text (CC BY 4.0) is quoted in the app; reviews found only in the UCI copy, which may not be
redistributed, are never shown (ADR-0028).

## 3. Method

```
249,449 reviews
  -> teacher: Gemma 4 E4B (Ollama, Q4) labels 9,956 reviews (JSON schema v1.0)
  -> students: BioClinical ModernBERT span tagger + review-level heads, 3 seeds; label all reviews
  -> MedDRA linking: SapBERT nearest Preferred Term; LLM rewrite of low-confidence phrases
  -> per active ingredient: PRR / ROR with 95% CI in reviews and in FAERS; label text check
  -> stop-reason profiles per drug and class; evidence explorer
```

### 3.1 Teacher labelling

The teacher is Gemma 4 E4B, quantised to 4 bits and run locally with Ollama (ADR-0019). On CADEC dev it was as
accurate as the larger Qwen 3.5 9B (paired difference in relaxed F1 not significant) while running about 3.5 times
faster with fewer malformed outputs; paid APIs were ruled out by the budget. The prompt asks for a JSON object following annotation
schema v1.0 (ADR-0016): each side effect as an exact text span with severity and flags for withdrawal or beneficial
effects, whether the reviewer stopped (yes, planned, no, not stated), the reasons for stopping, and perceived
effectiveness. Prompt v2, tuned on CADEC dev only, asks for spans in the reviewer's own words, including intensity and
location, which raised dev relaxed F1 by about 0.03 over v1. A stratified sample of 10,000 training reviews
(ADR-0020) was labelled in 1.64 hours; 9,956 produced valid output, 98.8% on the first try
(`reports/silver/summary.json`). The teacher found side effects in 6,485 of them (18,402 spans), and marked 2,274 as
stopped and 339 as planning to stop.

### 3.2 Student distillation

Running the teacher over all 249,449 reviews would take about two days of GPU time, and it would have to be rerun
for every change. Instead, two encoder students learn the teacher's labels (ADR-0003, ADR-0021, ADR-0022), both
built on BioClinical ModernBERT (ADR-0006):

- a **span tagger** (BIO tags) for side-effect mentions;
- a **review-level model** with heads for discontinuation, effectiveness and multi-label stop reasons.

Both use `max_length` 256 (covering about 99% of reviews, `reports/eda/`), mixed precision, and three seeds
(13, 42, 2026); results are reported as mean ± standard deviation. GLiNER-BioMed, a zero-shot biomedical entity
model, serves as an external baseline, with its labels and threshold chosen on CADEC dev.

### 3.3 Linking to MedDRA

Signal statistics need a shared vocabulary, so each mention is linked to a MedDRA Preferred Term (PT), the
vocabulary FAERS uses (ADR-0007). MedDRA itself needs a licence, so the target vocabulary is the 6,328 PTs that
occur in FAERS (ADR-0024). A mention that matches a PT name exactly takes it; otherwise SapBERT embeds the mention
and the nearest PT is chosen. When the similarity is
below 0.75 (chosen on CADEC dev), the LLM first rewrites the patient phrase into clinical language ("can't sleep"
becomes "insomnia") and the result is linked again; 23.8% of CADEC test mentions were rewritten. Because the
licensed dictionary was unavailable, linking is scored by B-cubed F1, which compares how mentions are grouped rather
than exact codes.

### 3.4 Signal detection

Reviews are mapped to RxNorm active ingredients through RxNav (ADR-0025); 244,904 reviews resolve to exactly one
ingredient (`reports/signals/drugs.json`). For each ingredient with at least 100 reviews (370 ingredients) and each
PT, the same 2x2 table is built in both sources: reviews (or FAERS reports) of this drug with and without the term,
against all other drugs. From it come the proportional reporting ratio (PRR), the reporting odds ratio and their
95% intervals (ADR-0026). A pair is a signal under the Evans criteria: at least 3 cases, PRR of 2 or more and
chi-squared of 4 or more. Each review signal is also checked against the FDA label text by string match.

To guard against reading patterns into the results after the fact, one case study was fixed before any signal was
computed: **zolpidem**, whose label gained a boxed warning in 2019 for complex sleep behaviours such as
sleepwalking. The terms of interest and two controls (headache, dizziness) were recorded in ADR-0026.

### 3.5 Stop profiles and the explorer

For each drug and drug class (RxClass established pharmacologic class), stop profiles report the share of reviews
that stopped or planned to stop, Wilson 95% intervals, the share of each reason, and the PTs most often mentioned in
reviews that stopped because of side effects (ADR-0027). The explorer (ADR-0028) precomputes all of this into a
24 MB JSON bundle served by a Rust (axum) API and a Next.js interface. The public demo runs the same interface as a
static site on a free Hugging Face Space (ADR-0029).

## 4. Results

### 4.1 Finding side effects

**Table 1.** Side-effect span extraction on the CADEC test set (937 posts, scored once). Relaxed F1 counts a
predicted span as correct if it overlaps an expert span. Intervals are bootstrap 95% CIs; the student row is the
mean ± std over 3 seeds. Source: `reports/student/comparison.json`.

| System | Relaxed P | Relaxed R | Relaxed F1 | Strict F1 | Posts/s |
|---|---|---|---|---|---|
| LLM teacher (Gemma 4 E4B) | 0.948 | 0.701 | 0.806 [0.791, 0.821] | 0.578 | 1.3 |
| Student (BioClinical ModernBERT) | 0.899 ± 0.003 | 0.713 ± 0.007 | 0.795 ± 0.003 | 0.555 ± 0.004 | 62 |
| GLiNER-BioMed, zero-shot | 0.772 | 0.760 | 0.766 [0.752, 0.780] | 0.566 | n/a |

The student was trained only on the teacher's labels of Drugs.com reviews and never saw CADEC, yet it comes within
0.011 F1 of its teacher at roughly 50 times the speed, which made labelling the full corpus practical (498,197
mentions in 160,563 reviews; `reports/student/corpus_summary.json`). Both models are precise but miss about 30% of
expert spans. The gap between relaxed and strict F1 is boundary disagreement; part of it is structural, since
CADEC contains 1,066 discontinuous spans that BIO tags cannot represent.

### 4.2 Stopping, reasons and effectiveness

**Table 2.** Review-level student against the teacher's labels on held-out silver reviews (3 seeds, 999-1,026
reviews per seed). Source: `reports/student/reviews_summary.json`, `reports/student/reviews_seed*.json`.

| Label | Student | Majority baseline |
|---|---|---|
| Discontinued (4 classes), macro-F1 | 0.675 ± 0.023 | 0.19-0.21 |
| Stopped or planned (binary), F1 | 0.816 ± 0.033 | n/a |
| Effectiveness (4 classes), macro-F1 | 0.765 ± 0.003 | 0.12-0.13 |
| Stop reasons, micro-F1 | 0.741 ± 0.030 | 0 |

No expert data exists for these labels, so they measure agreement with the teacher, not correctness. The four-way
discontinuation label is the hardest because "planned" is rare (3.4% of the teacher's labels) and often implicit.

### 4.3 Linking to MedDRA

**Table 3.** Linking CADEC test mentions (4,358 expert-coded mentions, 592 distinct codes), B-cubed F1 with
bootstrap 95% CI. Source: `reports/normalization/cadec_test.json`.

| System | Precision | Recall | B-cubed F1 |
|---|---|---|---|
| Exact string match | 0.994 | 0.351 | 0.519 [0.505, 0.533] |
| SapBERT nearest PT | 0.636 | 0.631 | 0.633 [0.623, 0.643] |
| SapBERT + LLM rewrite | 0.610 | 0.744 | 0.671 [0.661, 0.680] |

Only 17.9% of patient phrases match a PT name exactly, which is why string matching has high precision but low
recall. The LLM rewrite mainly raises recall, by turning lay phrases into terms SapBERT can place.

### 4.4 Signals in reviews and FAERS

Across 370 drugs, 98,305 drug-PT pairs occur in reviews and **10,171** are signals by the Evans criteria
(`reports/signals/summary.json`). Of those, **4,303** (42%) are also signals in FAERS, and 6,481 (64%) have at least some
FAERS reports for the same drug and term. For the 9,740 review signals whose label could be checked, **1,962** (20%)
are found in the label text. Neither share means the rest is new: the label check is a string match that misses
synonyms ("weight gain" against WEIGHT INCREASED), and FAERS lists every drug a patient took.

**Table 4.** Pre-specified zolpidem case study (960 reviews). PRR in each source; terms were fixed before signals
were computed. Source: `reports/signals/summary.json`.

| Preferred Term | Reviews | PRR, reviews (95% lower bound) | PRR, FAERS | Signal in reviews / FAERS |
|---|---|---|---|---|
| Amnesia | 10 | 47.9 (24.5) | 3.8 | yes / yes |
| Somnambulism | 7 | 27.0 (12.4) | 26.6 | yes / yes |
| Hallucination | 18 | 8.2 (5.1) | 2.7 | yes / yes |
| Memory impairment | 33 | 5.2 (3.7) | 2.2 | yes / yes |
| Somnolence | 36 | 2.3 (1.7) | 3.1 | yes / yes |
| Headache (control) | 19 | 0.42 (0.27) | 1.48 | no / no |
| Dizziness (control) | 18 | 0.47 (0.30) | 1.47 | no / no |

The amnesia and sleep-behaviour terms behind the boxed warning stand out in both sources, while the two controls,
common with most drugs, do not. Reviews put amnesia far higher than FAERS does (PRR 47.9 against 3.8), consistent
with patients describing memory gaps that rarely reach a formal report, though the review count
behind it is small (10 reviews, lower bound 24.5). Rarer complex behaviours, such as
sleep-related eating, appear in only one review each and do not meet the three-case threshold.

![The zolpidem case study in the explorer: PRR with 95% intervals in reviews (teal) and FAERS (violet), with the amnesia row opened to show highlighted review quotes.](figures/explorer_zolpidem.png)

*Figure 1. The zolpidem case study in the public explorer. Dot: PRR; line: 95% interval (log scale); teal:
reviews; violet: FAERS. The amnesia row is open, with the linked words highlighted in each quote.*

### 4.5 Why people stop

Among the 221,552 reviews of the 370 drugs, **49,925** say the reviewer stopped or planned to stop
(`reports/signals/stop_profiles.json`). Side effects are a reason in **88.3%** of them, followed by "other"
(5.0%), lack of effect (4.5%), and cost or access and completed courses (1.6% each). The class with the highest
side-effect stop rate is estrogen + progestin contraceptives (23,393 reviews, 38.3%), most often over mood swings
and weight gain. Known pharmacology appears without being asked for: cough leads the side-effect stops for ACE
inhibitors, genital yeast infection for SGLT2 inhibitors, and muscle complaints for statins. CGRP receptor antagonists,
used to prevent migraine, have the highest share of stops for lack of effect of any class (26%).

## 5. Error analysis

The explorer shows the highlighted words behind every row, which made several systematic errors easy to find.

- **Context-free linking.** "Cramps" in contraceptive reviews almost always means menstrual cramps, but the linker
  sees the phrase alone and picks MUSCLE CRAMP. This inflates MUSCLE CRAMP for hormonal contraceptives: for ethinyl
  estradiol / norethindrone alone, 403 reviews that stopped over side effects are counted under it.
- **Wrong severity of a close term.** Some genital yeast infections in SGLT2 inhibitor reviews are linked to
  CANDIDA SEPSIS, a life-threatening bloodstream infection, because the embedding sits close to "candida".
- **Literal readings.** "Wake up throughout nite" was linked to SOMNAMBULISM (sleepwalking) instead of a sleep
  disturbance term.

Each error comes from linking a short phrase without its sentence or the drug's indication. Passing the sentence to
the rewrite step, or restricting candidate PTs by context, are the obvious next steps; neither is implemented, and
these errors remain in the published tables.

## 6. Limitations

- **Reviewers are not patients.** People with bad experiences, or who quit, may be more likely to write. Drugs are
  reviewed by people with different conditions, so comparisons between drugs are confounded by indication.
- **FAERS is not a rate.** It counts reports, not exposed patients; reports list every drug taken, not only the
  suspected one; and reporting rises after publicity and label changes.
- **Model errors reach the tables.** Extraction misses about 30% of expert spans, and linking errors such as those
  in section 5 are passed straight into the statistics.
- **Limited human evaluation.** There is no human gold set for this corpus. CADEC is mostly about statins and
  diclofenac, so its scores describe those drugs best, and the stop and effectiveness labels are checked only
  against the teacher.
- **Linking is scored without MedDRA.** B-cubed F1 measures whether mentions are grouped like the experts', not
  whether each PT name is right: a consistent wrong mapping is not penalised. CADEC codes are partly Lowest Level
  Terms, so precision is a lower bound. The vocabulary is limited to PTs seen in FAERS.
- **Not causal.** A signal is a reason to look closer, not evidence that a drug causes an effect.

## 7. Conclusion and future work

A single laptop GPU and free models are enough to turn a quarter of a million patient reviews into structured,
checkable drug-safety evidence. Distillation keeps most of the LLM's quality at a fraction of its cost, and
reviews reproduce known safety signals, such as zolpidem's complex sleep behaviours, alongside a large set of
patient-reported effects whose label status a string match cannot settle. The most useful next steps are a small
human-annotated Drugs.com sample to measure the stop labels directly, context-aware linking to fix the errors in
section 5, synonym-aware label matching, and time trends around label changes.

## References

- Gräßer F, Kallumadi S, Malberg H, Zaunseder S. Aspect-based sentiment analysis of drug reviews applying
  cross-domain and cross-data learning. *Proc. Digital Health*, 2018. (UCI Drug Review dataset)
- DrugRev dataset. Mendeley Data, doi:10.17632/64cc5w5dxy.1, CC BY 4.0.
- Karimi S, Metke-Jimenez A, Kemp M, Wang C. CADEC: a corpus of adverse drug event annotations.
  *J Biomed Inform*, 2015.
- Evans SJW, Waller PC, Davis S. Use of proportional reporting ratios (PRRs) for signal generation from
  spontaneous adverse drug reaction reports. *Pharmacoepidemiol Drug Saf*, 2001.
- Liu F, Shareghi E, Meng Z, Basaldella M, Collier N. Self-alignment pretraining for biomedical entity
  representations (SapBERT). *NAACL*, 2021.
- Sounack T, et al. BioClinical ModernBERT. 2025.
- GLiNER-BioMed. 2025.
- Gemma 4 model family. Google, 2026.
- U.S. FDA. FAERS and drug labels via openFDA, <https://open.fda.gov>.
- NLM RxNav and RxClass, <https://lhncbc.nlm.nih.gov/RxNav/>.
- Related work and design decisions: `docs/RESEARCH.md`, `docs/DECISIONS.md` in the repository.
