# Architecture & Design Decisions (ADR log)

> Lightweight ADRs. Append new entries; never delete. To reverse a decision, add a new ADR that **supersedes** the old one.
> Write the *why* in plain language; the owner must be able to defend each one in an interview.

Template:

```
## ADR-XXXX: Title
- Date: YYYY-MM-DD · Status: Proposed | Accepted | Superseded by ADR-YYYY
- Context: what problem / constraint
- Decision: what we chose
- Alternatives: what else was considered and why not
- Consequences: trade-offs we accept
```

---

## ADR-0001: Rebuild instead of patching the legacy project
- Date: 2026-10-13 · Status: Accepted
- Context: Legacy repo reported a simulated confusion matrix, incorrect class statistics, and had train/test leakage (~30% duplicate reviews). The task itself (5-class sentiment on Drugs.com) is a saturated student project.
- Decision: Start fresh on branch `rebuild`; keep legacy at tag `v0-minor-project`; reuse only ideas.
- Alternatives: Fix bugs and re-run (fast, but leaves a commodity project).
- Consequences: More work up front; no legacy numbers are reused.

## ADR-0002: Project direction: ADE extraction + discontinuation reasons vs FAERS/labels
- Date: 2026-10-13 · Status: Accepted
- Context: Owner wants resume value, current tech, real-world value, $0. Prior work compares reviews with FAERS only for single drugs (hypnotics 2019, tramadol 2022, semaglutide 2024), manually. No automated all-drug comparison found.
- Decision: Build a pipeline covering 3,000+ drugs: extract ADEs + discontinuation reasons, normalise to MedDRA PTs, compare with FAERS and labels.
- Alternatives: Pure sentiment benchmark (saturated); RAG chatbot product (low value, hallucination risk); ADE-only (misses an easy, high-interest feature).
- Consequences: Several stages each need evaluation; findings are hypotheses, not causal claims.

## ADR-0003: LLM as teacher, encoder as student (distillation)
- Date: 2026-10-13 · Status: Accepted
- Context: No budget for human annotation at scale; running an LLM on 215K reviews on a laptop GPU would take ~200 h.
- Decision: Local LLM labels ~10K reviews → train an encoder token classifier on those labels → run encoder on everything.
- Alternatives: LLM on everything (too slow); encoder on public ADE corpora only (CADEC/PsyTAR are small and domain-shifted).
- Evidence: Vedula et al. 2025 (arXiv 2501.00031): distilled BioBERT beat its LLM teacher, ~12x faster.
- Consequences: Student inherits teacher errors → teacher must be measured against a human gold set.

## ADR-0004: Human gold set of 300 reviews, annotated by the owner
- Date: 2026-10-13 · Status: Superseded by ADR-0018
- Context: LLM labels on noisy social text are unreliable (5-shot F1 ~49-66 on SMM4H/CADEC in 2025 benchmarks). Credible work validates on human labels.
- Decision: Owner annotates 300 Drugs.com reviews (LLM pre-annotation, human correction), split dev/test. Optional 100 WebMD reviews for cross-platform eval.
- Consequences: ~6-10 h owner time; small test set → report confidence intervals.

## ADR-0005: No LLM fine-tuning above 2B parameters
- Date: 2026-10-13 · Status: Accepted
- Context: Unsloth advises against 4-bit QLoRA on Qwen3.5; bf16 LoRA needs ~10 GB for 4B. GPU has 8 GB.
- Decision: LLMs used for inference only (Ollama, ~9B @ Q4). Optional experiment: LoRA on a <=2B model.
- Consequences: Extraction at scale relies on the encoder student.

## ADR-0006: Encoder choice: BioClinical ModernBERT, GLiNER-BioMed as baseline
- Date: 2026-10-13 · Status: Accepted (revisit if benchmarks disagree)
- Context: Need a fast, accurate span tagger for medical-ish informal text.
- Decision: BioClinical ModernBERT-base (2025, biomedical+clinical pretraining, 8K context) as student; GLiNER-BioMed zero-shot as baseline.
- Alternatives: DeBERTa-v3, PubMedBERT, BioBERT (keep as fallback if ModernBERT is problematic on Windows).

## ADR-0007: Normalise to MedDRA Preferred Terms as used in FAERS
- Date: 2026-10-13 · Status: Accepted
- Context: Comparison with FAERS requires the same vocabulary. Full MedDRA LLT linking tops out at ~40% Acc@1 (ALTA 2025).
- Decision: Target = PT vocabulary observed in FAERS reactions (via openFDA). Pipeline: SapBERT + lexical retrieval → cross-encoder rerank → LLM verify low-confidence.
- Consequences: Report Acc@1/Acc@5; MedDRA licence terms to be checked before redistributing any mapping table.

## ADR-0008: Evidence explorer, not a RAG chatbot
- Date: 2026-10-13 · Status: Accepted
- Context: Hallucination is the most-cited LLM limitation in pharmacovigilance (2025 systematic review).
- Decision: UI shows filters, statistics and verbatim review quotes. Any LLM summary must cite quotes and is optional.

## ADR-0009: Tooling: uv, ruff, mypy, pytest, pre-commit, GitHub Actions, Ollama
- Date: 2026-10-13 · Status: Accepted
- Context: Reproducibility on Windows, multiple coding agents, $0.
- Decision: uv for env/lock; ruff for lint+format; mypy; pytest; pre-commit; GitHub Actions CI; Ollama (Windows-native) for local LLMs; openFDA for FDA data; HF Hub for weights.
- Alternatives: conda/pip (slower, less reproducible); vLLM (no native Windows); MLflow (optional later).

## ADR-0010: Sentiment kept only as a baseline
- Date: 2026-10-13 · Status: Accepted
- Context: Star-rating sentiment on Drugs.com is saturated in the literature.
- Decision: Majority, TF-IDF+LR and one encoder, reported as a sanity baseline and to show the de-duplication effect; not a headline.

## ADR-0011: Corpus = UCI Drugs.com (full text) + DrugRev (newer reviews), merged
- Date: 2026-10-13 · Status: Accepted
- Context: UCI withdrew the Drugs.com dataset (#462); its official test file is unobtainable from the source. DrugRev (Mendeley, CC BY 4.0, 392K rows, 2008-2023, adds duration of use) is available, but truncates many reviews that also appear in UCI: on 93,517 matched pairs, 34.8% are >10% shorter and 26.5% lost over half their text (`reports/data/build_report.json`; corrected 2026-11-05 from early exploratory figures of ~28% / 19%).
- Decision: Merge both. Where a review exists in both, keep the **UCI full text** and DrugRev's extra fields (duration). Add DrugRev-only reviews (mostly 2018-2023) with a `source` column and a `possibly_truncated` heuristic flag. De-duplicate across sources before splitting; make our own train/val/test (+ drug-held-out) splits. Do not use the Hugging Face mirror of the withdrawn data.
- Alternatives: UCI only (no post-2017 drugs, no duration); DrugRev only (truncation hurts ADE recall); HF mirror for the official test file (relies on a mirror of withdrawn data).
- Consequences: No "official" test split, so results are not directly comparable with papers using the UCI test file (state this). Truncation lowers recall for DrugRev-only reviews; report metrics by source and flag in signal analyses.

## ADR-0012: Flag every DrugRev-only review as possibly truncated (no row-level heuristic)
- Date: 2026-10-13 · Status: Accepted
- Context: DrugRev cuts reviews at sentence boundaries (keeps the first N sentences), so truncated text looks complete. On 93,517 matched pairs the best simple heuristic (no terminal punctuation) had precision 0.46 and recall 0.18.
- Decision: `possibly_truncated = True` for all DrugRev-only rows; `False` for `uci`/`both` (UCI full text). Gold set and teacher-evaluation samples use only full-text rows. Report extraction metrics by source.
- Alternatives: punctuation heuristic (misses 82% of truncations, false sense of safety); dropping DrugRev-only rows (loses 2018-2023 data and newer drugs).
- Consequences: ~152K reviews carry the flag; signal analyses must treat DrugRev-only mention rates as lower bounds.

## ADR-0013: Splits: brand/generic drug groups held out whole; rest stratified 80/10/10
- Date: 2026-10-13 · Status: Accepted
- Context: The official UCI test file is unavailable (ADR-0011), so we make our own splits. The same review is often listed under brand and generic names (Zoloft / Sertraline), so a naive "hold out drug X" split leaks X in under another name. We also want to test generalisation to unseen drugs.
- Decision: (1) Build drug groups with union-find over names that co-occur on a review (3,613 names → 1,592 groups). (2) Randomly hold out whole groups until ~10% of reviews (`drug_holdout`), excluding groups larger than 1% of reviews so one contraceptive cannot dominate it. (3) Split the rest 80/10/10 into train/val/test, stratified by (sentiment bucket, source). Seeded; leakage checks run on every build and abort on failure.
- Alternatives: random split only (no unseen-drug test); time-based split (confounded by DrugRev covering only post-2017 additions); holding out by `drug` string (leaks via aliases).
- Consequences: Results on `test` = in-distribution; on `drug_holdout` = unseen drugs. Both reported. Not comparable to papers using the official UCI test split.

## ADR-0014: Repair mid-word-truncated condition names from the UCI scrape
- Date: 2026-10-13 · Status: Accepted
- Context: The EDA showed "Bipolar Disorde" and "Bipolar Disorder" as two top-15 conditions. The UCI scrape cut 67 condition names mid-word ("Cance", "Ulce", "Tum", "Pain/Feve"), splitting one condition into two and distorting per-condition statistics.
- Decision: Map a name to its completed form only if it occurs in UCI but not DrugRev, stops mid-word (next character of a longer name is a letter), has exactly one completed-word candidate, and that completed name exists. All 67 mappings were reviewed by hand; the count and examples are in `build_report.json`.
- Alternatives: no repair (split conditions); generic prefix matching over all names (tried first: wrongly mapped "Acne" → "Acnex" and "Asthma" → "Asthmanefrin", drug names that leak into DrugRev's condition field); a hand-written list (does not generalise to re-scrapes).
- Consequences: Conditions are comparable across sources. DrugRev's condition field still contains some drug names; to be handled when conditions matter (Phase 4).

## ADR-0015: Sentiment baseline protocol
- Date: 2026-10-13 · Status: Accepted
- Context: Phase 1 needs sanity baselines (ADR-0010) that are honest and cheap, and a measured answer to "how much did duplicate leakage inflate the legacy score?".
- Decision: 3-class ordinal task from stars (neg 1-4 / neu 5-6 / pos 7-10). Metrics: macro-F1 (primary), accuracy, quadratic-weighted kappa. Models: majority class; TF-IDF (1-2 grams) + logistic regression with `class_weight=balanced`, C chosen on `val`; BioClinical ModernBERT fine-tuned for 1 epoch, 3 seeds, best checkpoint by `val` macro-F1. `test` and `drug_holdout` are scored once. Leakage demo: legacy setup (raw UCI, random 80/20) vs the same setup after de-duplication.
- Alternatives: 10-class or 5-class ratings (noisier, mostly a measure of rating noise); more encoder epochs (2 epochs ≈ 2x GPU time for a baseline that is not the project's headline).
- Consequences: Numbers are not comparable with papers using the official UCI test split (unavailable, ADR-0011). TF-IDF is deterministic → single run; encoder → mean ± std over seeds.

## ADR-0016: Annotation schema v1.0 (ADEs with attributes, discontinuation, stop reasons, effectiveness)
- Date: 2026-10-13 · Status: Accepted (owner approved the guidelines 2026-10-13)
- Context: The gold set, the LLM teacher and the evaluation must share one label definition, small enough for one person to annotate 300 reviews in 6-10 h, yet rich enough for FAERS comparison and the "why patients stop" analysis.
- Decision: Per review: ADE spans (verbatim text; attributes severity mild/moderate/severe/not_stated, withdrawal, beneficial), discontinued (yes/planned/no/not_stated), multi-label stop reasons (adverse_event, lack_of_efficacy, cost_access, convenience, course_completed, pregnancy_related, clinician_decision, other, not_stated), effectiveness (effective/partial/not_effective/not_stated). Encoded once as Pydantic models (`labeling/schema.py`); spans are given as text and aligned to offsets (case-insensitive, word-boundary, reading order). Guideline examples are unit tests.
- Alternatives: PsyTAR's full scheme (ADR/WD/SSI/DI/EF/INF plus symptom categories; too heavy for one annotator); CADEC's five entity types (Drug/Disease/Symptom/Finding need more time and are not needed for our questions); free-text reasons (not countable).
- Consequences: Withdrawal effects are ADEs with a flag rather than a separate entity; welcome effects (e.g. amenorrhoea on contraceptives) are kept with `beneficial=true` so FAERS-style counts include them. Reason taxonomy is close to the 2026 Estonian EHR study, which supports comparison.

## ADR-0017: Gold-set protocol: sample, tool, and blind test annotation
- Date: 2026-10-13 · Status: Superseded by ADR-0018 (sample, pre-annotations and Label Studio setup kept, parked)
- Context: The gold set evaluates the LLM teacher (Phase 2) and the encoder student (Phase 3). LLM pre-annotation saves time but anchors the annotator toward the LLM's answers, which would inflate the teacher's test score.
- Decision:
  - Sample: 100 **dev** reviews from the `val` split and 200 **test** reviews from the `test` split (never from `train`, which the student trains on); full-text only; sentiment buckets oversampled to 40/20/40 neg/neu/pos (ADEs are rarer in positive reviews); at most 2 per drug group; drawn once with a fixed seed and committed as IDs only (`data/annotations/gold_sample.csv`).
  - Pre-annotation: **dev only**, by a local LLM (`qwen3.5:9b-q4_K_M` via Ollama structured output). **Test is annotated blind.**
  - Tool: Label Studio 1.23 (Apache-2.0), run locally from an isolated venv in `tools/label-studio`, data in `.cache/label-studio`. Interface generated from the schema enums and validated with the Label Studio SDK.
- Alternatives: all 300 pre-filled (~2-3 h faster, biased test); pre-filling test with a non-LLM model such as GLiNER-BioMed (less bias, more setup); Argilla (needs a search backend); a custom Streamlit tool (no native span selection).
- Consequences: Owner time ~8-11 h. Sample metrics reflect the 40/20/40 mix, not the population (stated in reports). Dev may be used freely for prompt design; test is touched once per final model.

## ADR-0018: Evaluate on published expert-annotated corpora instead of an owner-annotated gold set
- Date: 2026-10-15 · Status: Accepted (owner: no time for manual annotation)
- Context: ADR-0004/0017 required ~8-11 h of owner annotation. The owner cannot provide this time. Letting an LLM (or the agent) label the gold set would make the evaluation circular and would misrepresent "human gold" (AGENTS.md §7.5).
- Decision: Use independent, expert-annotated public corpora as gold, each split once into dev (tuning) and test (reported once):
  - **CADEC v2** (CSIRO; 1,250 AskaPatient posts; 6,318 expert ADR spans, 1,066 discontinuous; 5,947 with MedDRA codes): ADE span extraction (strict + relaxed F1) and, in Phase 4, MedDRA normalisation. Split 25/75 dev/test stratified by drug (313/937 posts, 1,484/4,834 ADEs; seed 11, `data/annotations/external/cadec_split.csv`).
  - **PsyTAR** (891 AskaPatient reviews of 4 psychiatric drugs; CC BY 4.0): ADEs, withdrawal symptoms, severity qualifiers, effectiveness/ineffectiveness sentences. Owner downloads the xlsx once in a browser (the source is bot-protected; no scripted download).
- Not covered by any obtainable expert corpus: discontinuation and stop reasons (the MedHelp DDE study releases only scraper scripts, no licence; scraping MedHelp is not acceptable), the `beneficial` flag. These are reported as **not validated against human labels**; only reliability measures (agreement between two different local LLMs) are reported for them.
- Alternatives: owner gold set (no time); smaller owner gold set of 50-60 reviews (still manual); LLM-labelled "gold" (circular, rejected); scraping MedHelp for the DDE labels (terms of use, unlicensed code, rejected).
- Consequences: Evaluation is **out-of-domain** (AskaPatient, not Drugs.com): this is reported as external validation, a gap highlighted by the 2025 systematic review. Corpora use their own annotation conventions (e.g. CADEC span boundaries, "Symptom" vs "ADR"), so scores reflect agreement with those conventions; dev splits are used to adapt prompts, test splits are used once. CADEC is 80% Lipitor: results are also reported per drug. CADEC licence is non-commercial, attribution, no redistribution: raw files stay in `data/raw/` (git-ignored); only IDs/splits are committed. The 300-review Drugs.com sample, LLM pre-annotations and Label Studio setup are kept for an optional later in-domain spot check.

## ADR-0019: Prompt v2 / guideline v1.1 and the choice of LLM teacher
- Date: 2026-10-16 · Status: Accepted (owner approved guideline v1.1)
- Context: On CADEC dev (313 posts, 1,484 expert ADEs) all prompt-v1 candidates had high precision (~0.93) but low recall (~0.64-0.65). Error analysis of qwen3.5:9b: 410 missed ADEs (repeated mentions, short words like "pain", long lists), 423 boundary-only matches (CADEC spans keep intensity/location words, v1.0 guideline removed intensity), 61 false positives, 3.5% failures from paraphrased spans ("shoulder pain" for "pain in my shoulder").
- Decision:
  - **Prompt v2 / guideline v1.1:** spans keep the reviewer's own words (intensity + location), never paraphrase, label every mention; severity is still set separately. Paired bootstrap on dev (`reports/teacher/cadec_dev/comparisons.json`): relaxed F1 +0.031 [+0.015, +0.050] for gemma4:e4b and +0.033 [+0.015, +0.052] for qwen3.5:9b.
  - **Teacher: `gemma4:e4b-it-q4_K_M` + v2.** Dev relaxed F1 0.792 [0.765, 0.817] vs qwen3.5:9b 0.800 [0.775, 0.825]; paired difference +0.009 [-0.008, +0.025] (not significant). Gemma is ~3.5x faster (0.81 vs 2.87 s/review), has the fewest failures (1.6%) and the highest precision.
- Alternatives: qwen3.5:9b (no significant accuracy gain, 3.5x slower); qwen3.5:4b (lowest v1 F1); a larger model with CPU offload (too slow for 10K reviews); keeping v1.0 spans (significantly lower recall).
- Consequences: Schema version 1.1 (fields unchanged). All selection used CADEC dev only; CADEC test is scored once with the chosen teacher. The 100 Drugs.com pre-annotations (schema 1.0) remain as they were.

## ADR-0020: Silver-label sample for the student
- Date: 2026-10-16 · Status: Accepted
- Context: The encoder student (Phase 3) learns from teacher labels. ~10K reviews fit the time budget (~1 s/review with the chosen teacher).
- Decision: 10,000 reviews from the **train** split only (val/test/drug_holdout stay unseen), stratified 40/20/40 neg/neu/pos (ADEs and discontinuation concentrate in neg/neu), at most 60 per drug group, any source (DrugRev-only truncated texts allowed: labels are consistent with the text the student sees). IDs drawn once (seed 23) and committed (`data/annotations/silver_sample.csv`); labels with provenance (model, prompt version, schema version, git SHA) in `data/processed/silver/silver.jsonl`. Non-verbatim spans are dropped and recorded rather than failing the review.
- Consequences: The student sees a sentiment mix unlike the population; Phase 3 reports metrics on the population-distributed splits.

## ADR-0021: Encoder student design and the zero-shot baseline
- Date: 2026-10-16 · Status: Accepted
- Context: Phase 3 must show that a small encoder trained only on teacher labels can replace the LLM for extraction at scale, and that it beats an off-the-shelf zero-shot model.
- Decision:
  - Student: BioClinical ModernBERT-base, token classification (O / B-ADE / I-ADE), labels from the 9,956 silver reviews converted with tokenizer offsets (99.76% exact span round-trip). 10% of silver held out **by drug group** selects the checkpoint (token F1); 3 epochs, lr 5e-5, batch 16, max_length 256 (eval 1024); 3 seeds. Evaluated on CADEC dev and test with the teacher's span metrics.
  - Baseline: GLiNER-BioMed large (Apache-2.0), zero-shot. It needs transformers<5.17, so it runs in an isolated venv (`tools/gliner`) via a standalone script that saves all spans >= 0.1; label set and threshold chosen on CADEC dev, applied once to test.
- Results (CADEC test, relaxed F1): teacher 0.806 [0.791, 0.821]; **student 0.795 ± 0.003** at ~62 posts/s (~50x the teacher); GLiNER-BioMed 0.766 [0.752, 0.780] (recall 0.760, precision 0.772). The student matches its teacher within the CI and exceeds the zero-shot baseline; on dev the student (0.798) slightly exceeds its teacher (0.792), consistent with Vedula et al. 2025.
- Alternatives: fine-tuning a <=2B LLM (ADR-0005: slower, no accuracy evidence); GLiNER as the student (lower F1, label-prompt sensitive); training on CADEC directly (would leak the test corpus and is non-commercial data).
- Consequences: Review-level outputs (discontinuation, reasons, effectiveness) are not yet in the student; they will be added as sequence-classification heads or kept from the teacher where the teacher has run. GLiNER throughput was not measured (different environment).

## ADR-0022: Review-level student and full-corpus inference
- Date: 2026-10-17 · Status: Accepted
- Context: Phase 4 needs side-effect mentions and stop reasons for every review; the LLM teacher is too slow for 264K reviews (~1 review/s) and the span student has no review-level outputs.
- Decision:
  - One BioClinical ModernBERT sequence classifier with 17 sigmoid outputs (4 discontinued + 4 effectiveness + 9 stop reasons, multi-label BCE) trained on the silver labels; decoding takes the argmax per single-choice group and reasons >= 0.5 only when stopped/planned (at least one). No expert gold exists for these fields (ADR-0018), so the reported metric is agreement with the teacher on held-out drug groups, next to a majority baseline: stopped-or-planned F1 0.816 ± 0.033, effectiveness macro-F1 0.765 ± 0.003, stop-reason micro-F1 0.741 ± 0.030 (3 seeds; `reports/student/reviews_summary.json`).
  - Full-corpus run: models chosen by rule (span seed with best CADEC dev F1 = 13; review seed with best held-out discontinued macro-F1 = 2026), chunked resumable inference with chunk-ID verification; smoke runs isolated. Outputs `data/processed/student/mentions.parquet` (523,161 mentions) and `review_labels.parquet` (263,862 reviews); summary in `reports/student/corpus_summary.json`.
- Alternatives: three separate classifiers (3x inference cost); a custom multi-task model sharing one encoder with the span tagger (one pass, but more custom code and no measured benefit yet); running the teacher on everything (~70 GPU-hours).
- Consequences: Generic phrases such as "horrible side effects" appear in 0.19% of mentions (973); they are filtered in Phase 4 because they map to no MedDRA term. Review-level labels are teacher-agreement-validated only.

## ADR-0023: Duplicate detection on letters and digits only (fixes missed cross-source duplicates)
- Date: 2026-12-06 · Status: Accepted (amends ADR-0011 and ADR-0013; their figures are pre-fix)
- Context: While starting Phase 4 we found the same review twice in the mentions table (UCI "helped me, but" vs DrugRev "helped me but"). DrugRev drops some punctuation that the UCI scrape keeps, and our duplicate keys kept punctuation (lower-case + whitespace only). Measured on the old table: 13,204 UCI/DrugRev pairs shared date, rating and the first 40 letters/digits but had not been matched, and ~2,050 test reviews had a copy in train. That inflated the corpus count (263,862) and the in-distribution test scores of the Phase 1 baselines. Signal counts (Phase 4) would have double-counted these patients.
- Decision:
  - Duplicate keys (within-source de-dup and the cross-source prefix) use `match_key`: lower-case letters and digits only. `review_id` still hashes the whitespace-only normalisation, so IDs of unaffected reviews do not change.
  - A UCI review absorbs every DrugRev review that matches it (many-to-one); truncation statistics still use one-to-one pairs.
  - The build report records `residual_near_duplicates` (same date + rating + first 40 letters/digits after de-dup) as an audit: 1,863 rows in 900 groups remain, mostly the same DrugRev review scraped with different truncation; they are not merged because a shared opening on the same day is not proof.
  - Rebuilt the review table and splits; re-ran the Phase 1 baselines and filtered the full-corpus outputs to the surviving reviews (no retraining of the student: its evaluation is on CADEC, which this does not touch).
- Results: 263,862 → 249,449 reviews (-14,413, -5.5%); cross-source matches 93,517 → 106,854; splits 179,507 / 22,438 / 22,438 / 25,066 (drug_holdout); test reviews with a near-copy in train ~2,050 → 121 (0.5%). TF-IDF+LR test macro-F1 0.634 → 0.612 (the old figure was inflated by the leak); drug_holdout 0.594 → 0.606. BioClinical ModernBERT (3 seeds) test 0.646 ± 0.002 → 0.643 ± 0.003, drug_holdout 0.613 ± 0.002 → 0.623 ± 0.002. Full corpus: 523,161 → 498,197 mentions; reviews with an ADE 169,209 → 160,563 (`reports/student/corpus_summary.json`). The UCI-only leakage demo (0.727 vs 0.631) and all CADEC results are unchanged.
- Alternatives: fuzzy matching (edit distance) on full text: slower and needs a threshold we cannot validate; merging residual near-duplicates too: risks merging different patients who opened the same way on the same day.
- Consequences: Every corpus-level count from before 2026-12-06 is superseded (README, STATUS, CHANGELOG updated). The 10,000 silver reviews were sampled from the pre-fix train split; 517 of them are now absorbed duplicates of other reviews. They remain valid training text for the student, whose scores come from CADEC; this is recorded rather than re-labelled (1.6 GPU-hours for no change in what is measured).

## ADR-0024: MedDRA PT vocabulary from FAERS, and scoring normalisation without the licensed dictionary
- Date: 2026-12-06 · Status: Accepted (implements option (c) chosen by the owner: score against CADEC now, add a licensed MedDRA check later)
- Context: Mentions must be mapped to MedDRA Preferred Terms (ADR-0007) to compare with FAERS. The MedDRA dictionary is licensed (free for academics via MSSO, but needs an application). CADEC gives each ADR mention an expert MedDRA *code*, but we predict PT *names* and cannot translate codes to names without the dictionary. CADEC's `AnnotatorNotes` (the planned fallback) turned out to be 575 free-text comments, mostly not concept names, so they cannot serve as answer keys.
- Decision:
  - **Vocabulary:** PT names as they appear in FAERS (public domain, via openFDA): the union of the global top list and the top list inside each of the 200 most-reported pharmacologic classes (EPC) = 6,328 PTs (`reports/normalization/vocab.json`). openFDA returns at most 999 terms per count query without an API key (1,000 needs one; checked 2026-12-06).
  - **Linker:** exact PT-name match, else SapBERT (`cambridgeltl/SapBERT-from-PubMedBERT-fulltext`) nearest neighbour over the vocabulary.
  - **Metric:** compare the grouping we induce with the experts' grouping: B-cubed precision ("mentions we gave one PT share an expert code") and recall ("mentions the experts coded alike get one PT"), on CADEC mentions with exactly one code, with a 95% bootstrap CI over documents. Choices are tuned on CADEC dev; test is reported once per method.
  - **Baselines:** `string` (identical lower-cased text = same concept) and `exact` (exact PT name, else string).
- Results (B-cubed F1; `reports/normalization/cadec_{dev,test}.json`): test 4,358 mentions / 592 codes: string 0.519 [0.505, 0.533]; SapBERT 0.633 [0.623, 0.643] (P 0.636, R 0.631). Dev 1,351 / 330: string 0.604, SapBERT 0.689. A frequency prior (favour PTs found in more FAERS lists) did not help on dev (best weight 0, F1 falls as the weight grows) and is kept off. Remaining dev errors are mostly misspellings and lay language ("diarhea" -> DACTYLITIS, "insommnia" -> CATATONIA). **LLM rewrite** (`normalization.rewrite`): for mentions that are not an exact PT name and whose SapBERT score is below a threshold, the Phase 2 teacher (gemma4:e4b) rewrites the mention into a standard term (invented few-shot examples, no CADEC text), which is linked again; the LLM never sees candidate PTs. Threshold chosen on dev = 0.75 (grid 0.6-1.0; gains on dev are small and noisy: 0.689 -> 0.702). Test, scored once: **0.671 [0.661, 0.680]** (P 0.610, R 0.744) vs SapBERT alone 0.633 [0.623, 0.643]; ~24% of mentions are rewritten. Recall rises, precision drops slightly (rewrites merge more mentions into common PTs).
- Alternatives: apply for the MedDRA licence first (blocks progress for weeks; still planned as an extra check); score against CADEC's SNOMED CT names (a different terminology, so name matching would measure SNOMED/MedDRA wording differences rather than our errors); hand-check 100-200 mentions (owner has no time; an agent must not create the gold set, AGENTS.md §7.5).
- Consequences: The metric says whether we group mentions like the experts, not whether each PT name is right: a system that consistently maps all "drowsy" mentions to a wrong PT is not penalised. CADEC codes are partly Lowest Level Terms, so two LLTs under one PT count against our precision: precision is a lower bound. Both caveats go into the write-up. A licensed spot check (owner option (a)) can later measure accuracy directly.

## ADR-0025: Per-drug signals use RxNorm active ingredients (via RxNav), not split drug groups
- Date: 2026-12-07 · Status: Accepted
- Context: Signals are per drug, and FAERS is queried per drug, so each review needs one well-defined drug. The drug groups used for splits (ADR-0013) are built from names that co-occur on a review; co-listing chains unrelated drugs (Zoloft with Ativan, Ambien with Lunesta and amitriptyline). That is conservative for leakage-free splits but wrong for attribution.
- Decision: Resolve every drug name with NLM RxNav (free, public, no key; only drug names are sent; responses cached under `data/raw/rxnav/`): name -> RxNorm concept (normalised match; DrugRev's " for <condition>" suffix stripped as a fallback) -> active ingredients. An ingredient concept is its own answer; for brands and packs the related single ingredients are used and joined for combinations ("ethinyl estradiol / norgestimate"). A review gets an ingredient only when all its resolved names agree.
- Results (`reports/signals/drugs.json`): 3,058 of 4,343 names resolved (1,519 ingredient sets); 244,904 of 249,449 reviews (98.2%) get exactly one ingredient, 4,173 none, 372 conflicting (mostly salt forms such as dabigatran vs dabigatran etexilate), which are left out of per-drug signals.
- Alternatives: split drug groups (chain unrelated drugs); openFDA label lookups (needs the daily quota we need for FAERS); first resolution attempt using RxNorm multi-ingredient concepts (rejected: for an ingredient RxNav lists every combination containing it, so "Alprazolam" became alprazolam / sulpiride; caught by the 59,750 conflicting reviews it produced, fixed before use).
- Consequences: Signals are per active ingredient across brands and formulations (e.g. all levonorgestrel products together: Mirena and emergency contraception). Products with different routes or doses of one ingredient are pooled; state this as a limitation. Unresolved names are mostly regional brands and OTC products with marketing names.

## ADR-0026: Disproportionality from reviews and from FAERS, plus a label check
- Date: 2026-12-07 · Status: Accepted
- Context: Phase 4 must turn mentions into per-drug signals and compare them with FAERS and drug labels, honestly and with standard statistics.
- Decision:
  - **Units and drugs.** Reviews: one unit per review resolved to a single RxNorm ingredient (ADR-0025); event = the review mentions the PT (generic phrases such as "side effects" dropped). FAERS (openFDA): one unit per report; a drug is matched on FAERS's coded active substance (`activesubstancename`), keeping only values that are exactly the ingredient set (salts allowed, combinations separated by a backslash). openFDA's `generic_name` was tried first and dropped: it missed semaglutide ("ORAL SEMAGLUTIDE"), tirzepatide and others, and covered fewer reports (semaglutide 78,023 vs 111,228). Combination values contain a backslash, which must be escaped inside an openFDA phrase; before that fix every combination product silently matched nothing (44 are found after it). Coverage: 362 of 370 ingredients found (`reports/signals/faers.json`); the 8 misses are RxNorm names without a FAERS equivalent (e.g. "thyroid (usp)", "sennosides, usp", the shingles vaccine antigen).
  - **Statistics.** PRR and ROR with 95% CIs (log-normal), Yates chi-squared, Haldane 0.5 correction only for rows with a zero cell. Signal = Evans et al. 2001 (a >= 3, PRR >= 2, chi2 >= 4); ROR lower bound > 1 is reported alongside. Ingredients with >= 100 resolved reviews (370).
  - **FAERS cells.** a = reports with the ingredient and the PT (from the ingredient's top-1,000 PT list), n_drug = reports with the ingredient, n_event = reports with the PT, N = all reports. openFDA cannot filter by "suspect drug" on the same drug entry, so all listed drugs count (co-medications included); PTs outside a drug's top 1,000 have no FAERS row.
  - **Label.** Latest openFDA label for the ingredient; adverse-reactions, warnings, precautions and boxed-warning text; whole-word match of the PT with British -> American spelling variants. Word-order variants ("OEDEMA PERIPHERAL" vs "peripheral edema") and synonyms are missed, so "not on label" overstates novelty: these rows are leads to read, not findings.
  - **Case study** pre-specified in `configs/signals.yaml` before any signal was computed: zolpidem, amnesia and complex sleep behaviours (FDA 2019 boxed warning) vs common-effect controls.
- Alternatives: FAERS quarterly ASCII files with primary-suspect drug role (more precise, but ~1 GB/quarter and weeks of cleaning; possible later); Bayesian shrinkage (EBGM/IC) instead of PRR/ROR (better for small counts, harder to explain; PRR/ROR are the standard first screen); comparing raw mention rates without a reference group (confounded by how often each drug's reviewers write about side effects at all).
- Results (`reports/signals/summary.json`): 10,171 review signals among 98,305 drug-PT pairs; 4,303 are also FAERS signals and 6,481 have the PT in the drug's FAERS top list. Zolpidem case study: amnesia (review PRR 47.9, FAERS 3.8), somnambulism (27.0 / 26.6), hallucination (8.2 / 2.7) and memory impairment (5.2 / 2.2) are signals in both sources; the controls headache and dizziness are not. Rarer complex-sleep-behaviour PTs (sleep-related eating, parasomnia) have 1 review mention each, too few for a review signal.
- Known weaknesses seen in the top signals: linking ignores context, so "cramps" maps to MUSCLE CRAMP even in contraceptive reviews where it usually means menstrual cramps (levonorgestrel's largest review signal); the label check misses synonyms ("weight gain" vs WEIGHT INCREASED).
- Consequences: Review signals compare drugs within a self-selected review population (indication and reviewer behaviour are confounders); FAERS signals inherit reporting biases (stimulated reporting, co-medication). Neither is causal. The write-up must say so, and the app must show the quotes behind every number.

## ADR-0027: Discontinuation-reason profiles per drug and per drug class
- Date: 2026-12-07 · Status: Accepted
- Context: The last Phase 4 item: why do reviewers stop each drug and each drug class, and which side effects appear in reviews that stopped because of one?
- Decision:
  - Inputs: review-level student labels (ADR-0022), one ingredient per review (ADR-0025), linked PTs (ADR-0024); ingredients with >= 100 reviews (same 370 as the signal tables).
  - Per group: share of reviews that stopped or planned to stop, and share stopped because of an adverse event, each with a Wilson 95% interval; each reason's share of stops (multi-label, so shares can sum past 1); top PTs in adverse-event stops (one count per review).
  - Classes: FDA Established Pharmacologic Class from NLM RxClass (FDA SPL source, free, cached). A combination gets "class + class" only if every part has a class. The latest openFDA label was tried first: most generic labels have no class field (159 of 370 classified vs 315 with RxClass). Classes need >= 2 ingredients.
  - Rankings sort by the lower 95% bound (so a 150-review drug cannot top a list by chance) and reason-share rankings need >= 50 stopped reviews.
- Results (`reports/signals/stop_profiles.json`): 49,925 of 221,552 reviews stopped or planned to; reasons among them: adverse event 88.3%, other 5.0%, lack of efficacy 4.5%, cost/access 1.6%. Hormonal contraceptives have the highest adverse-event stop rates (~38-40% of reviews; mood swings, weight gain). Sanity checks with known pharmacology: ACE inhibitors -> cough, SGLT2 inhibitors -> genital candida infection, statins -> muscle complaints top their adverse-event stops. Lack of efficacy is the largest share for CGRP antagonists (26% of stops).
- Alternatives: ATC classes (WHO; licence terms for redistribution unclear) or VA classes (coarser); raw rates without intervals (small drugs dominate the extremes).
- Consequences: Labels are model predictions validated only against the LLM teacher (no human gold for discontinuation, ADR-0018); people who quit may be more likely to write a review, so rates describe reviewers, not patients. 55 ingredients have no FDA class (e.g. gabapentin, mirtazapine, buspirone) and are absent from class tables. "Lack of efficacy" is under-counted as a stop reason: of 22,276 reviews labelled not effective, 47.5% do not say whether the patient stopped.

## ADR-0028: Evidence explorer: Rust API + Next.js static UI, one Docker image, precomputed bundle
- Date: 2026-12-07 · Status: Accepted (owner chose the stack and the hosting)
- Context: Phase 5 needs a public demo that a stranger understands in a minute and that reproduces the numbers. PLAN.md suggested Streamlit/Gradio. The owner asked for a Rust backend and a Next.js frontend, hosted for free; one Docker image on Hugging Face Spaces was chosen over Vercel + a separate API host.
- Decision:
  - **Precompute everything in Python** (`medsignal.app.export`, `configs/app.yaml`) into a JSON bundle under `data/processed/app/`: an index of the 370 drugs (>= 100 reviews), one file per drug, the classes, and `meta.json` (headline numbers and evaluation results read from `reports/`). The server does no modelling, so every number on screen traces to a saved table or report (AGENTS.md section 7).
  - Per drug: every MedDRA term mentioned in >= 3 reviews (24,689 rows), with review PRR and FAERS PRR and their 95% intervals, the label check, and up to 3 quotes; the 15 FAERS signals with most reports; the stop-reason profile (ADR-0027).
  - **Quotes**: one per review, most-liked first, cut to the sentence (or ~280 characters) around the linked words, which are highlighted. Only redistributable text is quoted: DrugRev is CC BY 4.0, while the UCI copy is "do not redistribute" (docs/DATA.md). A review present in both sources carries the UCI text, so its snippet is quoted only if the same letters and digits appear in a DrugRev review from the same date. Attribution is on the method page.
  - **Rust server** (`explorer/server`, axum): loads the bundle into memory at start-up, serves `/api/...` (search over ingredient and brand names, drug, classes, meta) and the static UI from the same origin, gzip-compressed.
  - **Next.js UI** (`explorer/web`): static export (`output: "export"`); pages fetch from the API in the browser, and drug and class pages take the slug from the query string (`/drug/?d=zolpidem`) so one exported HTML file serves every drug. The signature view puts patient-review PRR and FAERS PRR side by side on one log axis per side effect, and opening a row shows the review quotes.
  - **Image**: a multi-stage Dockerfile (Node build, Rust build, Debian slim runtime) with the bundle copied in; it listens on port 7860 for Hugging Face Docker Spaces.
- Alternatives: Streamlit/Gradio (fastest to build, but the owner wanted a Rust and Next.js stack); Next.js server rendering on Vercel with a separate Rust host (two deploys, CORS, and cold starts on free tiers); a database such as DuckDB in the server (not needed for 24 MB of read-only data); live model inference in the app (adds a GPU or slow CPU path to a demo whose numbers must match the reports).
- Consequences: the bundle must be rebuilt (`uv run python -m medsignal.app.export`) whenever the pipeline outputs change. The image contains review quotes, so publishing it is publishing those quotes: only CC BY 4.0 text, with attribution. Phone layouts drop the interval chart and keep the counts, label status and quotes. Next.js 16 asks for page prefetch files as `__next.<page>.__PAGE__.txt` while the export writes `__next.<page>/__PAGE__.txt`; the server rewrites the path. Locally, cargo and npm caches live in `.cache/` (AGENTS.md section 10); rustfmt and clippy run in CI and in the Rust Docker image instead of being installed globally.

## ADR-0029: Public demo is a free static Hugging Face Space; the Rust server stays for local and Docker use
- Date: 2026-12-07 · Status: Accepted (owner chose this after the Docker Space was refused)
- Context: Deploying ADR-0028's Docker image as a Hugging Face Space failed with HTTP 402: Docker and Gradio Spaces on the free CPU tier now require a paid PRO plan; only static Spaces are free. The budget is $0.
- Decision:
  - The Next.js app gets a static mode (`NEXT_PUBLIC_STATIC=1`): it reads the bundle files from `/data` instead of `/api`, and search over the 370 drugs runs in the browser with the same ranking as the Rust server (exact name, prefix, word prefix, substring; ties by number of reviews).
  - `medsignal.app.deploy` builds the static site, copies the bundle under `data/`, writes the Space card (`sdk: static`, CC BY 4.0 attribution, disclaimer) and replaces the Space contents in one commit.
  - The Hugging Face static host serves `index.html` only at the site root, so in static mode internal links point at files (`/drug/index.html?d=zolpidem`). Prefetch files are also copied to the names the Next.js client requests.
  - The Rust server and the Dockerfile are unchanged and remain the way to run the explorer locally or on any Docker host.
- Alternatives: Render or Koyeb free Docker hosting (runs the Rust server publicly, but needs a new account; Render sleeps when idle); paying for HF PRO (not $0); no public demo.
- Consequences: the public demo does not execute the Rust code; the README must say that the Space is the static build and the Rust API is in the repository. Next.js prefetch requests for `index.html` routes return 404 on the static host; navigation then falls back to a full page load, which works.

## ADR-0030: Technical report drafted by the agent at the owner's request
- Date: 2026-12-07 · Status: Accepted (owner's instruction: "make you do that")
- Context: PLAN Phase 5 asked for a 4-6 page technical report in the owner's own words. The owner chose not to write it and asked the agent to.
- Decision: The agent drafts `reports/medsignal_report.md` from saved outputs only: every number is copied from a `reports/` file named next to it, and claims were checked against the JSON files and ADRs before publishing (two README wordings were corrected in the process). The report carries an authorship note saying it was drafted by an AI coding agent. The PDF is built reproducibly by `medsignal.app.report_pdf` (Markdown -> HTML -> headless Edge/Chrome print), so no LaTeX or new system packages are needed.
- Alternatives: leave the report unwritten (Phase 5 incomplete); have the agent write it without disclosure (misrepresents authorship, against the spirit of AGENTS.md section 7).
- Consequences: The owner should read the report before using it in interviews and edit anything they would phrase differently; this ADR count (30) matches the README.
