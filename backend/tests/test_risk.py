"""Risk rules, working days and container packing. Pure functions: no database needed."""

from datetime import date

import pytest

from app.reports import _pack
from app.risk import assess
from app.workdays import add_workdays, workdays_between

STAGES = [("cutting", "Cutting", 3), ("carving", "Carving", 5), ("polishing", "Polishing", 4),
          ("finishing", "Finishing", 3), ("qc", "QC", 1), ("packing", "Packing", 2)]
TODAY = date(2026, 11, 20)  # a Friday


def order(stage, started, ship_by, status="in_production", qc=None, issues=()):
    return {"id": "X", "status": status, "ship_by": ship_by,
            "log": [] if stage is None else [{"stage_code": stage, "started_on": started,
                                              "completed_on": None, "qc_passed": qc}],
            "open_issues": [{"description": d, "raised_on": TODAY} for d in issues]}


def codes(risk):
    return {f.code for f in risk.flags}


def test_workdays_skip_sundays():
    assert workdays_between(date(2026, 11, 21), date(2026, 11, 23)) == 1   # Sat -> Mon: Sunday off
    assert add_workdays(date(2026, 11, 21), 1) == date(2026, 11, 23)
    assert workdays_between(TODAY, TODAY) == 0
    assert workdays_between(date(2026, 11, 23), TODAY) == -2


def test_on_track_order_is_low_risk():
    r = assess(order("carving", TODAY, add_workdays(TODAY, 30)), STAGES, TODAY)
    assert r.level == "low" and r.flags == []
    # 5 carving days left + 4 + 3 + 1 + 2 later = 15 needed, 30 available
    assert r.slack_days == 15


def test_slack_arithmetic_and_will_miss_cutoff():
    # 9 working days into polishing (normal 4): at least 1 day left + 3 + 1 + 2 = 7 needed; only 6 available.
    started = date(2026, 11, 9)
    assert workdays_between(started, TODAY) == 10
    r = assess(order("polishing", started, add_workdays(TODAY, 6)), STAGES, TODAY)
    assert r.slack_days == -1 and r.level == "high"
    assert {"stage_overdue", "will_miss_cutoff"} <= codes(r)


def test_stage_overdue_is_medium_until_double_the_normal_time():
    medium = assess(order("polishing", date(2026, 11, 14),
                          add_workdays(TODAY, 30)), STAGES, TODAY)
    assert workdays_between(date(2026, 11, 14), TODAY) == 5
    assert medium.level == "medium" and codes(medium) == {"stage_overdue"}
    high = assess(order("polishing", date(2026, 11, 12), add_workdays(TODAY, 30)), STAGES, TODAY)
    assert workdays_between(date(2026, 11, 12), TODAY) == 7 and high.level == "medium"
    high = assess(order("polishing", date(2026, 11, 11), add_workdays(TODAY, 30)), STAGES, TODAY)
    assert workdays_between(date(2026, 11, 11), TODAY) == 8 and high.level == "high"


def test_tight_schedule():
    # packing just started: 2 days needed, 3 available -> 1 day of slack
    r = assess(order("packing", TODAY, add_workdays(TODAY, 3)), STAGES, TODAY)
    assert r.slack_days == 1 and codes(r) == {"tight_schedule"} and r.level == "medium"


def test_failed_qc_adds_rework_time():
    r = assess(order("qc", TODAY, add_workdays(TODAY, 7), qc=False), STAGES, TODAY)
    assert "qc_failed" in codes(r) and r.level == "high"
    assert r.slack_days == 7 - (3 + 1 + 2)     # finishing + qc + packing again


def test_material_issue_is_urgent_close_to_cutoff():
    far = assess(order("cutting", TODAY, add_workdays(TODAY, 40), issues=["Brass fittings late"]), STAGES, TODAY)
    near = assess(order("packing", TODAY, add_workdays(TODAY, 8), issues=["Cartons late"]), STAGES, TODAY)
    assert far.level == "medium" and near.level == "high"
    assert "Brass fittings late" in far.flags[0].reason


def test_packed_order_past_cutoff_missed_its_vessel():
    r = assess(order(None, None, date(2026, 11, 17), status="ready"), STAGES, TODAY)
    assert codes(r) == {"missed_cutoff"} and r.level == "high"


def test_packed_order_before_cutoff_is_fine():
    r = assess(order(None, None, add_workdays(TODAY, 2), status="ready"), STAGES, TODAY)
    assert r.level == "low" and r.flags == []


def test_every_flag_has_a_reason_and_an_action():
    r = assess(order("qc", date(2026, 11, 2), add_workdays(TODAY, 2), qc=False, issues=["x"]), STAGES, TODAY)
    assert r.flags and all(f.reason and f.action for f in r.flags)


@pytest.mark.parametrize("volumes, expected", [
    ([10], ["20ft"]),                     # fits the smallest container
    ([20, 25], ["40ft"]),                 # 45 CBM together -> one 40ft instead of two 20ft
    ([60], ["40ft HC"]),
    ([30, 30, 30], ["40ft HC", "40ft"]),  # 60 + 30 (30 is over the 28 CBM of a 20ft)
    ([150], ["40ft HC", "40ft HC", "20ft"]),  # larger than one container
])
def test_container_packing(volumes, expected):
    assert [c["type"] for c in _pack(volumes)] == expected
