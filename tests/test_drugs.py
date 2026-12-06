import json
from pathlib import Path

import httpx

from medsignal.signals.drugs import RxNavClient, ingredient_key, lookup_names, review_ingredient


def _transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/rxcui.json"):
            ids = {"Ambien": ["131725"], "Alprazolam": ["596"]}.get(request.url.params["name"])
            return httpx.Response(200, json={"idGroup": {"rxnormId": ids} if ids else {}})
        if request.url.path.endswith("/131725/properties.json"):
            return httpx.Response(200, json={"properties": {"name": "Ambien", "tty": "BN"}})
        if request.url.path.endswith("/596/properties.json"):
            return httpx.Response(200, json={"properties": {"name": "alprazolam", "tty": "IN"}})
        if request.url.path.endswith("/596/related.json"):
            raise AssertionError("an ingredient concept must not look up related concepts")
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
    assert c.ingredients(cui) == ["zolpidem"]
    assert c.ingredients("596") == ["alprazolam"]  # not its combination products
    assert c.rxcui("NotADrug") is None
    calls = c.live_calls
    c.rxcui("Ambien")  # second lookup comes from the disk cache
    assert c.live_calls == calls
    assert all(json.loads(p.read_text())["path"] for p in tmp_path.glob("*.json"))


def test_ingredient_key_and_lookup_names() -> None:
    assert ingredient_key(["zolpidem"]) == "zolpidem"
    assert (
        ingredient_key(["Norgestimate", "ethinyl estradiol"]) == "ethinyl estradiol / norgestimate"
    )
    assert ingredient_key([]) is None
    assert lookup_names("Abiraterone for Prostate Cancer") == [
        "Abiraterone for Prostate Cancer",
        "Abiraterone",
    ]
    assert lookup_names("Ambien") == ["Ambien"]


def test_review_ingredient_requires_agreement() -> None:
    keys = {"Ambien": "zolpidem", "Zolpidem": "zolpidem", "Zoloft": "sertraline", "X": None}
    assert review_ingredient(["Ambien", "Zolpidem"], keys) == "zolpidem"
    assert review_ingredient(["Ambien", "X"], keys) == "zolpidem"  # unresolved names are ignored
    assert review_ingredient(["Ambien", "Zoloft"], keys) is None  # conflicting -> ambiguous
    assert review_ingredient(["X"], keys) is None
