"""Deploy the evidence explorer as a free static Hugging Face Space (ADR-0029).

Usage:
    uv run python -m medsignal.app.deploy --config configs/app.yaml          # build + stage only
    uv run python -m medsignal.app.deploy --config configs/app.yaml --push   # also upload

Docker Spaces need a paid plan (checked 2026-12-07: HTTP 402), so the public demo is the Next.js
static export in static mode (``NEXT_PUBLIC_STATIC=1``): it reads the bundle files from ``/data``
and searches in the browser, with the same ranking as the Rust server. Run
``medsignal.app.export`` first. Needs Node.js/npm locally and ``HF_TOKEN`` (write) in ``.env``.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)


def space_readme(space: dict[str, Any], project_url: str, sha: str) -> str:
    """Space card: static SDK front matter, what the app is, licence and disclaimer."""
    return f"""---
title: {space["title"]}
colorFrom: green
colorTo: purple
sdk: static
app_file: index.html
pinned: false
license: cc-by-4.0
short_description: {space["short_description"]}
---

# MedSignal evidence explorer

Side effects and reasons for stopping, extracted from 249,449 patient drug reviews and compared with
FDA FAERS reports and drug labels, with the review quotes behind every number.

**Research prototype, not medical advice.** Signals are hypotheses from self-selected reviews and
spontaneous reports; neither shows that a drug causes an effect.

Code, methods and limitations: {project_url} (built from commit `{sha}`). This Space is the static
build of the explorer; the repository also has the Rust API server and a Dockerfile.

Review quotes come from the DrugRev dataset (Mendeley Data, doi:10.17632/64cc5w5dxy.1, CC BY 4.0;
reviews originally posted on Drugs.com). Adverse event reports: FDA FAERS via openFDA. Drug classes:
NLM RxClass.
"""


def add_prefetch_aliases(root: Path) -> int:
    """Copy ``x/__next.p/__PAGE__.txt`` to ``x/__next.p.__PAGE__.txt``, the name Next.js requests.

    The static export and the client disagree on this path (see ADR-0028); the Rust server rewrites
    it, a static host cannot, so the file is duplicated instead.
    """
    n = 0
    for f in root.rglob("__PAGE__.txt"):
        if f.parent.name.startswith("__next."):
            shutil.copyfile(f, f.parent.parent / f"{f.parent.name}.__PAGE__.txt")
            n += 1
    return n


def build_static_site(web_dir: Path) -> Path:
    """``npm ci`` + static-mode ``next build``; returns the export directory."""
    env = {
        **os.environ,
        "NEXT_PUBLIC_STATIC": "1",
        "NEXT_TELEMETRY_DISABLED": "1",
        "npm_config_cache": str(PROJECT_ROOT / ".cache" / "npm"),
    }
    npm = shutil.which("npm") or "npm"
    for cmd in ([npm, "ci", "--no-audit", "--no-fund"], [npm, "run", "build"]):
        log.info("$ %s", " ".join(cmd[1:]))
        subprocess.run(cmd, cwd=web_dir, env=env, check=True)
    return web_dir / "out"


def stage(out: Path, bundle: Path, dest: Path, readme: str) -> int:
    """Assemble the Space: the export at the root, the bundle under ``data/``, and the card."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(out, dest)
    shutil.copytree(bundle, dest / "data")
    (dest / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    return add_prefetch_aliases(dest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/app.yaml")
    parser.add_argument("--push", action="store_true", help="create the public Space and upload")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_env()
    cfg = load_config(args.config)
    space = cfg["space"]
    bundle = PROJECT_ROOT / cfg["out_dir"]
    if not (bundle / "index.json").exists():
        raise SystemExit("no bundle: run `uv run python -m medsignal.app.export` first")

    sha = git_sha()
    out = build_static_site(PROJECT_ROOT / space["web_dir"])
    dest = PROJECT_ROOT / space["stage_dir"]
    aliases = stage(out, bundle, dest, space_readme(space, space["project_url"], sha))
    files = [p for p in dest.rglob("*") if p.is_file()]
    size = sum(p.stat().st_size for p in files) / 1e6
    log.info(
        "staged %s files (%.1f MB, %s prefetch aliases) in %s", len(files), size, aliases, dest
    )
    if not args.push:
        return 0

    from huggingface_hub import HfApi

    api = HfApi(token=os.environ.get("HF_TOKEN"))
    repo = f"{api.whoami()['name']}/{space['repo']}"
    api.create_repo(repo, repo_type="space", space_sdk="static", private=False, exist_ok=True)
    info = api.upload_folder(
        repo_id=repo,
        repo_type="space",
        folder_path=dest,
        delete_patterns="*",  # replace the previous deploy entirely
        commit_message=f"Deploy explorer from {sha}",
    )
    log.info("pushed %s: %s", repo, info.commit_url)
    log.info("app: https://huggingface.co/spaces/%s", repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
