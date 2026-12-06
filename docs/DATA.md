# Data Card

> What data we use, where it comes from, licence terms, and known issues. Raw data is **never committed**.
> Fetch with `uv run python -m medsignal.data.download` (see `configs/data.yaml`); manual sources are checked for presence.

| Dataset | Source | Size | Labels / fields | Use | Licence / terms |
|---|---|---|---|---|---|
| **DrugRev** (Drugs.com, 2008-2023) | [Mendeley Data 10.17632/64cc5w5dxy.1](https://data.mendeley.com/datasets/64cc5w5dxy/1), Uttara Univ., 2023 | 392,510 rows (~248K unique texts) | rating 1-10, condition, **duration of use**, likes, date | main corpus (2018-2023 + duration) | CC BY 4.0 (credit + link; review text originates from Drugs.com) |
| **Drugs.com UCI** (2008-2017) | UCI #462, Gräßer et al. 2018 (**withdrawn from UCI**, see below) | 161,297 train rows (local copy; test file not available) | rating 1-10, condition, usefulCount, date | main corpus (full-length text) | research use, cite authors, do not redistribute |
| **Druglib.com** | [UCI #461](https://archive.ics.uci.edu/dataset/461/drug+review+dataset+druglib+com) | 4,143 (official train/test) | separate benefits / side-effects / comments text; effectiveness + side-effect ratings | aspect-level check set | research only, no redistribution, cite authors |
| WebMD reviews | [Kaggle](https://www.kaggle.com/datasets/rohanharode07/webmd-drug-reviews-dataset) (manual, login) | ~360K | effectiveness, ease of use, satisfaction (1-5), age, sex | cross-platform eval | listed CC0 on OpenML; verify on Kaggle |
| FAERS | [openFDA drug/event](https://open.fda.gov/apis/drug/event/) | API | MedDRA PT reactions | comparison | public domain (US gov) |
| Drug labels | [openFDA drug/label](https://open.fda.gov/apis/drug/label/) | API | `adverse_reactions` text | "on label?" check | public domain |
| **CADEC v2** | [CSIRO DAP](https://data.csiro.au/collection/csiro:17190) | 1,250 AskaPatient posts | 6,318 expert ADR spans (1,066 discontinuous), MedDRA codes | external gold: ADE spans, normalisation (ADR-0018) | CSIRO Data Licence: non-commercial, attribution, no redistribution |
| **PsyTAR** | [Zolnoori et al. 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6495095/) | 891 reviews | ADR / WD / SSI / DI entities, severity qualifiers, EF / INF sentences | external gold: ADEs, withdrawal, effectiveness (ADR-0018) | CC BY 4.0 (manual browser download) |
| Drugs.com gold sample | owner (parked, ADR-0018) | 300 IDs + 100 LLM pre-annotations | schema v1.0 | optional in-domain spot check | ours |

Checksums are pinned in `configs/data.yaml`; each `data/raw/<source>/manifest.json` records URL, size, sha256, retrieval time.

## Interim table: `data/interim/reviews.parquet`

Built by `uv run python -m medsignal.data.build` (counts in `reports/data/build_report.json`).

| Column | Meaning |
|---|---|
| `review_id` | stable 16-hex ID = sha1(date + normalised text); used by gold set and all later stages |
| `source` | `uci`, `drugrev`, or `both` (matched: UCI full text kept) |
| `drug`, `drug_aliases` | first alias alphabetically; all drug names the review was listed under |
| `condition`, `conditions` | cleaned condition(s); `None` for missing/artefacts |
| `text` | cleaned review text (HTML decoded, whitespace collapsed, wrapping quotes removed) |
| `rating`, `date`, `helpful_count` | 1-10; review date; max of usefulCount/likes |
| `duration` | DrugRev "Taken for …" bucket, else `None` |
| `n_listings`, `rating_conflict` | raw rows collapsed into this review; whether their ratings disagreed |
| `possibly_truncated` | `True` for all DrugRev-only rows (ADR-0012) |

## Splits: `data/processed/splits.parquet`

Built by `uv run python -m medsignal.data.splits` (ADR-0013; counts and leakage checks in `reports/data/splits_report.json`).
Columns: `review_id`, `drug_group`, `split` ∈ {`train`, `val`, `test`, `drug_holdout`}.
`test` is never used for model selection, prompt tuning or threshold choice; `val` is.

## Layout

```
data/raw/<source>/         untouched downloads + manifest.json
data/interim/              cleaned, merged, de-duplicated parquet
data/processed/            splits, silver labels, mentions, signal tables
data/annotations/          gold set exports (IDs + labels, no review text)
```

## Provenance notes

- **UCI #462 (Drugs.com) withdrawn.** On 2026-10-13 its page returned HTTP 403 and the UCI API returned "Dataset with ID 462 not found"; #461 (Druglib) was still online. No public reason found. We use a copy of the train file obtained while it was public, for research only, and never redistribute it. A Hugging Face mirror exists (`Zakia/drugscom_reviews`, lists CC BY 4.0); deliberately **not** used.
- **Personal data.** DrugRev has a `UserName` column; it is dropped at load time and never stored in interim/processed data.

## Known issues

### DrugRev (verified 2026-10-13)
- **Truncated reviews.** On the 106,854 reviews matched to the UCI file by the build (date + rating + prefix; `reports/data/build_report.json` → `truncation_on_matched_pairs`): **34.6% of DrugRev texts are more than 10% shorter and 26.2% lost more than half their text**; 19.2% have the same length. (Before the duplicate-key fix of 2026-12-06 (ADR-0023) the build matched 93,517 pairs and reported 34.8% / 26.5%; an early exploratory check with prefix-only matching gave 27.7% / 18.8%. Both are superseded.)
- **Punctuation differs from UCI.** DrugRev drops some commas and quotes, so duplicate detection compares letters and digits only (`match_key`, ADR-0023). 1,863 rows (900 groups) still share date, rating and opening text after de-duplication (`residual_near_duplicates` in the build report); they are left as separate reviews.
  - Pattern: DrugRev keeps the **first N sentences** (often one) and cuts at a sentence boundary; 62% of truncated texts are an exact prefix of the UCI text. Multi-paragraph reviews are cut far more often (76% vs 26%). DrugRev also strips double quotes inside text.
  - Because cuts land on sentence boundaries, truncation is **not detectable per row** ("no terminal punctuation": precision 0.46, recall 0.18). All DrugRev-only rows are therefore flagged `possibly_truncated` (ADR-0012).
  - Truncation removes content but adds none: extraction precision unaffected, recall lower for DrugRev-only reviews.
- ~37% duplicate texts (144,080 rows).
- 25,036 rows have a date in `IntakeTime` (column shift); treat as "Not Specified".
- `IntakeTime` is specified for ~63% of rows (8 buckets from "<1 month" to "10 years or more").
- No HTML entities. Conditions are prefixed "For …" (e.g. "For Birth Control"); "Not Mentioned" = missing.
- Ratings bimodal (10 = 28%, 1 = 21%). DrugRev-only reviews (mostly 2018-2023) are markedly more negative than UCI-era reviews: ~25% one-star vs ~13% (see `reports/eda/`). Splits are stratified by source for this reason.
- Some `MedicineFor` values are drug names (e.g. "Acnex", "Asthmanefrin"), not conditions.

### Drugs.com UCI (train file)
- 67 condition names truncated mid-word ("Bipolar Disorde", "Breast Cance") → repaired at build time (ADR-0014).
- ~30% duplicate reviews (same text listed under multiple conditions/drug names) → de-duplicate before splitting.
- HTML entities in ~62% of reviews (`&#039;`, `&quot;`) → `html.unescape`.
- ~900 `condition` values are scraping artefacts (`"3</span> users found this comment helpful."`); 899 missing.
- Ratings bimodal (10 = 32%, 1 = 13%); a star rating measures satisfaction, not text sentiment.
- Median review ≈ 84 words; 99th percentile 154 words → `max_length=256` tokens covers ~99% (word-based estimate; confirm with tokenizer).

### Both
- Birth control is the largest condition (~7-18%) → report per-condition metrics; cap reviews per drug when sampling.

## Sampling for annotation / LLM labelling

Stratified by rating bucket, condition and source; cap reviews per drug; fixed seed in `configs/`. Gold set drawn only from reviews with full text (`possibly_truncated == False`, i.e. source `uci` or `both`).
