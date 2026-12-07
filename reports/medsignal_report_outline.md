# MedSignal technical report: outline and fact sheet

This is a **scaffold for the owner** to write `reports/medsignal_report.md` (4-6 pages, then PDF) in their own
words (PLAN Phase 5). It lists what each section should cover, the numbers to use and the file each number comes
from. It deliberately contains no finished prose. Copy a number only with its source; anything not yet measured
stays `TBD`.

Target length per section is a guide for a 4-6 page PDF (about 2,000-2,800 words plus 2-3 figures and 3-4 tables).

---

## 1. Abstract (about 150 words)

Cover, in one or two sentences each: the problem, the data, the method (teacher, student, linking, PRR),
the two or three headline results, and the main limitation.

Headline numbers to choose from:

| Fact | Value | Source |
|---|---|---|
| Reviews after de-duplication | 249,449 | `reports/data/build_report.json` |
| Student relaxed F1 on CADEC test | 0.795 ± 0.003 (teacher 0.806) | `reports/student/comparison.json` |
| Student speed vs teacher | 62 vs 1.3 posts/s | `reports/student/comparison.json` |
| MedDRA linking B-cubed F1 | 0.671 | `reports/normalization/cadec_test.json` |
| Review signals / also FAERS signals | 10,171 / 4,303 | `reports/signals/summary.json` |
| Side effects as a stop reason | 88.3% of stops | `reports/signals/stop_profiles.json` |

## 2. Introduction and motivation (about 300 words)

Questions to answer in your own words:
- Why are patient reviews worth reading for drug safety, and what do FAERS and labels miss?
- What did earlier work do (single drugs, manual comparison)? See `docs/RESEARCH.md`.
- What is new here: every drug with at least 100 reviews, models measured on expert data, evidence shown with quotes.
- Constraints that shaped the design: $0 budget, one 8 GB laptop GPU (AGENTS.md section 1).
- Optional, one honest sentence: this is a rebuild of an earlier college project whose results could not be
  reproduced, which is why every number here traces to a saved file (AGENTS.md section 7).

## 3. Data (about 300 words, 1 table, optionally 1 EDA figure)

Points:
- Sources: DrugRev (CC BY 4.0) and the UCI Drug Review copy of Drugs.com; why WebMD was dropped (`docs/DATA.md`).
- De-duplication before splitting: rules and counts (`reports/data/build_report.json`, ADR on de-duplication).
- Splits and what each is used for (`reports/data/splits_report.json`).
- Expert evaluation data: CADEC, and why it replaced an owner-annotated gold set (ADR-0018).
- Licensing: why only DrugRev text is quoted in the app (ADR-0028).

Figure candidates: `reports/eda/reviews_per_year.png`, `reports/eda/token_lengths.png` (justifies max_length 256).

## 4. Method (about 700 words, 1 pipeline diagram)

4.1 Teacher labelling
- Model and why (Gemma 4 E4B via Ollama, local, free): ADR in `docs/DECISIONS.md`.
- What it labels: side-effect spans, discontinuation, reasons, effectiveness; JSON schema; prompt tuned on CADEC dev
  only, never test.
- Sample: 9,956 labelled reviews (`reports/silver/summary.json`), stratified how and why.

4.2 Student distillation
- BioClinical ModernBERT span tagger + review-level heads; 3 seeds; why distil (speed: 62 vs 1.3 posts/s).
- Training details worth one line each: max_length 256, bf16, seeds 13 / 42 / 2026 (`configs/student.yaml`).

4.3 MedDRA linking
- Retrieve with SapBERT, rewrite low-confidence phrases with the LLM; vocabulary is the 6,328 PTs seen in FAERS
  because MedDRA itself is licensed (ADR-0024).

4.4 Signal detection
- PRR / ROR with 95% intervals; Evans criteria (a >= 3, PRR >= 2, chi-squared >= 4); reviews vs FAERS computed the
  same way; label check is a string match.
- Pre-specified zolpidem case study: say when and why the terms were fixed before computing (ADR in DECISIONS).

4.5 Stop profiles (ADR-0027) and the explorer (ADR-0028, ADR-0029) - keep the explorer to two or three sentences.

Diagram: the pipeline block from the README "How it works" section, redrawn.

## 5. Results (about 700 words, 3-4 tables, 1-2 figures)

Tables (all already in README with sources; copy from there):
- 5.1 Extraction on CADEC test: teacher, student (3 seeds), GLiNER-BioMed zero-shot.
- 5.2 Review-level labels vs teacher: discontinued 0.675 ± 0.023, effectiveness 0.765 ± 0.003, stop reasons
  0.741 ± 0.030 (micro-F1); majority baselines 0.19-0.21 and 0.12-0.13 (`reports/student/reviews_summary.json`).
- 5.3 Linking: exact 0.519, SapBERT 0.633, SapBERT + LLM 0.671 (B-cubed F1, CADEC test).
- 5.4 Zolpidem case study table with the two controls (`reports/signals/summary.json`).

Points to interpret, in your own words:
- Why the student nearly matches the teacher, and what the teacher's high precision / lower recall means.
- What 4,303 of 10,171 shared signals does and does not mean.
- Why 1,962 of 9,740 "on label" understates agreement (string match, synonyms).
- Stop reasons: 49,925 of 221,552 reviews stopped or planned to; side effects 88.3%; contraceptives highest
  side-effect stop rate (38.3%); CGRP antagonists where "didn't work" leads (26%)
  (`reports/signals/stop_profiles.json`).

Figure: `reports/figures/explorer_zolpidem.png` (explorer screenshot of the case study).

## 6. Error analysis (about 300 words)

Real errors already found (write up two or three, with the quote that shows each, from the explorer):
- "cramps" in contraceptive reviews linked to MUSCLE CRAMP (usually menstrual).
- Genital yeast infection in SGLT2 reviews sometimes linked to CANDIDA SEPSIS.
- "wake up throughout nite" linked to SOMNAMBULISM.
- What would fix them: context-aware linking, a small human-checked sample per drug class. Mark any fix not
  implemented as future work, not a result.

## 7. Limitations (about 250 words)

Use the README Limitations list as the checklist: reviewer selection bias, FAERS is not a rate, model errors reach
the tables, no human gold set for this corpus (CADEC is mostly statins and diclofenac), not causal.

## 8. Conclusion and future work (about 150 words)

Ideas: owner-annotated Drugs.com sample to measure stop labels against a human; context-aware linking; time trends
around label changes; other review sources with redistributable licences.

## References

Collect from `docs/RESEARCH.md` and the README Acknowledgements: DrugRev, UCI (Gräßer et al., 2018), CADEC
(Karimi et al., 2015), openFDA / FAERS, RxNav / RxClass, Gemma 4, BioClinical ModernBERT, SapBERT, GLiNER-BioMed,
Evans et al. (2001) for the signal criteria.

## Before converting to PDF

- [ ] Every number matches its JSON source (re-open the file, do not copy from memory).
- [ ] No result presented that the code did not produce; open items say `TBD`.
- [ ] Disclaimer: research prototype, not medical advice.
- [ ] Links to the repo, the Space and the two model cards.
