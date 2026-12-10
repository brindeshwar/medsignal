"""Render the technical report (Markdown) to a print-ready HTML file and a PDF.

Usage:
    uv run python -m medsignal.app.report_pdf --config configs/app.yaml

Markdown -> HTML with the ``markdown`` package, then HTML -> PDF with a headless Chromium browser
(Microsoft Edge or Chrome, already installed on most machines), so no LaTeX or extra system
packages are needed. The browser profile lives under ``.cache`` (project-local, AGENTS.md section 10).
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import markdown

from medsignal.utils import PROJECT_ROOT, git_sha, load_config

log = logging.getLogger(__name__)

BROWSER_CANDIDATES = [
    "msedge",
    "chrome",
    "google-chrome",
    "chromium",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

CSS = """
@page { size: A4; margin: 16mm 16mm 18mm 16mm; }
html { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 9.6pt; color: #17212b; }
body { line-height: 1.42; margin: 0; }
h1 { font-size: 17pt; margin: 0 0 2pt; line-height: 1.2; }
h2 { font-size: 12pt; margin: 13pt 0 3pt; border-bottom: 0.6pt solid #c9d1d9; padding-bottom: 2pt; }
h3 { font-size: 10.2pt; margin: 9pt 0 2pt; }
p, ul, ol { margin: 0 0 5pt; }
ul, ol { padding-left: 15pt; }
li { margin: 0 0 1.5pt; }
a { color: #00695c; text-decoration: none; }
code { font-family: Consolas, "Cascadia Mono", monospace; font-size: 8.6pt; }
pre { background: #f4f6f8; border: 0.5pt solid #dde3e8; padding: 5pt 7pt; font-size: 8.2pt;
      line-height: 1.35; white-space: pre-wrap; margin: 4pt 0 7pt; break-inside: avoid; }
pre code { font-size: inherit; }
blockquote { margin: 5pt 0; padding: 3pt 9pt; border-left: 2.5pt solid #00897b; background: #f2f8f7; }
blockquote p { margin: 0; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 8pt; font-size: 8.6pt; break-inside: avoid; }
th, td { border-bottom: 0.5pt solid #d5dbe1; padding: 2.4pt 5pt; text-align: left; vertical-align: top; }
thead th { border-bottom: 0.9pt solid #17212b; font-weight: 600; }
img { display: block; max-width: 100%; margin: 6pt auto 2pt; border: 0.5pt solid #d5dbe1; }
.figcap { font-size: 8.4pt; color: #4a5560; margin: 0 0 8pt; }
.foot { margin-top: 14pt; font-size: 7.8pt; color: #6b7680; border-top: 0.5pt solid #d5dbe1; padding-top: 4pt; }
"""


def to_html(md_text: str, base_dir: Path, footer: str) -> str:
    """Markdown -> standalone HTML; images resolve relative to ``base_dir``."""
    body = markdown.markdown(md_text, extensions=["tables", "fenced_code", "sane_lists"])
    base = base_dir.resolve().as_uri() + "/"
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f'<base href="{base}"><title>MedSignal technical report</title>'
        f"<style>{CSS}</style></head><body>{body}"
        f'<p class="foot">{footer}</p></body></html>'
    )


def find_browser(explicit: str | None) -> str:
    """Path of a Chromium-based browser that can print to PDF headlessly."""
    for cand in [explicit] if explicit else BROWSER_CANDIDATES:
        path = shutil.which(cand) or (cand if Path(cand).exists() else None)
        if path:
            return path
    raise SystemExit("no Edge/Chrome found; pass --browser /path/to/msedge-or-chrome")


def print_pdf(
    browser: str, html: Path, pdf: Path, profile_root: Path, timeout_s: float = 120
) -> None:
    """Headless print of ``html`` to ``pdf`` without browser headers/footers.

    Each run gets a fresh browser profile so a leftover headless process cannot hold it locked.
    On Windows the browser launcher can return before the PDF is written, so the file is awaited
    until its size stops changing.
    """
    pdf.unlink(missing_ok=True)
    profile_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=profile_root, ignore_cleanup_errors=True) as profile:
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-pdf-header-footer",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={pdf}",
            html.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, capture_output=True, timeout=timeout_s)
        if not wait_for_file(pdf, timeout_s):
            raise SystemExit(f"browser did not write {pdf}")


def wait_for_file(path: Path, timeout_s: float, poll_s: float = 0.5) -> bool:
    """True once ``path`` exists with a non-zero size that is unchanged between two polls."""
    deadline = time.monotonic() + timeout_s
    last = -1
    while time.monotonic() < deadline:
        size = path.stat().st_size if path.exists() else -1
        if size > 0 and size == last:
            return True
        last = size
        time.sleep(poll_s)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/app.yaml")
    parser.add_argument("--browser", default=None, help="path to msedge/chrome (auto-detected)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = load_config(args.config)["technical_report"]

    src = PROJECT_ROOT / cfg["markdown"]
    html = PROJECT_ROOT / cfg["html"]
    pdf = PROJECT_ROOT / cfg["pdf"]
    html.parent.mkdir(parents=True, exist_ok=True)
    footer = f"Built from {cfg['markdown']} at commit {git_sha()}. {cfg['footer']}"
    html.write_text(to_html(src.read_text(encoding="utf-8"), src.parent, footer), encoding="utf-8")
    print_pdf(find_browser(args.browser), html, pdf, PROJECT_ROOT / cfg["browser_profile"])
    log.info("wrote %s (%.0f KB)", pdf, pdf.stat().st_size / 1024)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
