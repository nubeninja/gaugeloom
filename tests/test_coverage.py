"""What is alarmed today, as opposed to what a gaugeloom design would watch."""

import pytest
from conftest import ARCHS, FIXTURES, FORMATS
from gaugeloom import design, facts, inventory, questions


def _review(arch, fmt, keep_alarms):
    """The inventory, and the `coverage` that step 2 of commands/review.md reports gaps from."""
    inv = inventory.build_inventory([FIXTURES / arch / FORMATS[fmt]], fmt="opentofu" if fmt == "opentofu" else None)
    if not keep_alarms:
        inv["existing_alarms"] = []
    known = facts.compute(inv)
    known["tier2_suggestion_count"] = len(design.tier2_candidates(inv, design.load_map()))
    answers = questions.answers_template(questions.select(known))
    return inv, design.design(inv, answers)["coverage"]


@pytest.mark.parametrize("keep_alarms", [False, True], ids=["no-alarms", "alarms-as-written"])
@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("arch", ARCHS)
def test_review_calls_a_resource_monitored_only_if_an_alarm_watches_it_today(arch, fmt, keep_alarms):
    inv, coverage = _review(arch, fmt, keep_alarms)
    targets = {t for a in inv["existing_alarms"] for t in a["targets"]}
    alarmed = {r["label"] for r in inv["resources"] if r["id"] in targets}
    wrong = sorted({m["resource"] for m in coverage["monitored"]} - alarmed)
    assert not wrong, f"{len(wrong)} resources reported as monitored with no alarm today: {', '.join(wrong)}"
