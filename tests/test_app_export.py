import pandas as pd

from medsignal.app.export import pick_quotes, quotable, slugify, snippet


def _hl(s: str, hs: int, he: int) -> str:
    return s[hs:he]


def test_slugify() -> None:
    assert slugify("ethinyl estradiol / norgestimate") == "ethinyl-estradiol-norgestimate"
    assert slugify("17-alpha-hydroxyprogesterone") == "17-alpha-hydroxyprogesterone"


def test_snippet_keeps_enclosing_sentence() -> None:
    text = "Works well. But I had bad nausea for a week. Now fine."
    s, hs, he = snippet(text, text.index("bad nausea"), text.index("bad nausea") + 10, 200)
    assert s == "But I had bad nausea for a week."
    assert _hl(s, hs, he) == "bad nausea"


def test_snippet_trims_long_sentence_with_ellipses() -> None:
    text = "word " * 100 + "terrible headache " + "word " * 100
    start = text.index("terrible")
    s, hs, he = snippet(text, start, start + len("terrible headache"), 80)
    assert s.startswith("...") and s.endswith("...")
    assert len(s) <= 80 + 6
    assert _hl(s, hs, he) == "terrible headache"


def test_snippet_at_text_start_has_no_prefix() -> None:
    text = "Dizziness all day, every day"
    s, hs, he = snippet(text, 0, 9, 200)
    assert s == text and _hl(s, hs, he) == "Dizziness"


def test_quotable_only_redistributable_text() -> None:
    keys = {"2019-01-02": ["ihadbadnauseaforaweek"]}
    allowed = {"drugrev"}
    assert quotable("drugrev", "2019-01-02", "anything", allowed, keys)
    assert not quotable("uci", "2019-01-02", "I had bad nausea", allowed, keys)
    # in both sources: shown only if the same letters/digits appear in DrugRev on that date
    assert quotable("both", "2019-01-02", "I had bad nausea!", allowed, keys)
    assert not quotable("both", "2019-01-03", "I had bad nausea", allowed, keys)
    assert not quotable("both", "2019-01-02", "I had bad rash", allowed, keys)


def test_pick_quotes_one_per_review_most_liked_first() -> None:
    text = "I had nausea. Then nausea again."
    hits = pd.DataFrame(
        {
            "review_id": ["a", "a", "b", "c"],
            "start": [6, 19, 6, 6],
            "end": [12, 25, 12, 12],
            "text": [text] * 4,
            "source": ["drugrev", "drugrev", "drugrev", "uci"],
            "date": pd.to_datetime(["2019-01-02"] * 4),
            "rating": [3, 3, 9, 1],
            "helpful_count": [1, 1, 5, 100],
        }
    )
    q = pick_quotes(hits, k=3, max_chars=200, allowed={"drugrev"}, drugrev_keys={})
    assert [x["rating"] for x in q] == [9, 3]  # c is UCI-only (not quotable); a once
    assert q[0]["date"] == "2019-01"
    assert _hl(q[0]["text"], *q[0]["hl"]) == "nausea"


def test_deploy_stage_and_space_card(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from medsignal.app.deploy import space_readme, stage

    out, bundle = tmp_path / "out", tmp_path / "bundle"
    (out / "drug" / "__next.drug").mkdir(parents=True)
    (out / "index.html").write_text("<html>")
    (out / "drug" / "__next.drug" / "__PAGE__.txt").write_text("rsc")
    (bundle / "drugs").mkdir(parents=True)
    (bundle / "index.json").write_text("[]")
    card = space_readme({"title": "T", "short_description": "S"}, "https://example.org", "abc123")
    assert card.startswith("---\n") and "sdk: static" in card and "app_file: index.html" in card
    assert "not medical advice" in card and "abc123" in card
    dest = tmp_path / "space"
    assert stage(out, bundle, dest, card) == 1
    assert (dest / "drug" / "__next.drug.__PAGE__.txt").read_text() == "rsc"  # name Next requests
    assert (dest / "data" / "index.json").exists() and (dest / "README.md").exists()
