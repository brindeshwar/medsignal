"""Write model cards for the two student models and (optionally) push them to the Hugging Face Hub.

Usage:
    uv run --extra gpu python -m medsignal.extraction.publish --config configs/student.yaml
    uv run --extra gpu python -m medsignal.extraction.publish --config configs/student.yaml --push

Without ``--push`` the cards are only written next to the weights (``<model dir>/README.md``) for
review. Every number in a card is read from ``reports/student/*.json`` (AGENTS.md §7.1).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)

DISCLAIMER = (
    "**Research artefact, not medical advice.** Outputs describe what patients wrote in online "
    "reviews, which are self-selected and unverified. Extracted side effects are not evidence that "
    "a drug caused them, and must not be used to make treatment decisions."
)


def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _ms(x: dict[str, Any]) -> str:
    return f"{x['mean']:.3f} ± {x['std']:.3f}"


def _front_matter(pub: dict[str, Any], base: str, tags: list[str], pipeline: str) -> str:
    lines = [
        "---",
        f"license: {pub['license']}",
        "language: [en]",
        f"base_model: {base}",
        f"pipeline_tag: {pipeline}",
        "tags: [" + ", ".join(tags) + "]",
        "---",
    ]
    return "\n".join(lines)


def span_card(
    cfg: dict[str, Any], seed_report: dict[str, Any], comparison: dict[str, Any], repo: str
) -> str:
    pub = cfg["publish"]
    s, t, g = comparison["student"], comparison["teacher"], comparison["gliner"]
    rt, rd = seed_report["cadec_test"], seed_report["cadec_dev"]
    return f"""{
        _front_matter(
            pub,
            cfg["model"],
            ["medical", "pharmacovigilance", "adverse-drug-events", "ner", "modernbert"],
            "token-classification",
        )
    }

# MedSignal ADE span tagger (BioClinical ModernBERT)

Tags **adverse drug event (side-effect) mentions** in patient-written drug reviews, BIO scheme
(`O`, `B-ADE`, `I-ADE`). Part of [MedSignal]({pub["project_url"]}), which turns drug reviews into
drug-safety evidence that can be compared with FDA FAERS.

{DISCLAIMER}

## How it was made

- Base model: [`{cfg["model"]}`](https://huggingface.co/{cfg["model"]}).
- Training labels: **no human labels**. A local LLM teacher (`{pub["teacher"]}` via Ollama, prompt
  tuned on CADEC dev) labelled {seed_report["train_reviews"] + seed_report["silver_val_reviews"]:,}
  Drugs.com reviews ("silver" labels); this model learned from {seed_report["train_reviews"]:,} of
  them, with {seed_report["silver_val_reviews"]:,} held out by drug group to pick the checkpoint.
- {cfg["train"]["epochs"]} epochs, lr {cfg["train"]["lr"]}, batch {cfg["train"]["batch_size"]},
  max_length {cfg["train"]["max_length"]}; seed {seed_report["seed"]} (of {len(cfg["seeds"])} seeds;
  chosen by best CADEC dev F1 before test was looked at).

## Evaluation (CADEC, expert annotations, out of domain)

CADEC (AskaPatient forum posts, mostly Lipitor and diclofenac) was never used for training. Relaxed
match = predicted and gold span overlap; strict = exact boundaries. Test was scored once.

| System | Relaxed P | Relaxed R | Relaxed F1 (test) | Strict F1 (test) | Posts/s |
|---|---|---|---|---|---|
| This model (seed {seed_report["seed"]}) | {rt["relaxed"]["precision"]:.3f} | {
        rt["relaxed"]["recall"]:.3f} | **{rt["relaxed"]["f1"]:.3f}** [{
        rt["relaxed"]["f1_lo"]:.3f}, {rt["relaxed"]["f1_hi"]:.3f}] | {rt["strict"]["f1"]:.3f} | {
        rt["docs_per_second"]:.0f} |
| Same recipe, {s["test"]["relaxed_f1"]["n_runs"]} seeds | {_ms(s["test"]["relaxed_p"])} | {
        _ms(s["test"]["relaxed_r"])
    } | {_ms(s["test"]["relaxed_f1"])} | {_ms(s["test"]["strict_f1"])} | {
        s["test"]["docs_per_second"]["mean"]:.0f} |
| LLM teacher | {t["test"]["relaxed_p"]:.3f} | {t["test"]["relaxed_r"]:.3f} | {
        t["test"]["relaxed_f1"]:.3f} [{t["test"]["relaxed_ci"][0]:.3f}, {
        t["test"]["relaxed_ci"][1]:.3f}] | {t["test"]["strict_f1"]:.3f} | {
        t["test"]["docs_per_second"]:.1f} |
| GLiNER-BioMed large, zero-shot | {g["test"]["relaxed_p"]:.3f} | {g["test"]["relaxed_r"]:.3f} | {
        g["test"]["relaxed_f1"]:.3f} [{g["test"]["relaxed_ci"][0]:.3f}, {
        g["test"]["relaxed_ci"][1]:.3f}] | {g["test"]["strict_f1"]:.3f} | n/a |

CADEC dev, this model: relaxed F1 {rd["relaxed"]["f1"]:.3f}, strict F1 {rd["strict"]["f1"]:.3f}.
Speeds were measured on one RTX 4060 Laptop GPU (bf16).

## Limitations

- Strict F1 is much lower than relaxed: the model learned the teacher's span boundaries, which
  often differ from CADEC's annotation conventions.
- Trained on English Drugs.com reviews only; other text types (clinical notes, social media) are
  untested. CADEC is about 80% Lipitor posts, so the test score mostly reflects statin reviews.
- Mentions are not linked to MedDRA by this model; MedSignal does that in a separate step.
- It finds what reviewers *say*; negation and hypotheticals ("no nausea so far") are handled only
  as well as the teacher handled them.

## Licence and attribution

Weights released under {pub["license_name"]}. Training text: UCI Drug Review dataset and DrugRev
(CC BY 4.0, reviews from Drugs.com). Teacher: Gemma 4 (Apache-2.0). Evaluation data (CADEC) is not
redistributed.

Built from commit `{git_sha()}`; numbers from `reports/student/` in the project repository.
"""


def review_card(
    cfg: dict[str, Any], seed_report: dict[str, Any], summary: dict[str, Any], repo: str
) -> str:
    pub = cfg["publish"]
    a, mb = seed_report["agreement_with_teacher"], seed_report["majority_baseline"]
    return f"""{
        _front_matter(
            pub,
            cfg["model"],
            ["medical", "pharmacovigilance", "text-classification", "multi-label", "modernbert"],
            "text-classification",
        )
    }

# MedSignal review labeller (BioClinical ModernBERT)

Reads one patient drug review and predicts, with 17 sigmoid outputs:
- **discontinued**: `yes` / `planned` / `no` / `not_stated` (take the argmax of the `disc:` group);
- **effectiveness**: `effective` / `partial` / `not_effective` / `not_stated` (argmax of `eff:`);
- **stop reasons** (multi-label, `reason:` outputs >= 0.5, only when discontinued is yes/planned):
  adverse event, lack of efficacy, cost/access, convenience, course completed, pregnancy-related,
  clinician decision, other.

Part of [MedSignal]({pub["project_url"]}).

{DISCLAIMER}

## How it was made

Base model [`{cfg["model"]}`](https://huggingface.co/{cfg["model"]}), trained on
{seed_report["train_reviews"]:,} Drugs.com reviews labelled by a local LLM teacher
(`{pub["teacher"]}`); seed {seed_report["seed"]}, chosen among {len(cfg["seeds"])} seeds by
held-out discontinued macro-F1.

## Evaluation: agreement with the teacher only

**No expert-labelled dataset exists for these fields**, so these numbers measure agreement with the
LLM teacher on {a["reviews"]:,} held-out reviews (unseen drug groups), not accuracy against humans.

| Field | This model (seed {seed_report["seed"]}) | {len(cfg["seeds"])} seeds | Majority baseline |
|---|---|---|---|
| Discontinued, macro-F1 | {a["discontinued"]["macro_f1"]:.3f} | {_ms(summary["discontinued"])} | {
        mb["discontinued"]["macro_f1"]:.3f} |
| Effectiveness, macro-F1 | {a["effectiveness"]["macro_f1"]:.3f} | {
        _ms(summary["effectiveness"])
    } | {mb["effectiveness"]["macro_f1"]:.3f} |
| Stopped or planned, F1 | {a["stopped_or_planned_f1"]:.3f} | {
        _ms(summary["stopped_or_planned_f1"])
    } | {mb["stopped_or_planned_f1"]:.3f} |
| Stop reasons, micro-F1 | {a["stop_reasons_micro_f1"]:.3f} | {
        _ms(summary["stop_reasons_micro_f1"])
    } | {mb["stop_reasons_micro_f1"]:.3f} |

About {seed_report["reviews_per_second"]:.0f} reviews/s on one RTX 4060 Laptop GPU (bf16).

## Limitations

- Inherits the teacher's errors and biases; agreement is not correctness.
- Stop-reason micro-F1 is dominated by the frequent reasons (adverse event); per-reason scores for
  rare reasons are not reported.
- English Drugs.com reviews only; reviewers are self-selected.

## Licence and attribution

Weights released under {pub["license_name"]}. Training text: UCI Drug Review dataset and DrugRev
(CC BY 4.0, reviews from Drugs.com). Teacher: Gemma 4 (Apache-2.0).

Built from commit `{git_sha()}`; numbers from `reports/student/` in the project repository.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/student.yaml")
    parser.add_argument("--push", action="store_true", help="create public repos and upload")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_env()
    cfg = load_config(args.config)
    pub = cfg["publish"]
    rd = PROJECT_ROOT / cfg["report_dir"]
    md = PROJECT_ROOT / cfg["output_dir"]
    span_seed, review_seed = int(pub["span_seed"]), int(pub["review_seed"])

    from huggingface_hub import HfApi

    api = HfApi(token=os.environ.get("HF_TOKEN"))
    owner = api.whoami()["name"] if args.push else "OWNER"
    models: list[tuple[Path, str, Callable[[str], str]]] = [
        (
            md / f"seed{span_seed}" / "best",
            f"{owner}/{pub['span_repo']}",
            lambda repo: span_card(
                cfg, _read(rd / f"seed{span_seed}.json"), _read(rd / "comparison.json"), repo
            ),
        ),
        (
            md / f"reviews_seed{review_seed}" / "best",
            f"{owner}/{pub['review_repo']}",
            lambda repo: review_card(
                cfg,
                _read(rd / f"reviews_seed{review_seed}.json"),
                _read(rd / "reviews_summary.json"),
                repo,
            ),
        ),
    ]
    for path, repo, card in models:
        (path / "README.md").write_text(card(repo), encoding="utf-8", newline="\n")
        log.info("wrote %s", path / "README.md")
        if args.push:
            api.create_repo(repo, repo_type="model", private=False, exist_ok=True)
            api.upload_folder(
                repo_id=repo,
                folder_path=str(path),
                allow_patterns=["*.json", "*.safetensors", "README.md"],
                commit_message=f"MedSignal student model (commit {git_sha()})",
            )
            log.info("pushed https://huggingface.co/%s", repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
