from medsignal.signals.faers import drug_search_exact, ingredient_parts, matches_ingredient


def test_matches_single_ingredient_with_salts_and_forms() -> None:
    parts = ingredient_parts("estradiol")
    assert matches_ingredient("ESTRADIOL", parts)
    assert matches_ingredient("ESTRADIOL GEL 0.1%", parts)
    assert matches_ingredient("ESTRADIOL,", parts)
    assert not matches_ingredient("DROSPIRENONE AND ETHINYL ESTRADIOL", parts)
    assert not matches_ingredient("ETHINYL ESTRADIOL", parts)  # different ingredient
    assert not matches_ingredient("GABAPENTIN", parts)  # co-medication on the same reports
    assert not matches_ingredient("ESTRADIOLX", parts)


def test_matches_combination_in_any_order() -> None:
    parts = ingredient_parts("ethinyl estradiol / norgestimate")
    assert matches_ingredient("NORGESTIMATE AND ETHINYL ESTRADIOL", parts)
    assert not matches_ingredient("NORGESTIMATE", parts)
    assert not matches_ingredient("LEVONORGESTREL AND ETHINYL ESTRADIOL", parts)


def test_drug_search_keeps_case_of_exact_values() -> None:
    s = drug_search_exact(["ZOLPIDEM TARTRATE", "ZOLPIDEM"])
    assert s == (
        '(patient.drug.openfda.generic_name.exact:"ZOLPIDEM TARTRATE" OR '
        'patient.drug.openfda.generic_name.exact:"ZOLPIDEM")'
    )
