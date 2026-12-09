"""Classification edits must remain readable after multiline repeated updates."""
import json
import re

import test_workbench as fixtures

wb = fixtures.wb


def test_attribute_writers_preserve_json_escapes_and_update_label():
    text = 'first line\nsecond line\\n literal \\1 and "quoted"'
    tag = wb.replace_json_attribute('<details data-legacy-json="{}">', {"reason": text})
    assert json.loads(wb.tag_attribute(tag, "data-legacy-json"))["reason"] == text
    field = wb.update_field('<p data-field="reason" data-legacy-json="&quot;old&quot;">old</p>', "reason", text)
    assert json.loads(wb.tag_attribute(field.split(">", 1)[0] + ">", "data-legacy-json")) == text
    block = wb.update_pattern_block('<div data-pattern-id="old" data-legacy-json="&quot;old&quot;"><h3>Old</h3><p>old</p></div>',
                                    "new", "New label", text)
    assert json.loads(wb.tag_attribute(block.split(">", 1)[0] + ">", "data-legacy-json")) == text
    assert '<h3>New label</h3>' in block


def test_old_literal_control_characters_are_rewritten_as_valid_json():
    tag = wb.replace_json_attribute('<details data-record-type="confirmation" data-legacy-json="{}">',
                                    {"reason": "old\nreason", "fixCommit": "keep"})
    source = tag.replace('\\n', '\n') + '<summary>Review</summary></details>'
    updated, before = wb.update_confirmation(source, "classified", "Summary", "new\nreason", "User decision")
    assert before["reason"] == "old\nreason"
    record = json.loads(wb.tag_attribute(updated.split(">", 1)[0] + ">", "data-legacy-json"))
    assert record["reason"] == "new\nreason" and record["fixCommit"] == "keep"


def test_repeated_classification_edits_keep_every_legacy_attribute_readable():
    dataset = fixtures.DatasetWorkbenchTests()
    dataset.setUp()
    try:
        source = (dataset.data / "test_cases/sample-1/description/index.html").read_text()
        for index in range(2):
            text = f'Reason {index}\nsecond line with literal \\n'
            source = wb.set_classification_html(source, "classified", ["authorization-enforcement-gap"],
                "Summary", text, "User decision", {"authorization-enforcement-gap": ("New category label", text)},
                {"authorization-enforcement-gap"})
            for opening in re.findall(r'<[^>]*\bdata-legacy-json\s*=\s*[^>]*>', source, re.I):
                json.loads(wb.tag_attribute(opening, "data-legacy-json"))
        assert '<h3>New category label</h3>' in source
    finally:
        dataset.tearDown()
