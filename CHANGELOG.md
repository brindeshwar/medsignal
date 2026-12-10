# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) · Versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-10

### Added
- Project rebuilt as **MedSignal** (drug-safety signals from patient reviews); see `docs/DECISIONS.md` ADR-0001/0002.
- Agent and management docs: `AGENTS.md`, `CLAUDE.md`, `docs/PLAN.md`, `docs/STATUS.md`, `docs/DECISIONS.md`, `docs/DATA.md`, `docs/RESEARCH.md`.
- Tooling: uv project (`pyproject.toml`), ruff, mypy, pytest, pre-commit, GitHub Actions CI, Dependabot, issue/PR templates.
- Package skeleton `src/medsignal` with config loading, seeding and git-SHA helpers.

### Added (Phase 5)
- Technical report (`reports/medsignal_report.md`, 6-page PDF built by `medsignal.app.report_pdf` with headless Edge/Chrome); drafted by the agent at the owner's request (ADR-0030).
- README rewritten with final results (each linked to its report), demo link, app screenshot, limitations and the full pipeline.
- Evidence explorer (ADR-0028): data bundle export (`medsignal.app.export`), Rust API server (`explorer/server`), Next.js UI (`explorer/web`) with drug search, review-vs-FAERS signal comparison, label status, review quotes, stop reasons and drug classes; `Dockerfile` for a single image on port 7860.
- Public demo as a free static Hugging Face Space (`medsignal.app.deploy`, ADR-0029): https://huggingface.co/spaces/brindeshwar/medsignal-explorer

### Added (Phase 4)
- MedDRA normalisation (ADR-0024): FAERS PT vocabulary (`normalization.vocab`), SapBERT linker (`normalization.link`), LLM rewrite of low-confidence mentions (`normalization.rewrite`), B-cubed scoring against CADEC expert codes (`normalization.evaluate`; test F1 0.671 [0.661, 0.680] vs 0.519 for string match), corpus-wide linking (`normalization.link_corpus`).
- Signals (ADR-0025/0026): RxNav drug -> ingredient resolution (`signals.drugs`), cached openFDA client, FAERS counts per ingredient (`signals.faers`), PRR/ROR with 95% CIs and the Evans rule (`signals.disproportionality`), review vs FAERS vs label comparison and the pre-specified zolpidem case study (`signals.build`).
- Discontinuation-reason profiles per ingredient and per FDA pharmacologic class with Wilson intervals and the side effects behind adverse-event stops (`signals.stop_profiles`, ADR-0027).
- Model cards for the student models generated from the reports, with optional Hugging Face Hub push (`extraction.publish`).
- Student models on the Hugging Face Hub: `brindeshwar/medsignal-ade-span-bioclinical-modernbert`, `brindeshwar/medsignal-review-labels-bioclinical-modernbert`.

### Added (Phase 1)
- `medsignal.data.download`: config-driven dataset download with pinned SHA-256 checksums and manifests (DrugRev, Druglib; manual-source checks for UCI Drugs.com and WebMD).
- ADR-0011: merged UCI Drugs.com + DrugRev corpus (UCI #462 withdrawn).
- `medsignal.data.build`: cleaning, within-source de-duplication, UCI↔DrugRev matching (prefers UCI full text), stable `review_id`s → `data/interim/reviews.parquet` (249,449 reviews after the ADR-0023 fix; 263,862 before) + build report.
- ADR-0012: all DrugRev-only rows flagged `possibly_truncated` (row-level detection measured as unreliable).
- Review-level student + full-corpus inference (ADR-0022): `extraction.review_heads` (discontinued / effectiveness / stop reasons, one 17-output classifier), `extraction.infer` (rule-based seed choice, resumable by review ID) -> 498,197 mentions in 249,449 reviews (523,161 in 263,862 before the ADR-0023 fix).
- Phase 3 encoder student (ADR-0021): `extraction.bio` (span/BIO conversion), `extraction.train` (BioClinical ModernBERT token classifier, 3 seeds, CADEC eval), `extraction.gliner_score` + `scripts/gliner_predict.py` (zero-shot GLiNER-BioMed in an isolated venv), `extraction.report` (comparison table). CADEC test relaxed F1: student 0.795 ± 0.003, teacher 0.806, GLiNER 0.766.
- Phase 2 LLM teacher: `labeling.benchmark` (CADEC strict/relaxed span F1, bootstrap CIs, paired comparisons), prompt v2 / guideline + schema v1.1 (ADR-0019), teacher gemma4:e4b; CADEC test relaxed F1 0.806. `labeling.silver`: 10K silver labels with provenance (ADR-0020); robust retries for Ollama server errors.
- External expert gold (ADR-0018): CADEC v2 download (checksum-pinned), loader with discontinuous spans and multi-code MedDRA parsing, fixed dev/test split; `evaluation.spans` strict/relaxed span P/R/F1; PsyTAR as manual source.
- Gold-set tooling: `labeling.sample_gold` (100 dev from val / 200 test from test, committed IDs), `labeling.llm` (Ollama structured output, retries on invalid spans), `labeling.preannotate` (resumable; optional lenient span fallback for pre-annotation), `labeling.labelstudio` (interface generated from schema + SDK-validated, task export with predictions, export import). ADR-0017.
- Annotation guidelines and schema v1.0 (`docs/annotation_guidelines.md`, `medsignal.labeling.schema`; span alignment with word boundaries; guideline examples as tests). ADR-0016.
- Sentiment baselines (`medsignal.baselines`: classical, encoder, report) + `medsignal.evaluation.metrics`; `gpu` extra (torch 2.14.1+cu130). ADR-0015.
- `medsignal.data.eda`: generated data report (figures + summary.json + README) incl. token lengths with the student tokenizer (99.7% of reviews fit 256 tokens).
- ADR-0014: repair of 67 mid-word-truncated UCI condition names.
- `medsignal.utils.load_env`: loads `.env`, resolves relative cache paths inside the project.
- `medsignal.data.splits`: brand/generic drug groups (union-find), drug-held-out split + stratified train/val/test, leakage checks → `data/processed/splits.parquet` + report (ADR-0013).

### Changed
- All caches and local tools kept inside the project folder (uv `cache-dir`, `HF_HOME`, Ollama paths); owner checklist in `docs/SETUP.md`.

### Fixed
- Duplicate detection ignored punctuation differences between UCI and DrugRev, leaving ~13K cross-source duplicates and ~2K test reviews with a copy in train. Keys now use letters and digits only (ADR-0023); corpus, splits, Phase 1 baselines and full-corpus outputs regenerated.

### Removed
- Legacy DistilBERT sentiment code, report and figures (preserved at tag `v0-minor-project`). The legacy confusion matrix was simulated, not measured, and is withdrawn.

## [0.0.1] - 2025-09-02
- Legacy minor project (tag `v0-minor-project`).
