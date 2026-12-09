from v9.render import render


def test_every_site_is_listed_even_without_argument_information():
    parameter = {
        "id": "p1", "file": "source",
        "sites": [
            {"line": 12, "observations": [{"kind": "value"}]},
            {"line": 21, "observations": [{"kind": "external-argument", "operands": [
                {"explicit_argument_index": 3}, {"explicit_argument_index": 0}]}]}],
    }
    text = render("Review", {"parameters": [parameter]})
    assert "行 12：value" in text and "行 21：external-argument 实参 0、3" in text
    assert text.index("行 12") < text.index("行 21")


def test_renderer_reads_no_labels_answers_or_contract_names():
    p = {"id": "p1", "file": "source", "sites": [{"line": 1, "observations": [{"kind": "value"}]}]}
    neutral = {"parameters": [p]}
    labelled = {**neutral, "gt": "secret", "previous": "confirmed", "entry": "hidden"}
    assert render("Review", neutral) == render("Review", labelled)
