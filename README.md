# MedSignal

**What patients say about their medicines, next to what FDA hears.** MedSignal reads 249,449 patient drug reviews,
extracts the side effects and the reasons people stopped, links them to MedDRA terms, and compares them with FDA
adverse event reports (FAERS) and drug labels, keeping the patients' own words behind every number.

[![CI](https://github.com/brindeshwar/medsignal/actions/workflows/ci.yml/badge.svg)](https://github.com/brindeshwar/medsignal/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Rust](https://img.shields.io/badge/server-Rust%20%2F%20axum-orange)
![Next.js](https://img.shields.io/badge/UI-Next.js-black)
![License](https://img.shields.io/badge/code-MIT-green)

**Live demo:** [huggingface.co/spaces/brindeshwar/medsignal-explorer](https://huggingface.co/spaces/brindeshwar/medsignal-explorer)
· **Models:** [ADE span tagger](https://huggingface.co/brindeshwar/medsignal-ade-span-bioclinical-modernbert),
[review labeller](https://huggingface.co/brindeshwar/medsignal-review-labels-bioclinical-modernbert)

> **Not medical advice.** Signals are hypotheses from self-selected reviews and spontaneous reports. Neither shows
> that a drug causes an effect. Do not change or stop a medicine without talking to a clinician.

![The zolpidem case study in the explorer: amnesia, sleepwalking and hallucination are disproportionate in both patient reviews and FAERS, headache and dizziness are not; the amnesia row is open, showing three review quotes with the linked words highlighted](reports/figures/explorer_zolpidem.png)

*The explorer's zolpidem case study. Each row shows how much more often a side effect is reported for this drug
than for other drugs (PRR, 95% interval, log scale), in reviews (teal) and in FAERS (violet). Opening a row shows the
reviews behind it.*

## Why

Drug labels and FDA reports miss part of the patient experience. People describe side effects, and why they quit a
drug, in their own words online. Earlier studies compared reviews with FAERS by hand for single drugs. MedSignal does
it for every drug with at least 100 reviews, measures the extraction and linking models against
expert-annotated data, and shows the evidence so a reader can check it.

## How it works

```
249,449 de-duplicated Drugs.com reviews (2008-2023)
  -> LLM teacher (Gemma 4 E4B, local via Ollama) labels 9,956 reviews: side-effect spans, stopping, reasons
  -> encoder students (BioClinical ModernBERT) learn those labels and label every review, ~50x faster
  -> side-effect phrases linked to MedDRA Preferred Terms (SapBERT + LLM rewrite of weak matches)
  -> per drug: PRR / ROR with 95% CIs in reviews and in FAERS (21M reports), label text check
  -> evidence explorer: per-drug signals, stop reasons, drug classes, review quotes
```

Every design choice and its reasoning is in [`docs/DECISIONS.md`](docs/DECISIONS.md) (30 records). Related work:
[`docs/RESEARCH.md`](docs/RESEARCH.md). Data sources and licences: [`docs/DATA.md`](docs/DATA.md).

## Results

All numbers below are produced by code in this repository; the linked JSON files hold them with the config and git SHA.

### Finding side effects (CADEC expert test set, 937 posts, scored once)

CADEC is a public corpus of patient forum posts annotated by experts, and neither model saw it in training
(ADR-0018). Relaxed F1 counts a predicted span as correct if it overlaps the expert's.

| System | Relaxed P | Relaxed R | **Relaxed F1** | Strict F1 | Posts/s |
|---|---|---|---|---|---|
| LLM teacher, Gemma 4 E4B (local, prompt tuned on CADEC dev) | 0.948 | 0.701 | **0.806** [0.791, 0.821] | 0.578 | 1.3 |
| Encoder student, BioClinical ModernBERT (3 seeds) | 0.899 ± 0.003 | 0.713 ± 0.007 | **0.795 ± 0.003** | 0.555 ± 0.004 | 62 |
| GLiNER-BioMed large, zero-shot | 0.772 | 0.760 | **0.766** [0.752, 0.780] | 0.566 | n/a |

The student, trained only on the teacher's labels of Drugs.com reviews, comes within 0.011 F1 of the teacher at about
50 times the speed on one laptop GPU. Source: [`reports/student/comparison.json`](reports/student/comparison.json).

### Stopping and why (review-level student vs the teacher, 3 seeds, 999-1,026 held-out reviews each)

| Label | Student (mean ± std) | Majority baseline (per seed) |
|---|---|---|
| Discontinued (yes / planned / no / not stated), macro-F1 | 0.675 ± 0.023 | 0.19-0.21 |
| Effectiveness, macro-F1 | 0.765 ± 0.003 | 0.12-0.13 |
| Stop reasons, micro-F1 | 0.741 ± 0.030 | 0 |

No expert gold exists for these labels, so they are measured only against the teacher.
Sources: [`reports/student/reviews_summary.json`](reports/student/reviews_summary.json) and `reports/student/reviews_seed*.json`.

### Linking to MedDRA (CADEC test, 4,358 expert-coded mentions)

| System | B-cubed F1 |
|---|---|
| Exact string match | 0.519 [0.505, 0.533] |
| SapBERT nearest term | 0.633 [0.623, 0.643] |
| SapBERT + LLM rewrite of low-confidence phrases | **0.671** [0.661, 0.680] |

Scored without the licensed MedDRA dictionary, on the 6,328 Preferred Terms that occur in FAERS (ADR-0024).
Source: [`reports/normalization/cadec_test.json`](reports/normalization/cadec_test.json).

### Signals (370 drugs with at least 100 reviews)

- **10,171** drug-side effect pairs are signals in reviews (Evans criteria: at least 3 reviews, PRR of 2 or more,
  chi-squared of 4 or more). **4,303** of them are also signals in FAERS.
- **1,962** of the 9,740 review signals whose drug label could be checked appear in the label text. This is a string
  match, so synonyms are missed and "not on the label" overstates what is new.
- **Pre-specified case study, zolpidem** (terms chosen before any signal was computed; FDA added a boxed warning for
  complex sleep behaviours in 2019):

  | Side effect | PRR in reviews | PRR in FAERS |
  |---|---|---|
  | Amnesia | 47.9 | 3.8 |
  | Somnambulism (sleepwalking) | 27.0 | 26.6 |
  | Hallucination | 8.2 | 2.7 |
  | Memory impairment | 5.2 | 2.2 |
  | Headache (control) | 0.42, not a signal | 1.48, not a signal |
  | Dizziness (control) | 0.47, not a signal | 1.47, not a signal |

Source: [`reports/signals/summary.json`](reports/signals/summary.json).

### Why people stop (ADR-0027)

- **49,925** of 221,552 reviews say the person stopped or planned to stop. Among them, side effects are a reason in
  **88.3%**, "other" in 5.0%, the drug not working in 4.5% and cost or access in 1.6%.
- Hormonal contraceptives (estrogen + progestin) have the highest side-effect stop rate, **38.3%** of reviews, most
  often over mood swings and weight gain.
- Known pharmacology shows up as a sanity check: cough for ACE inhibitors, genital yeast infection for SGLT2
  inhibitors, muscle complaints for statins.
- CGRP receptor antagonists (migraine prevention) have the highest share of stops for "didn't work" of any class, 26%.

Source: [`reports/signals/stop_profiles.json`](reports/signals/stop_profiles.json).

## The explorer

The app is a **Rust (axum) API** and a **Next.js** UI built as a static export (ADR-0028). A Python step
precomputes every number into a 24 MB JSON bundle, so the server does no modelling and every value traces back to a
saved table. Each drug page shows the review-vs-FAERS comparison for every side effect mentioned in at least 3 reviews,
the FDA label status, up to three highlighted quotes per row, the reasons for stopping, and the drug's most-reported
FAERS terms.

The public demo is the same UI in static mode on a free Hugging Face static Space: it reads the bundle files directly
and searches in the browser with the server's ranking, because Docker Spaces now need a paid plan (ADR-0029). To run
the Rust server, use Docker:

```bash
uv run python -m medsignal.app.export            # build the bundle (needs the pipeline outputs)
docker build -t medsignal-explorer .
docker run --rm -p 7860:7860 medsignal-explorer  # http://localhost:7860
```

Quotes are shown only from the DrugRev dataset (CC BY 4.0). The other Drugs.com copy may not be redistributed, so
reviews found only there are never quoted.

## Limitations

- **Reviewers are not patients.** People who had a bad experience, or quit, may be more likely to write. Each drug is
  reviewed by people with different conditions, so comparisons between drugs are confounded.
- **FAERS is not a rate.** Reports count every drug listed, not only the suspected one, and reporting rises after
  news coverage and warnings.
- **Model errors reach the tables.** Linking is context-free: "cramps" in contraceptive reviews (usually menstrual)
  becomes MUSCLE CRAMP, and some SGLT2 yeast infections become CANDIDA SEPSIS. The app shows the linked words so these
  can be spotted.
- **No human gold set for this corpus.** The planned owner-annotated Drugs.com set was replaced by public expert
  corpora (ADR-0018). CADEC is mostly statin and diclofenac posts, so its scores describe those drugs best. Stop
  labels are checked only against the teacher.
- **Not causal.** A signal is a reason to look closer, nothing more.

## Reproduce

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12. GPU stages need an NVIDIA GPU (built on an 8 GB RTX 4060
Laptop) and [Ollama](https://ollama.com); the explorer needs Node.js 24 and Rust or Docker. Accounts, keys and
project-local install paths: [`docs/SETUP.md`](docs/SETUP.md).

```bash
git clone https://github.com/brindeshwar/medsignal.git && cd medsignal
uv sync --extra gpu
uv run pytest
```

Pipeline, in order (each step reads a config and writes under `data/` and `reports/`):

```bash
# Phase 1: data (DrugRev downloads automatically; the UCI copy is manual, see docs/DATA.md)
uv run python -m medsignal.data.download
uv run python -m medsignal.data.build
uv run python -m medsignal.data.splits
# Phase 2: LLM teacher labels a sample (Ollama running)
uv run python -m medsignal.labeling.silver sample --config configs/silver.yaml
uv run python -m medsignal.labeling.silver label  --config configs/silver.yaml
# Phase 3: students, then label every review
uv run --extra gpu python -m medsignal.extraction.train        --config configs/student.yaml --seed 13
uv run --extra gpu python -m medsignal.extraction.review_heads --config configs/student.yaml
uv run --extra gpu python -m medsignal.extraction.infer        --config configs/student.yaml
# Phase 4: MedDRA linking and signals (openFDA key optional)
uv run python -m medsignal.normalization.vocab                 --config configs/normalization.yaml
uv run --extra gpu python -m medsignal.normalization.evaluate  --config configs/normalization.yaml
uv run --extra gpu python -m medsignal.normalization.link_corpus --config configs/normalization.yaml
uv run python -m medsignal.signals.drugs         --config configs/signals.yaml
uv run python -m medsignal.signals.faers         --config configs/signals.yaml
uv run python -m medsignal.signals.build         --config configs/signals.yaml
uv run python -m medsignal.signals.stop_profiles --config configs/signals.yaml
# Phase 5: explorer bundle, then Docker (above) or the static Space
uv run python -m medsignal.app.export
```

API responses (RxNav, openFDA) are cached on disk, so reruns are offline and reproducible.

## Repository layout

```
src/medsignal/   Python pipeline: data, baselines, labeling, extraction, normalization, signals, evaluation, app
explorer/        server/ (Rust API) and web/ (Next.js UI)
configs/         one YAML config per stage
reports/         saved metrics behind every number above
docs/            plan, status, decisions, data card, related work, setup
tests/           pytest suite (Rust tests live in explorer/server/tests)
```

## Contributing / working with AI agents

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Coding agents follow [`AGENTS.md`](AGENTS.md); progress is tracked in
[`docs/STATUS.md`](docs/STATUS.md) and [`docs/PLAN.md`](docs/PLAN.md).

## Licence and data

Code: MIT. Model weights: CC BY-NC 4.0. Datasets are **not** redistributed; download scripts fetch them from their
sources under their own terms ([`docs/DATA.md`](docs/DATA.md)). The demo shows short review excerpts from DrugRev
(CC BY 4.0) with attribution.

## Acknowledgements

Reviews: DrugRev (Mendeley Data, doi:10.17632/64cc5w5dxy.1, CC BY 4.0) and the UCI Drug Review dataset (Gräßer,
Kallumadi, Malberg & Zaunseder, 2018). Expert evaluation data: CADEC (Karimi et al., 2015, CSIRO). Adverse event
reports and labels: FDA via [openFDA](https://open.fda.gov). Drug names and classes: NLM RxNav and RxClass. Models:
Gemma 4 (Google), BioClinical ModernBERT (Sounack et al.), SapBERT (Liu et al.), GLiNER-BioMed.
