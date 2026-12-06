import json
from pathlib import Path

import httpx

from medsignal.signals.drugs import RxNavClient, ingredient_key, review_ingredient


def _transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/rxcui.json"):
            ids = {"Ambien": ["131725"]}.get(request.url.params["name"])
            return httpx.Response(200, json={"idGroup": {"rxnormId": ids} if ids else {}})
        if request.url.path.endswith("/131725/related.json"):
            return httpx.Response(
                200,
                json={
                    "relatedGroup": {
                        "conceptGroup": [
                            {"tty": "IN", "conceptProperties": [{"name": "zolpidem"}]},
                            {"tty": "MIN"},
                        ]
                    }
                },
            )
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_rxnav_resolves_brand_and_caches(tmp_path: Path) -> None:
    c = RxNavClient(tmp_path, min_interval_s=0.0, transport=_transport())
    cui = c.rxcui("Ambien")
    assert cui == "131725"
    assert c.ingredients(cui) == (["zolpidem"], None)
    assert c.rxcui("NotADrug") is None
    calls = c.live_calls
    c.rxcui("Ambien")  # second lookup comes from the disk cache
    assert c.live_calls == calls
    assert all(json.loads(p.read_text())["path"] for p in tmp_path.glob("*.json"))


def test_ingredient_key_prefers_multi_ingredient_name() -> None:
    assert ingredient_key(["zolpidem"], None) == "zolpidem"
    assert ingredient_key(["b", "A"], None) == "a / b"
    assert ingredient_key(["x", "y"], "Ethinyl Estradiol / Norgestimate") == (
        "ethinyl estradiol / norgestimate"
    )
    assert ingredient_key([], None) is None


def test_review_ingredient_requires_agreement() -> None:
    keys = {"Ambien": "zolpidem", "Zolpidem": "zolpidem", "Zoloft": "sertraline", "X": None}
    assert review_ingredient(["Ambien", "Zolpidem"], keys) == "zolpidem"
    assert review_ingredient(["Ambien", "X"], keys) == "zolpidem"  # unresolved names are ignored
    assert review_ingredient(["Ambien", "Zoloft"], keys) is None  # conflicting -> ambiguous
    assert review_ingredient(["X"], keys) is None
