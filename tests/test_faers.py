from medsignal.signals.faers import drug_search_exact, ingredient_parts, matches_ingredient

BS = chr(92)  # backslash: FAERS separates the substances of a combination product with it


def test_matches_single_ingredient_with_salts() -> None:
    parts = ingredient_parts("estradiol")
    assert matches_ingredient("ESTRADIOL", parts)
    assert matches_ingredient("ESTRADIOL VALERATE", parts)
    assert not matches_ingredient(f"DROSPIRENONE{BS}ETHINYL ESTRADIOL", parts)
    assert not matches_ingredient("ETHINYL ESTRADIOL", parts)  # different ingredient
    assert not matches_ingredient("GABAPENTIN", parts)  # co-medication on the same reports
    assert not matches_ingredient("ESTRADIOLX", parts)
    assert matches_ingredient(f"ZOLPIDEM{BS}ZOLPIDEM TARTRATE", ingredient_parts("zolpidem"))
    assert matches_ingredient("SEMAGLUTIDE", ingredient_parts("semaglutide"))


def test_matches_combination_in_any_order() -> None:
    parts = ingredient_parts("ethinyl estradiol / norgestimate")
    assert matches_ingredient(f"ETHINYL ESTRADIOL{BS}NORGESTIMATE", parts)
    assert matches_ingredient(f"NORGESTIMATE{BS}ETHINYL ESTRADIOL", parts)
    assert not matches_ingredient("NORGESTIMATE", parts)
    assert not matches_ingredient(f"ETHINYL ESTRADIOL{BS}LEVONORGESTREL", parts)
    assert not matches_ingredient("", parts)


def test_drug_search_keeps_case_of_exact_values() -> None:
    s = drug_search_exact(["ZOLPIDEM TARTRATE", "ZOLPIDEM"])
    field = "patient.drug.activesubstance.activesubstancename.exact"
    assert s == f'({field}:"ZOLPIDEM TARTRATE" OR {field}:"ZOLPIDEM")'
    # backslash separating combination substances must be escaped inside the phrase
    combo = drug_search_exact([f"SACUBITRIL{BS}VALSARTAN"])
    assert combo == f'({field}:"SACUBITRIL{BS}{BS}VALSARTAN")'


def test_pt_total_uses_word_search_for_caret_terms() -> None:
    from medsignal.signals.faers import pt_total

    class Stub:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str | None]] = []

        def total(self, endpoint: str, search: str | None = None) -> int:
            self.calls.append(("total", search))
            return 7

        def count(self, endpoint: str, field_name: str, search: str | None = None) -> list:  # type: ignore[type-arg]
            self.calls.append(("count", search))
            return [("ADDISON^S DISEASE", 1005), ("FATIGUE", 147)]

    stub = Stub()
    assert pt_total(stub, "NAUSEA") == 7  # type: ignore[arg-type]
    assert pt_total(stub, "ADDISON^S DISEASE") == 1005  # type: ignore[arg-type]
    assert stub.calls[1] == (
        "count",
        "patient.reaction.reactionmeddrapt:(ADDISON AND DISEASE)",
    )
    assert pt_total(stub, "ADDISON'S DISEASE") == 1005  # type: ignore[arg-type]
