from pathlib import Path

from medsignal.app.report_pdf import to_html


def test_to_html_renders_tables_code_and_base(tmp_path: Path) -> None:
    md = "# Title\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```\npipe -> line\n```\n\n![alt](figures/x.png)\n"
    html = to_html(md, tmp_path, "footer text")
    assert "<table>" in html and "<td>1</td>" in html
    assert "<pre><code>pipe -&gt; line" in html
    assert f'<base href="{tmp_path.resolve().as_uri()}/">' in html
    assert 'src="figures/x.png"' in html
    assert "footer text" in html
