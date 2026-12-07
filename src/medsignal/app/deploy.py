"""Deploy the evidence explorer as a Hugging Face Docker Space (ADR-0028).

Usage:
    uv run python -m medsignal.app.deploy --config configs/app.yaml          # dry run: list files
    uv run python -m medsignal.app.deploy --config configs/app.yaml --push   # create/update the Space

The Space builds the repository's Dockerfile itself, so the upload is the Docker build context: the
explorer sources and the exported data bundle (run ``medsignal.app.export`` first). Everything goes
in one commit so the Space rebuilds once. Needs ``HF_TOKEN`` with write access in ``.env``.
"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
from typing import Any

from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)


def space_readme(space: dict[str, Any], project_url: str, sha: str) -> str:
    """Space card: Docker SDK front matter, what the app is, licence and disclaimer."""
    return f"""---
title: {space["title"]}
colorFrom: green
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
license: cc-by-4.0
short_description: {space["short_description"]}
---

# MedSignal evidence explorer

Side effects and reasons for stopping, extracted from 249,449 patient drug reviews and compared with
FDA FAERS reports and drug labels, with the review quotes behind every number.

**Research prototype, not medical advice.** Signals are hypotheses from self-selected reviews and
spontaneous reports; neither shows that a drug causes an effect.

Code, methods and limitations: {project_url} (built from commit `{sha}`).

Review quotes come from the DrugRev dataset (Mendeley Data, doi:10.17632/64cc5w5dxy.1, CC BY 4.0;
reviews originally posted on Drugs.com). Adverse event reports: FDA FAERS via openFDA. Drug classes:
NLM RxClass.
"""


def collect(root: Path, patterns: list[str]) -> list[Path]:
    """Files under ``root`` matching any glob pattern, sorted, without duplicates."""
    files = {p for pat in patterns for p in root.glob(pat) if p.is_file()}
    return sorted(files, key=lambda p: p.as_posix())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/app.yaml")
    parser.add_argument("--push", action="store_true", help="create the public Space and upload")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_env()
    cfg = load_config(args.config)
    space = cfg["space"]
    files = collect(PROJECT_ROOT, list(space["include"]))
    bundle = PROJECT_ROOT / cfg["out_dir"] / "index.json"
    if not bundle.exists():
        raise SystemExit("no bundle: run `uv run python -m medsignal.app.export` first")
    size = sum(f.stat().st_size for f in files)
    log.info("%s files, %.1f MB", len(files), size / 1e6)
    if not args.push:
        for f in files[:40]:
            log.info("  %s", f.relative_to(PROJECT_ROOT).as_posix())
        return 0

    from huggingface_hub import CommitOperationAdd, HfApi

    api = HfApi(token=os.environ.get("HF_TOKEN"))
    repo = f"{api.whoami()['name']}/{space['repo']}"
    api.create_repo(repo, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    sha = git_sha()
    readme = space_readme(space, "https://github.com/brindeshwar/medsignal", sha)
    ops = [CommitOperationAdd("README.md", readme.encode("utf-8"))]
    ops += [CommitOperationAdd(f.relative_to(PROJECT_ROOT).as_posix(), str(f)) for f in files]
    info = api.create_commit(
        repo, operations=ops, repo_type="space", commit_message=f"Deploy explorer from {sha}"
    )
    log.info("pushed %s: %s", repo, info.commit_url)
    log.info("app: https://huggingface.co/spaces/%s", repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
