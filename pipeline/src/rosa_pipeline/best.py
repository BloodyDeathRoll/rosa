"""Best spots this week, by surfer level: the home page top section (docs/rosa-best-week-plan.md).

Read off the published payloads once a day (``rosa-pipeline best``, run by publish.sh when
``best.json`` is older than a day): for each level, the five spots worldwide whose best
daylight slot AT that level in the next 7 days rates highest. Pure: payloads in, one dict out.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import sun

from .models import LEVELS

# Surf height (m) where Intermediate, Expert and Pro start. A MIRROR of LEVEL_FROM_M in
# web/src/spotFacts.ts (the spot page's "Surfer level today"); test_best pins the two equal.
LEVEL_FROM_M = (1.0, 1.8, 3.0)
DAYS = 7
TOP = 5
GOOD = 50  # a slot must rate Good or better to put its spot on a list


def slot_level(h_mid: float, floor: int) -> int:
    """The surfer one slot asks for - the spot page's dayLevel rule, per slot."""
    return max(floor, sum(h_mid >= m for m in LEVEL_FROM_M))


def _floor(spot: dict) -> int:
    level = spot.get("level")
    if level:
        return int(level["range"][0])
    return 0 if spot["break_type"] == "beach" else 1


def _is_lit(spot: dict, t: datetime, day: str, tz: ZoneInfo) -> bool:
    """Dawn to dusk, as publish._daylight reads the day; polar days count every hour."""
    try:
        s = sun(Observer(spot["lat"], spot["lon"]), date=date.fromisoformat(day), tzinfo=tz)
    except ValueError:
        return True
    return s["dawn"] <= t <= s["dusk"]


def spot_candidates(payload: dict, now: datetime) -> dict[int, dict]:
    """Per level, this spot's best daylight slot at exactly that level over the next 7 days
    (future slots only), with how many Good-or-better slots it has at that level."""
    spot = payload["spot"]
    if not spot.get("break_type"):
        return {}
    tz = ZoneInfo(spot["timezone"])
    floor = _floor(spot)
    days = {d["date"]: d for d in payload["days"][:DAYS]}
    best: dict[int, dict] = {}
    for h in payload["hours"]:
        day = h["t"][:10]
        if day not in days:
            continue
        t = datetime.fromisoformat(h["t"])
        if t < now or not _is_lit(spot, t, day, tz):
            continue
        lv = slot_level(h["h_mid"], floor)
        c = best.setdefault(lv, {"top": h, "good": 0})
        c["good"] += h["rating"] >= GOOD
        if (h["rating"], h["h_mid"]) > (c["top"]["rating"], c["top"]["h_mid"]):
            c["top"] = h
    out = {}
    for lv, c in best.items():
        h = c["top"]
        if h["rating"] < GOOD:
            continue
        day = h["t"][:10]
        out[lv] = {
            "id": spot["id"],
            "name": spot["name"],
            "region": spot.get("region", ""),
            "lat": spot["lat"],
            "lon": spot["lon"],
            "tz": spot["timezone"],
            "date": day,
            "h": h["h"],
            "rating": h["rating"],
            "bucket": h["bucket"],
            "_good": c["good"],
            "_conf": days[day].get("confidence_score") or 0,
        }
    return out


def rank(payloads: Iterable[dict], beginner_ok: set[str], now: datetime) -> dict:
    """The four lists. Beginner takes only spots in ``beginner_ok`` (checked beaches);
    one spot per region so a list is never five neighbours; ``ties`` counts every spot
    whose score equals #1's (ratings top out at 100, so many do)."""
    cands: dict[int, list[dict]] = {i: [] for i in range(len(LEVELS))}
    for p in payloads:
        for lv, c in spot_candidates(p, now).items():
            if lv == 0 and c["id"] not in beginner_ok:
                continue
            cands[lv].append(c)
    levels = {}
    for lv, xs in cands.items():
        xs.sort(key=lambda c: (-c["rating"], -c["_good"], -c["_conf"], c["id"]))
        top, regions = [], set()
        for c in xs:
            if c["region"] in regions:
                continue
            regions.add(c["region"])
            top.append({k: v for k, v in c.items() if not k.startswith("_")})
            if len(top) == TOP:
                break
        ties = sum(c["rating"] == xs[0]["rating"] for c in xs) if xs else 0
        levels[LEVELS[lv]] = {"ties": ties, "spots": top}
    return {"generated_at": now.isoformat(timespec="seconds"), "days": DAYS, "levels": levels}
