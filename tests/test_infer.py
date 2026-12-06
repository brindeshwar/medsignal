from pathlib import Path

import pandas as pd

from medsignal.extraction.infer import current_results, finished_parts, next_part_index


def test_finished_parts_ignores_parts_without_reviews_file(tmp_path: Path) -> None:
    for name in (
        "part-0000.reviews.parquet",
        "part-0000.mentions.parquet",
        "part-0001.mentions.parquet",
    ):
        (tmp_path / name).touch()
    done = finished_parts(tmp_path)
    assert [p.name for p in done] == ["part-0000.reviews.parquet"]
    assert next_part_index(done) == 1
    assert next_part_index([]) == 0


def test_current_results_drops_removed_reviews_and_duplicates() -> None:
    labels = pd.DataFrame({"review_id": ["a", "b", "c", "c"], "n_ades": [1, 0, 2, 2]})
    mentions = pd.DataFrame(
        {"review_id": ["a", "c", "c", "c"], "start": [0, 1, 5, 1], "end": [3, 4, 9, 4]}
    )
    lab, men = current_results(labels, mentions, pd.Series(["a", "c"]))
    assert lab["review_id"].tolist() == ["a", "c"]
    assert len(men) == 3  # a:(0,3), c:(1,4), c:(5,9); the repeated c:(1,4) is dropped
    assert "b" not in set(men["review_id"])
