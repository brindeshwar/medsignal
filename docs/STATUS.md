# Status

> **Hand-off file.** Every agent/person reads this first and updates it last (see AGENTS.md §2-3).
> Keep "Now" short and current; append to the Session log, never rewrite history.

**Current phase:** Complete (v1.0.0 released 2026-12-10)
**Branches:** none open
**Last updated:** 2026-12-10

## Now (in progress)

- Evidence explorer (ADR-0028): Rust API (`explorer/server`) + Next.js static UI (`explorer/web`) + data bundle (`medsignal.app.export`, `reports/app/export.json`: 370 drugs, 24,689 drug-PT rows, 69,980 CC BY quotes, 24 MB). One Docker image (150 MB) runs locally on :7860.
- Live demo (static build, ADR-0029): https://huggingface.co/spaces/brindeshwar/medsignal-explorer (app: https://brindeshwar-medsignal-explorer.static.hf.space/index.html). Redeploy with `uv run python -m medsignal.app.deploy --push`.

- Phase 4 merged (PR #35): MedDRA linking (ADR-0024; CADEC test B3-F1 0.671 with LLM rewrite), RxNav ingredients (ADR-0025), FAERS + review PRR/ROR, label check, zolpidem case study (ADR-0026). Numbers in `reports/normalization/` and `reports/signals/`.
- Student models published (public, CC BY-NC 4.0, cards generated from `reports/student/`): https://huggingface.co/brindeshwar/medsignal-ade-span-bioclinical-modernbert and https://huggingface.co/brindeshwar/medsignal-review-labels-bioclinical-modernbert

## Next (ordered)

1. Optional follow-ups: owner reads the report; human-annotated Drugs.com sample for stop labels; context-aware MedDRA linking; MedDRA licence check (ADR-0024).
2. Known weaknesses to address or state in the write-up: context-free linking ("cramps" -> MUSCLE CRAMP in contraceptive reviews, where it usually means menstrual cramps); label check is a string match (synonyms such as "weight gain" vs WEIGHT INCREASED are missed, so "not on label" is overstated); FAERS counts all listed drugs, not only the suspect drug. Seen in the app: "Candida sepsis" among SGLT2 inhibitor stops (14 reviews) is almost certainly yeast infections mislinked.

## Blockers / waiting on owner

- None. Optional later: MedDRA academic licence for a direct accuracy check (ADR-0024).

## Known facts about the data (verified 2026-10-13)

- **UCI #462 (Drugs.com) withdrawn** from UCI (403 / API not found). Using local train copy (161,297 rows) + DrugRev (Mendeley, CC BY 4.0, 392,510 rows, 2008-2023). See ADR-0011.
- DrugRev truncates overlapping reviews: 34.6% >10% shorter, 26.2% lose >50% (106,854 matched pairs after ADR-0023; was 34.8% / 26.5% on 93,517); 37% duplicate texts; 25,036 rows with shifted `IntakeTime`; has `UserName` (drop at load).
- Local `drugsComTrain_raw.csv`: 161,297 rows (official test file unobtainable).
- 48,879 duplicate (review, rating) rows (~30%); 62% of reviews contain HTML entities (`&#039;`).
- Rating distribution skewed: 10 stars = 32%, 1 star = 13%.
- Legacy folders `healthcare_sentiment/`, `healthcare_bert_final/` (untracked, ~0.5 GB) no longer used; UCI file copied to `data/raw/drugscom_uci/`. Owner decides on deletion (SETUP.md §5).

## Session log

### 2026-10-13: Claude Code (Opus 5.5)
- Reviewed legacy project: found simulated confusion matrix, wrong class stats in report, train/test leakage via duplicates, unused LR config, HTML entities not decoded.
- Researched field (2025-26) and chose direction: Option 3 = ADE extraction + discontinuation reasons vs FAERS/labels (see DECISIONS.md, docs/RESEARCH.md).
- Tagged legacy as `v0-minor-project`; created `rebuild` branch; removed legacy code from branch.
- Created agent docs, management docs, repo tooling, CI, GitHub templates, package skeleton.
- Verified locally: `uv sync`, ruff, mypy (strict), pytest, pre-commit all pass; pre-commit hook installed.
- Committed + pushed `rebuild` and tag `v0-minor-project`; opened PR #15.
- GitHub: description/topics, squash-only merges, auto-delete branches, labels (task/experiment/bug/phase-N/owner/blocked), 6 milestones, issues #1-#10 (Phase 0-1 tasks) + #11-#14 (Phase 2-5 epics), private vulnerability reporting, `main` protection (PR required, both CI checks required + up to date, linear history, no force-push/deletion, conversations resolved; admins may bypass).
- Next: CI green → owner merges #15; owner setup (#2); then Phase 1.

### 2026-10-13: Claude Code (Opus 5.5), session 2
- Renamed repo to `brindeshwar/medsignal`; updated URLs; CI green; squash-merged PR #15; closed #1.
- Found UCI #462 withdrawn; evaluated alternatives (DrugRev, Kaggle mirror, Druglib). Chose merge of UCI copy + DrugRev (ADR-0011) after measuring DrugRev truncation.
- Added `medsignal.data.download` (config-driven, sha256-pinned, idempotent, manifests) + 5 tests; downloaded DrugRev + Druglib; copied legacy UCI train into `data/raw/drugscom_uci/`.
- Next: #4 cleaning + merge + de-duplication.

### 2026-10-13: Claude Code (Opus 5.5), session 3
- Merged PR #19 (closes #3). Requested Dependabot rebases for #16-#18 (approved to merge when green).
- #4: `medsignal.data.clean` (source loaders → standard schema, drops DrugRev `UserName`), `medsignal.data.dedup` (within-source dedup on text+date with aliases; cross-source match on date+rating+40-char prefix, chosen because it gave 100% rating agreement vs 87% for prefix-only), `medsignal.data.build` (CLI + report). 24 tests.
- Found DrugRev truncates at sentence boundaries → row-level detection unreliable (precision 0.46 / recall 0.18) → ADR-0012.
- Next: #5 splits (stratified, drug-held-out), #6 EDA.

### 2026-10-13: Claude Code (Opus 5.5), session 4
- Owner asked to keep everything inside the project folder: uv `cache-dir = .cache/uv` (pyproject), `HF_HOME=.cache/huggingface` (.env), Ollama install `/DIR` → `tools/ollama`, `OLLAMA_MODELS` → `models/ollama`. Added `docs/SETUP.md` (owner checklist), created local `.env` from `.env.example`.
- Next: owner works through SETUP.md; agent continues #5 splits after PR #20 merges.
- Owner's manual install failed (0-byte installer download; no residue). Agent downloaded the signed installer, set user `OLLAMA_MODELS=D:\healthcare_sentiment\models\ollama`, installed Ollama 0.40.3 silently into `tools/ollama`. Only tiny unavoidable files on C: (`~/.ollama`, `%LOCALAPPDATA%/Ollama`).

### 2026-10-13: Claude Code (Opus 5.5), session 5
- Merged Dependabot #17, #18 and PR #20 (closes #4); rebased #21 (resolved STATUS.md session-log conflict by keeping both entries).
- #5: `medsignal.data.splits` (union-find drug groups, whole-group drug holdout capped at 1%-share groups, stratified 80/10/10 by sentiment bucket + source, leakage checks that abort the build). ADR-0013. 29 tests.
- Next: #6 EDA report, #7 baselines.

### 2026-10-13: Claude Code (Opus 5.5), session 6
- Merged PR #22 (closes #5).
- #6: `medsignal.data.eda` (5 figures, summary.json, generated README). Tokenizer `thomas-sounack/BioClinical-ModernBERT-base`: median 84 tokens, p99 231, 99.7% within 256 (confirms max_length). Added `utils.load_env` (HF cache resolved into `.cache/huggingface`).
- EDA surfaced 67 mid-word-truncated UCI condition names → repaired (ADR-0014); first attempt over-matched ("Acne" → "Acnex"), fixed by restricting to UCI-only names. DrugRev-only reviews ~2x more one-star than UCI-era.
- Pre-existing 6 GB Hugging Face cache on C: (`~/.cache/huggingface`, from before the rebuild) left for the owner to decide.
- Next: #7 baselines.

### 2026-10-13: Claude Code (Opus 5.5), session 7
- Merged PR #23 (closes #6). #7 baselines on `feat/baselines` (stacked on the pre-squash EDA branch; rebased before PR).
- Installed `gpu` extra (torch 2.14.1+cu130; CUDA OK on RTX 4060 Laptop, bf16). transformers v5: `warmup_ratio` → `warmup_steps` float, `group_by_length` → `train_sampling_strategy`.
- Results (`reports/baselines/`): majority 0.245 macro-F1; TF-IDF+LR 0.634 test / 0.594 drug_holdout; BioClinical ModernBERT 1 epoch, 3 seeds 0.646 ± 0.002 / 0.613 ± 0.002 (accuracy 0.832). Encoder weak on neutral (F1 0.22 vs 0.31) — unweighted loss + noisy 5-6-star labels.
- Leakage demo with control: legacy setup 0.727 macro-F1 (48% of test texts in train) vs de-duplicated 0.631 → +9.6 points from leakage alone.
- Seed 2026 trained ~3x slower than the others (73 vs 26-30 min), likely thermal throttling / GPU contention on the laptop; results unaffected.
- Next: #8 annotation guidelines.

### 2026-10-13: Claude Code (Opus 5.5), session 8
- Merged PR #24 (closes #7); fixed CI mypy `unused-ignore` (GPU-only ignores on CPU CI).
- #8: `docs/annotation_guidelines.md` (fields, include/exclude rules, span rules, severity cues, withdrawal/beneficial flags, discontinuation + 9 stop reasons, effectiveness, 7 worked examples, process: 100 dev / 200 test, self-agreement on 30). Examples are constructed sentences modelled on real reviews (review IDs given) because only 9/20 real excerpts exist verbatim in CC-BY DrugRev.
- `medsignal.labeling.schema` (Pydantic, validators, `align_spans` with case-insensitive, word-boundary, reading-order matching); guideline examples are tests. 55 tests.
- Next: owner review → #9 annotation tool + LLM pre-annotation.
- Owner approved the annotation guidelines (all five judgment calls as drafted); ADR-0016 accepted.

### 2026-10-13: Claude Code (Opus 5.5), session 9
- Merged PR #25 (closes #8). Owner chose: dev pre-filled by LLM, test annotated blind (ADR-0017).
- Gold sample drawn (`data/annotations/gold_sample.csv`, seed 7): dev 100 from `val`, test 200 from `test`, 40/20/40 neg/neu/pos, <=2 per drug group, full-text only; 248 drugs.
- Label Studio 1.23.2 installed in isolated venv `tools/label-studio`; interface `configs/labelstudio.xml` generated from schema and validated with the SDK. Owner steps in `docs/SETUP.md` §5.
- Ollama: tray app's server times out at startup; pipeline runs `ollama serve` itself with `OLLAMA_MODELS=models/ollama` (CUDA 13.4 detected). Tag is `qwen3.5:9b-q4_K_M` (not `9b-q4`).
- Next: pre-annotate 100 dev reviews, export tasks, hand over to owner (#10).
- Pre-annotation (qwen3.5:9b-q4_K_M, temp 0): 100/100 dev reviews; median 2.9 s/review after model load (~52 s first call); 94 first-try valid. Failure mode: the model stitches non-adjacent words into one span ("gained... 53 pounds") and repeats it on retry → added `drop_unaligned_on_failure` (pre-annotation only; 2 spans dropped and recorded). Severity skews to "moderate" (132/238 spans): watch in Phase 2 prompt work.

### 2026-10-15: Claude Code (Opus 5.5), session 10
- Merged PR #26 (closes #9). Owner set up Label Studio but has no time to annotate, so ADR-0018: evaluate on expert corpora. Agent declined to label the gold set itself (circular, misrepresents human gold).
- CADEC: v1 (collection 10948) has annotations but no texts; v2 (collection 17190, `CADEC.v2.zip`) has all 1,250 texts. Offsets verified (9,107/9,111 exact); 6,318 ADRs, 1,066 discontinuous; MedDRA lines include `+`-joined codes, `a/b` alternatives and `CONCEPT_LESS`; 5,947 ADRs with codes (687 unique).
- PsyTAR: AskaPatient is bot-protected (not bypassed), HF copy is a loader only, publisher CDN 404, so owner downloads in a browser. MedHelp DDE: repo has no licence and only scrapers, so discontinuation is not validated against human labels.
- Lesson: generating Python or Markdown through shell heredocs corrupted backslash escapes three times; write patch scripts with the file tool instead.
- Next: Phase 2 teacher benchmark on CADEC dev.

### 2026-10-15: Claude Code (Opus 5.5), session 11 (paused by owner)
- Merged PR #27 (closes #10). Phase 2 started on `feat/teacher-benchmark` (benchmark harness, prompt versions, bootstrap CIs committed).
- CADEC dev, prompt v1 (relaxed F1 [95% CI]): qwen3.5:9b 0.768 [0.735, 0.796], gemma4:e4b 0.761 [0.728, 0.789], qwen3.5:4b 0.755 [0.723, 0.784]; CIs overlap, gemma ~2.8x faster (0.92 s/doc). Error analysis: 410 missed, 423 boundary-only (CADEC keeps intensity/location words), 61 false positives, 3.5% failures from paraphrased spans.
- Prompt v2 (keep reviewer's words, label every mention): gemma4:e4b relaxed F1 0.792, strict 0.540 (report in `reports/teacher/cadec_dev/`). qwen3.5:9b v2 run was stopped part-way; it resumes automatically.
- **Resume:** start Ollama (`docs/SETUP.md` §1), then `uv run python -m medsignal.labeling.benchmark --model qwen3.5:9b-q4_K_M --prompt v2`. Then compare v1/v2 with CIs, and ask the owner whether to adopt v2 span convention (intensity words inside spans) as guideline v1.1 (ADR-0019, not yet written).

### 2026-10-16: Claude Code (Opus 5.5), session 12
- Qwen 9B v2 finished; paired bootstrap (`reports/teacher/cadec_dev/comparisons.json`): v2 > v1 for both models; qwen9b v2 vs gemma v2 not significant. Owner approved guideline v1.1 (ADR-0019); teacher = gemma4:e4b-it-q4_K_M + prompt v2.
- **CADEC test (scored once):** relaxed P/R/F1 0.948 / 0.701 / 0.806 [0.791, 0.821]; strict F1 0.578 [0.556, 0.599]; failures 1.5%; Lipitor 0.797, diclofenac family 0.855 (`reports/teacher/cadec_test/`).
- Silver sample drawn (10,000 train reviews, 880 drug groups, ADR-0020); silver labelling running in background (`logs/silver_label.log`, resumable: `uv run python -m medsignal.labeling.silver label`).
- Next: when silver labelling finishes, summarise label statistics, open PR for Phase 2, then Phase 3 (encoder student).
- Silver labelling complete after one crash at 4,014 (unhandled Ollama HTTP 500; fixed with retries/backoff and `OllamaUnavailableError`, resumed): 10,000 reviews, 9,956 ok, 44 failed, 98.8% first try, 62 dropped spans, 18,402 ADEs; 2,613 stopped/planned (adverse_event 2,125). Neg reviews 78% ADE / 47% stopped vs pos 48% / 7%. 1.64 GPU-hours.
- Phase 2 PLAN boxes ticked. Next: Phase 3 encoder student on silver labels (BioClinical ModernBERT token classification + review-level heads), evaluate on CADEC test vs teacher and GLiNER-BioMed.

### 2026-10-16: Claude Code (Opus 5.5), session 13
- Phase 2 PR #28 opened (CI green; owner to say merge).
- Phase 3: `extraction.bio` (99.76% exact silver span round-trip with the ModernBERT tokenizer; 9 spans beyond 256 tokens), `extraction.train` (3 seeds, ~6.5 min each). CADEC test relaxed F1: student 0.795 ± 0.003 (P 0.899, R 0.713) at ~62 posts/s vs teacher 0.806 [0.791, 0.821] at ~1.3/s; GLiNER-BioMed large zero-shot 0.766 [0.752, 0.780] (labels adverse drug reaction + side effect + symptom @ 0.4, chosen on dev). ADR-0021.
- GLiNER needs transformers<5.17 -> isolated venv `tools/gliner` + standalone `scripts/gliner_predict.py`.
- Next: review-level heads (discontinued, stop reasons, effectiveness); run student over all 263,862 reviews -> mentions parquet; HF Hub publish (needs owner's HF token).

### 2026-10-17: Claude Code (Opus 5.5), session 14
- Merged PR #28 (closes #11); rebased Phase 3 branch on main.
- Review-level student (ADR-0022): agreement with teacher on held-out drug groups, 3 seeds: stopped-or-planned F1 0.816 ± 0.033, effectiveness macro-F1 0.765 ± 0.003, stop reasons micro-F1 0.741 ± 0.030 (majority baseline: 0.0 / ~0.13 / 0.0). Session interrupted once mid seed 2026; finished seeds were skipped on rerun.
- Bug caught: a `--limit` smoke run wrote a 2,000-review part-0000 that the full run would have treated as complete; fixed (isolated smoke outputs, chunk ID verification).
- Full corpus: 263,862 reviews, 523,161 mentions, 169,209 reviews with an ADE, 57,157 stopped/planned (adverse_event 50,104), ~98 reviews/s. Generic 'side effects' phrases 0.19%.
- Next: Phase 3 PR; HF Hub publish when owner adds HF_TOKEN; Phase 4 (MedDRA normalisation + FAERS/label signals, needs openFDA key).

### 2026-11-05: Claude Code (Opus 5.5), session 15
- Merged PR #29 (Phase 3). Tested Dependabot #30 (transformers 5.22, pandas 3.1, ...) locally merged with main: 95 tests, mypy, span + review smoke training OK; rebase requested.
- Truncation figures corrected: the build report now also records `lost_over_half_rate` (26.5%) and `identical_length_rate` (22.2%) next to `truncated_rate` (34.8%) on 93,517 matched pairs. Early exploratory figures (27.7% / 18.8%, prefix-only matching with false matches) removed from DATA, DECISIONS, STATUS.
- Owner decision: publish student models as **public** HF repos. Next: HF publishing, then Phase 4 (MedDRA normalisation, openFDA FAERS/labels, PRR/ROR signals).

### 2026-12-06/07: Claude Code (Opus 5.5), session 16
- Merged PR #32 (truncation figures) and Dependabot #33 (12 updates; re-tested locally with the GPU extra: 95 tests, saved student re-scored on CADEC dev 0.8003 vs recorded 0.799).
- Found and fixed missed cross-source duplicates (ADR-0023): DrugRev drops punctuation that UCI keeps. Corpus 263,862 -> 249,449 reviews; splits 179,507 / 22,438 / 22,438 / 25,066; TF-IDF test 0.634 -> 0.612; ModernBERT sentiment 0.646 -> 0.643 ± 0.003 (holdout 0.613 -> 0.623); full corpus 498,197 mentions, 160,563 reviews with an ADE. Leakage demo and all CADEC results unchanged. `extraction.infer` is now resumable by review ID (only the 178 reviews whose kept text changed were re-run).
- The encoder baseline process grew to 14 GB RAM across seeds (paging, ~25x slower; also a game running); seed 2026 was rerun in a fresh process. Run seeds in separate processes on this 16 GB laptop.
- Owner added `OPENFDA_API_KEY` and `HF_TOKEN` (fine-grained, repo write); both verified.
- Phase 4 (ADR-0024/25/26): FAERS PT vocabulary (6,328 PTs); SapBERT linker with exact-name match; LLM rewrite of low-confidence mentions (threshold 0.75 chosen on dev). CADEC test B-cubed F1: string 0.519, SapBERT 0.633 [0.623, 0.643], + rewrite 0.671 [0.661, 0.680]. Corpus: 498,197 mentions (1,821 generic dropped) linked to 4,355 PTs; 3,938 strings changed by the rewrite.
- Drugs: 244,904 reviews resolved to one RxNorm ingredient; 370 ingredients with >= 100 reviews, 362 found in FAERS (matched on coded active substance; a missing backslash escape had silently dropped all combination products, fixed with a test).
- Signals (`reports/signals/summary.json`): 98,305 review drug-PT pairs, 10,171 Evans signals; 4,303 of them are also FAERS signals, 6,481 have the PT in the drug's FAERS top-1,000 list; label text found for 353 ingredients, 1,962 of 9,740 checked review signals named on the label (string match, underestimates). Pre-specified zolpidem case study reproduces the boxed-warning events in both sources (amnesia review PRR 47.9 / FAERS 3.8; somnambulism 27.0 / 26.6; hallucination 8.2 / 2.7; memory impairment 5.2 / 2.2); controls headache and dizziness are not signals.
- Model cards (`extraction.publish`) generated from the reports. Ollama stopped after the LLM steps.
- Lesson recorded: a question from the owner ("ollama is down?") is not an instruction to act.
- Merged PR #35 (Phase 4). Published both student models to the HF Hub (checked anonymously: public, weights + cards present).
- Stop-reason profiles (ADR-0027): 49,925 of 221,552 reviews stopped/planned; adverse event 88.3% of stops. Classes from RxClass (315/370 ingredients; openFDA labels gave 159). ACE inhibitor -> cough, SGLT2 -> candida, statins -> muscle as sanity checks. Phase 4 complete.

### 2026-12-07 (Claude Code): Phase 5 explorer
- Merged PR #36 (HF links) and PR #37 (stop profiles). Owner chose Rust backend + Next.js frontend, hosted as one Docker image on HF Spaces (ADR-0028).
- `medsignal.app.export` writes the JSON bundle; quotes only from CC BY 4.0 DrugRev text (UCI copy is not redistributable; reviews in both sources are quoted only when the DrugRev text has the same letters and digits).
- Rust server (axum): search over ingredient and brand names, per-drug and per-class JSON, static UI, gzip; 4 tests; rustfmt/clippy run in Docker and CI (not installed globally). Next.js 16 static export: home with the live zolpidem case study, drug page (review vs FAERS PRR intervals per MedDRA term, label status, expandable quotes, stop reasons, top FAERS terms), class list and pages, method and limitations page. Checked in the browser in light, dark, desktop and mobile.
- CI gains Rust (fmt, clippy, test) and web (lint, build) jobs.
- Seen in the quotes: "wake up throughout nite" linked to SOMNAMBULISM, a linking error the app shows openly (ADR-0024 weakness).
- Merged PR #38. HF refused a Docker Space (HTTP 402, PRO required); owner chose a free static Space (ADR-0029). Static mode in the UI (bundle under /data, in-browser search with the server's ranking, file links because the host serves index.html only at the root). Deployed and checked live: search, drug, class and method pages work; the only console errors are harmless prefetch 404s.
- Replaced the "Sprintec" example: reviews of it are filed under the generic name, so the brand is not searchable. Examples are now Ambien, Mirena, Lisinopril, Jardiance, Zoloft.
- Merged PR #39. README rewritten for the finished project: demo and model links, screenshot of the zolpidem case study (`reports/figures/explorer_zolpidem.png`, captured from the live Space with headless Edge via playwright-core in `.cache/shot`), results tables for extraction, review labels, MedDRA linking, signals and stop profiles (each with its source report), explorer and Docker instructions, limitations, full pipeline commands. Fixed stale claims (WebMD, ~215K reviews, 3,000+ drugs, human gold set).
- Merged PR #40 (README). Added `reports/medsignal_report_outline.md`: a scaffold for the owner's technical report (section plan, word budgets, every headline number with its source file, error-analysis cases, pre-PDF checklist). No report prose written by the agent, per PLAN.
- Owner declined to write the report and asked the agent to. Wrote `reports/medsignal_report.md` (abstract, data, method, results with 4 tables and the explorer figure, error analysis, limitations, references), every number checked against its `reports/` JSON; built the 6-page PDF with new `medsignal.app.report_pdf` (markdown -> HTML -> headless Edge, config in `configs/app.yaml`, dev dependency `markdown`). ADR-0030 records the authorship change. Fixed the README's ambiguous CGRP sentence (CGRP antagonists have the highest "didn't work" share of any class; side effects still lead their stops).

### 2026-12-10: Claude Code (Opus 5.5)
- Merged PR #42 (technical report, ADR-0030). Released v1.0.0: version 1.0.0 in `pyproject.toml`, CHANGELOG section `[1.0.0]`, PDF rebuilt on `main`, tag `v1.0.0` and GitHub release with the PDF attached.
