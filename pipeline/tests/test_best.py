"""Best spots this week (best.py): the per-level ranking, the checked-beginner rule, and the
level cut-offs staying equal to the web's."""

import re
from datetime import UTC, datetime
from pathlib import Path

from rosa_pipeline.best import LEVEL_FROM_M, rank, slot_level
from rosa_pipeline.spots import beginner_checked

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 4, 0, 0, tzinfo=UTC)


def payload(sid: str, region: str, slots: list[tuple[str, float, int]], **spot) -> dict:
    """A payload at Tel Aviv's latitude (daylight ~06-17 local in December): slots are
    (local ISO time, h_mid, rating)."""
    return {
        "spot": {
            "id": sid,
            "name": sid.title(),
            "region": region,
            "lat": 32.08,
            "lon": 34.77,
            "timezone": "Asia/Jerusalem",
            "break_type": "beach",
            **spot,
        },
        "days": [{"date": f"2026-12-{d:02d}", "confidence_score": 0.8} for d in range(4, 20)],
        "hours": [
            {"t": t, "h": [h - 0.1, h + 0.1], "h_mid": h, "rating": r, "bucket": "GOOD"}
            for t, h, r in slots
        ],
    }


def test_slot_level_follows_the_cutoffs_and_the_floor():
    assert slot_level(0.5, 0) == 0
    assert slot_level(1.0, 0) == 1
    assert slot_level(2.0, 0) == 2
    assert slot_level(3.2, 0) == 3
    assert slot_level(0.5, 1) == 1  # a reef is never a Beginner wave


def test_cutoffs_match_the_web():
    src = (ROOT / "web/src/spotFacts.ts").read_text(encoding="utf-8")
    m = re.search(r"const LEVEL_FROM_M = \[([^\]]+)\]", src)
    assert m, "LEVEL_FROM_M not found in web/src/spotFacts.ts"
    assert tuple(float(x) for x in m.group(1).split(",")) == LEVEL_FROM_M


def test_rank_puts_each_spot_on_the_level_of_its_best_slot():
    p = payload(
        "a", "R1", [("2026-12-05T09:00+02:00", 0.6, 80), ("2026-12-06T09:00+02:00", 2.0, 90)]
    )
    out = rank([p], {"a"}, NOW)["levels"]
    assert [s["id"] for s in out["beginner"]["spots"]] == ["a"]
    assert out["beginner"]["spots"][0]["date"] == "2026-12-05"
    assert out["expert"]["spots"][0]["rating"] == 90
    assert out["intermediate"]["spots"] == [] and out["pro"]["spots"] == []


def test_rank_skips_night_past_late_and_weak_slots():
    p = payload(
        "a",
        "R1",
        [
            ("2026-12-05T02:00+02:00", 0.6, 99),  # night
            ("2026-12-03T09:00+02:00", 0.6, 99),  # past
            ("2026-12-12T09:00+02:00", 0.6, 99),  # day 9: past the week
            ("2026-12-05T12:00+02:00", 0.6, 40),  # below Good
        ],
    )
    assert rank([p], {"a"}, NOW)["levels"]["beginner"]["spots"] == []


def test_beginner_takes_only_checked_spots_and_one_per_region():
    slots = [("2026-12-05T09:00+02:00", 0.6, 100)]
    ps = [payload("a", "R1", slots), payload("b", "R1", slots), payload("c", "R2", slots)]
    out = rank(ps, {"a", "b"}, NOW)["levels"]["beginner"]
    assert [s["id"] for s in out["spots"]] == ["a"]  # c unchecked, b shares a's region
    assert out["ties"] == 2


def test_ties_break_on_the_weeks_good_slots():
    one = [("2026-12-05T09:00+02:00", 1.2, 100)]
    two = [*one, ("2026-12-06T09:00+02:00", 1.2, 60)]
    out = rank([payload("a", "R1", one), payload("b", "R2", two)], set(), NOW)["levels"]
    assert [s["id"] for s in out["intermediate"]["spots"]] == ["b", "a"]
    assert out["intermediate"]["ties"] == 2


def test_beginner_checked_reads_the_spots_own_row(tmp_path: Path):
    (tmp_path / "x.yaml").write_text(
        """
defaults: &d
  break_type: beach
spots:
  - { id: own, break_type: beach, <<: *d }
  - { id: inherited, <<: *d }
  - { id: reef, break_type: reef, <<: *d }
  - { id: hazard, break_type: beach, level: [intermediate, expert], hazards: "Rocks", <<: *d }
""",
        encoding="utf-8",
    )
    assert beginner_checked(tmp_path) == {"own"}
