#!/usr/bin/env python3
"""Bulk sat-verify: named OSM beaches -> z16 tiles -> Claude Opus 5.5 judge (Batch API).

The 2026-11-30 calibration (246 past human verdicts, 123 keep / 123 drop, same prompt and
tile as here) put Opus 5.5 at 42 keeps with confidence >= 0.9 and 1 of them bad, so only
`keep` at >= ACCEPT_CONF is auto-accepted; everything else goes to the usual agent / human
read. Stages, all resumable under work/bulk/:

  candidates  named beacons (work/<region>/beacons.json) > 1.5 km from every DB spot,
              <= 500 m from a bathy-kept coastline point (open, shelved coast), deduped
              at 1.5 km (an OSM surf tag wins), > 300 m from anything already judged in
              a candidates*.json -> candidates.json (copy the last one aside first)
  render      ESRI crosshair tiles for every candidate without one -> tiles/<id>.png
  submit      one Batch API request per rendered, unjudged tile -> batches.json
  collect     finished batches -> judge.json {id: {verdict, confidence, reason}}
  accept      keep >= ACCEPT_CONF -> accepted.json, grouped by region

Needs ANTHROPIC_API_KEY. Run with tools/spot-seed/.venv/bin/python (+ `anthropic`, `pillow`).
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seed import SPOTS, WORK, load_existing, slug  # noqa: E402

BULK = WORK / "bulk"
MODEL = "claude-opus-5-5"
ACCEPT_CONF = 0.9
FAR_FROM_DB_KM = 1.5
NEAR_COAST_KM = 0.5
DEDUP_KM = 1.5

SYSTEM = """You verify surf-spot pins for a surf forecast app.
You get one satellite tile (about 640 m wide at the equator, north up). The red crosshair at the centre is the candidate pin. The label at the top is the candidate's name and coordinates.

KEEP only if the crosshair sits at the water's edge of surfable coast: a beach, reef, point or jetty break that ocean swell can reach.
DROP if any of these: the pin is inland (town, hills, fields, houses, dunes far from the water); the pin is out in open water away from any shore; the water at the pin is sheltered from ocean swell (harbour, marina, enclosed bay corner with moored boats, lagoon behind a continuous reef or breakwaters, lake, river); the pin is on an estuary or tidal mud/sand flats with no break; the coast is sheer cliff or rock with no break.
Judge only what the tile shows. Be strict: when the crosshair is not clearly on surfable coast, drop."""

SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["keep", "drop"]},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "confidence", "reason"],
    "additionalProperties": False,
}


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    dx = (a[1] - b[1]) * 111.32 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((a[0] - b[0]) * 110.57, dx)


class Grid:
    """0.05-deg bucket index; `near` checks the 3x3 neighbourhood (radius <= ~5 km)."""

    def __init__(self, pts: list[tuple[float, float]]) -> None:
        self.b: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
        for p in pts:
            self.add(p)

    def _k(self, p: tuple[float, float]) -> tuple[int, int]:
        return int(math.floor(p[0] / 0.05)), int(math.floor(p[1] / 0.05))

    def add(self, p: tuple[float, float]) -> None:
        self.b[self._k(p)].append(p)

    def near(self, p: tuple[float, float], r_km: float) -> bool:
        i, j = self._k(p)
        return any(
            km(p, q) <= r_km for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in self.b[(i + di, j + dj)]
        )


def regions() -> list[str]:
    return sorted(
        p.parent.name
        for p in WORK.glob("*/beacons.json")
        if (p.parent / "bathy.json").exists() and (SPOTS / f"{p.parent.name}.yaml").exists()
    )


def cmd_candidates() -> None:
    db = Grid([(s["lat"], s["lon"]) for f in SPOTS.glob("*.yaml") for s in load_existing(f.stem)])
    judged = _load("judge.json", {})
    seen = {c["id"]: c for f in sorted(BULK.glob("candidates*.json")) for c in json.loads(f.read_text())}
    done = Grid([(c["lat"], c["lon"]) for cid, c in seen.items() if cid in judged])
    taken = Grid([])
    ids: set[str] = set(judged)  # a judged id is never reused: judge.json and tiles/ are keyed by it
    out = []
    for region in regions():
        kept = json.loads((WORK / region / "bathy.json").read_text()).get("kept", [])
        coast = Grid([(k["lat"], k["lon"]) for k in kept])
        beacons = [b for b in json.loads((WORK / region / "beacons.json").read_text()) if b.get("name")]
        beacons.sort(key=lambda b: not b.get("surf"))  # surf-tagged first: they win the dedup
        for b in beacons:
            p = (b["lat"], b["lon"])
            if done.near(p, 0.3):  # judged in an earlier run (same beach, maybe another OSM node)
                continue
            if db.near(p, FAR_FROM_DB_KM) or taken.near(p, DEDUP_KM) or not coast.near(p, NEAR_COAST_KM):
                continue
            base = f"{region}--{slug(b['name'])}"
            cid, n = base, 2
            while cid in ids:
                cid, n = f"{base}-{n}", n + 1
            ids.add(cid)
            taken.add(p)
            out.append({"id": cid, "name": b["name"], "lat": b["lat"], "lon": b["lon"], "region": region,
                        "surf": bool(b.get("surf"))})
    BULK.mkdir(parents=True, exist_ok=True)
    (BULK / "candidates.json").write_text(json.dumps(out, ensure_ascii=False, indent=0))  # keep candidates-<run>.json copies
    print(f"{len(out)} candidates in {len({c['region'] for c in out})} regions")


def cmd_render(chunk: int, shard: str) -> None:
    from render import render_tiles

    tiles = BULK / "tiles"
    k, n = map(int, shard.split("/"))  # "k/n": this process takes every n-th candidate (~6 s a tile)
    cands = json.loads((BULK / "candidates.json").read_text())
    todo = [c for i, c in enumerate(cands) if i % n == k and not (tiles / f"{c['id']}.png").exists()]
    print(f"{len(todo)} tiles to render", file=sys.stderr)
    for i in range(0, len(todo), chunk):
        part = todo[i : i + chunk]
        render_tiles([{k: c[k] for k in ("id", "name", "lat", "lon")} for c in part], tiles, zoom=16)
        print(f"rendered {min(i + chunk, len(todo))}/{len(todo)}", file=sys.stderr, flush=True)


def _jpeg_b64(path: Path) -> str:
    from PIL import Image

    buf = io.BytesIO()
    Image.open(path).convert("RGB").save(buf, "JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode()


def _params(tile: Path) -> dict:
    return {
        "model": MODEL,
        "max_tokens": 4000,
        "system": SYSTEM,
        "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _jpeg_b64(tile)}},
            {"type": "text", "text": "Keep or drop this pin? Confidence 0-1 that your verdict is right."},
        ]}],
    }


def _load(name: str, default):
    p = BULK / name
    return json.loads(p.read_text()) if p.exists() else default


def cmd_submit(limit: int, per_batch: int) -> None:
    import anthropic

    client = anthropic.Anthropic()
    judged = _load("judge.json", {})
    batches = _load("batches.json", [])
    pending = {cid for b in batches if not b.get("collected") for cid in b["ids"]}
    todo = [
        c["id"] for c in json.loads((BULK / "candidates.json").read_text())
        if c["id"] not in judged and c["id"] not in pending and (BULK / "tiles" / f"{c['id']}.png").exists()
    ][:limit]
    for i in range(0, len(todo), per_batch):
        part = todo[i : i + per_batch]
        # custom_id is capped at 64 chars: index into the batch's own id list instead
        reqs = [{"custom_id": f"r{n}", "params": _params(BULK / "tiles" / f"{cid}.png")} for n, cid in enumerate(part)]
        b = client.messages.batches.create(requests=reqs)
        batches.append({"batch": b.id, "ids": part})
        (BULK / "batches.json").write_text(json.dumps(batches, indent=0))
        print(f"{b.id}: {len(part)} requests", flush=True)


def cmd_collect() -> bool:
    """True when every submitted batch has been collected."""
    import anthropic

    client = anthropic.Anthropic()
    judged = _load("judge.json", {})
    batches = _load("batches.json", [])
    cost = 0.0
    for b in batches:
        if b.get("collected"):
            continue
        st = client.messages.batches.retrieve(b["batch"])
        if st.processing_status != "ended":
            print(f"{b['batch']}: {st.processing_status} {st.request_counts}")
            continue
        for r in client.messages.batches.results(b["batch"]):
            cid = b["ids"][int(r.custom_id[1:])]
            msg = r.result.message if r.result.type == "succeeded" else None
            if msg is None or msg.stop_reason != "end_turn":
                continue  # left unjudged: the next submit retries it
            text = next((x.text for x in msg.content if x.type == "text"), "")
            judged[cid] = json.loads(text)
            cost += (msg.usage.input_tokens * 4.0 + msg.usage.output_tokens * 20.0) / 2e6  # batch = 50%
        b["collected"] = True
    (BULK / "judge.json").write_text(json.dumps(judged, ensure_ascii=False, indent=0))
    (BULK / "batches.json").write_text(json.dumps(batches, indent=0))
    keep = sum(v["verdict"] == "keep" and v["confidence"] >= ACCEPT_CONF for v in judged.values())
    print(f"judged {len(judged)}, auto-accept {keep}, this collect ~${cost:.2f}")
    return all(b.get("collected") for b in batches)


def cmd_accept() -> None:
    judged = _load("judge.json", {})
    by_region: dict[str, list] = defaultdict(list)
    for c in json.loads((BULK / "candidates.json").read_text()):
        v = judged.get(c["id"])
        if v and v["verdict"] == "keep" and v["confidence"] >= ACCEPT_CONF:
            by_region[c["region"]].append({**c, "judge": v})
    (BULK / "accepted.json").write_text(json.dumps(by_region, ensure_ascii=False, indent=1))
    print(f"{sum(map(len, by_region.values()))} accepted in {len(by_region)} regions")


def _latin(name: str) -> str:
    """The Latin-script part of an OSM name ("Plage Zemmouri شاطئ زموري" -> "Plage Zemmouri"),
    minus a bracketed note; '' when the name has no Latin script at all."""
    import unicodedata

    keep = "".join(ch for ch in name if ord(ch) < 0x250 or ch in "‘’ ")
    keep = re.sub(r"\(.*?\)", "", keep)
    keep = re.sub(r"\s+", " ", keep).strip(" -/,")
    return keep if any(unicodedata.category(c).startswith("L") for c in keep) else ""


def _fold(s: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _anchors(region: str) -> list[tuple[str, float]]:
    """[(anchor, swell-window centre)] for a region YAML's top-level anchor blocks."""
    import yaml

    text = (SPOTS / f"{region}.yaml").read_text()
    data = yaml.safe_load(text)
    out = []
    for key, anchor in re.findall(r"^([A-Za-z_][\w-]*):\s*&([\w-]+)", text, re.M):
        lo, hi = (data.get(key) or {}).get("swell_window", (0, 360))
        width = (hi - lo) % 360 or 360
        out.append((anchor, (lo + width / 2) % 360))
    return out


def cmd_prep(accepted: str) -> None:
    """accepted.json -> final.json (id, name, offshore_direction, anchor) + towns_in.json,
    holding back what cannot ship unread: no Latin-script name, or a DB spot sharing a name
    token within 5 km (a spelling variant / sub-spot, playbook section 3)."""
    from seed import norm_name

    acc = json.loads((BULK / accepted).read_text())
    db = [s | {"region": f.stem} for f in SPOTS.glob("*.yaml") for s in load_existing(f.stem)]
    ids = {s["id"] for s in db}
    final, held = [], {}
    for region, rows in sorted(acc.items()):
        kept = json.loads((WORK / region / "bathy.json").read_text())["kept"]
        anchors = _anchors(region)
        for c in rows:
            name = _latin(c["name"])
            if not name:
                held[c["id"]] = "no Latin-script name"
                continue
            p = (c["lat"], c["lon"])
            toks = set(norm_name(_fold(name)).split())
            twin = next((s for s in db if km(p, (s["lat"], s["lon"])) <= 5
                         and toks & set(norm_name(_fold(s["name"])).split())), None)
            if twin:
                held[c["id"]] = f"shares a name token with {twin['id']} within 5 km"
                continue
            k = min(kept, key=lambda q: km(p, (q["lat"], q["lon"])))
            sea = k["seaward"]
            anchor = min(anchors, key=lambda a: abs((a[1] - sea + 180) % 360 - 180))[0]
            sid = re.sub(r"[^a-z0-9]+", "-", _fold(name).lower()).strip("-")  # the DB's full-name ids
            if sid in ids:
                sid = f"{sid}-{region}"
            base, n = sid, 2
            while sid in ids:  # same name, same region, > 5 km apart: a different beach
                sid, n = f"{base}-{n}", n + 1
            ids.add(sid)
            db.append({"id": sid, "name": name, "lat": c["lat"], "lon": c["lon"], "region": region})
            final.append({"id": sid, "name": name, "lat": round(c["lat"], 4), "lon": round(c["lon"], 4),
                          "region": region, "anchor": anchor, "offshore_direction": k["offshore_direction"],
                          "coast_km": round(km(p, (k["lat"], k["lon"])), 2), "conf": c["judge"]["confidence"],
                          "surf": c["surf"]})
    (BULK / "final.json").write_text(json.dumps(final, ensure_ascii=False, indent=1))
    (BULK / "held.json").write_text(json.dumps(held, ensure_ascii=False, indent=1))
    (BULK / "towns_in.json").write_text(json.dumps(
        [{"id": f["id"], "name": f["name"], "region": _display(f["region"]), "lat": f["lat"], "lon": f["lon"]}
         for f in final], ensure_ascii=False))
    print(f"{len(final)} to emit, {len(held)} held back")


def _display(region: str) -> str:
    """towns.py keys its extracts by display name ("WA North")."""
    src = (Path(__file__).resolve().parent / "towns.py").read_text()
    keys = re.findall(r'^    "([^"]+)":', src, re.M)
    return next(k for k in keys if k.lower() == region.replace("-", " "))


def cmd_emit(note: str) -> None:
    """final.json + towns.json -> one sat-verified block appended to each region's YAML."""
    import datetime

    final = json.loads((BULK / "final.json").read_text())
    towns = json.loads((BULK / "towns.json").read_text())
    ov = json.loads((Path(__file__).resolve().parent / "town_overrides.json").read_text())
    stamp = datetime.date.today().isoformat()
    by_region = defaultdict(list)
    for f in final:
        by_region[f["region"]].append(f)
    for region, rows in sorted(by_region.items()):
        lines = []
        for f in sorted(rows, key=lambda f: -f["lat"]):
            t = ov.get(f["id"]) or (towns.get(f["id"]) or {}).get("town")
            if not t:
                raise SystemExit(f"no town for {f['id']} - add it to town_overrides.json")
            od = f["offshore_direction"]
            sea = (od + 180) % 360
            parts = [
                f"id: {f['id']}", f'name: "{f["name"]}"', f'town: "{t}"', f"lat: {f['lat']:.4f}",
                f"lon: {f['lon']:.4f}", f"offshore_direction: {od}",
                f"swell_window: [{round(sea - 65) % 360}, {round(sea + 65) % 360}]", "offshore_km: 5.0",
                f"<<: *{f['anchor']}",
            ]
            if not f["surf"]:  # a named natural=beach, whatever the region anchor's break_type
                parts.insert(-1, "break_type: beach")
            lines.append("  - { " + ", ".join(parts) + " }  # sat-verified " + stamp
                         + f" (osm-seeded, opus {f['conf']:.2f})")
        block = (
            f"\n  # ==== SEEDED {stamp} - {region}, {len(rows)} spots (bulk pass: OSM named beaches,\n"
            "  # © OpenStreetMap contributors, ODbL, > 1.5 km from every DB spot and <= 0.5 km from\n"
            "  # bathy-kept open coast). EVERY pin was rendered on ESRI imagery at z16 and judged by\n"
            f"  # {MODEL} (tools/spot-seed/bulk_judge.py); {note}\n"
            "  # offshore_direction is the nearest kept coastline point's shore normal; swell_window =\n"
            "  # seaward +/-65 deg, TODO calibrate; towns from OSM place nodes. North to south.\n"
            + "\n".join(lines) + "\n"
        )
        path = SPOTS / f"{region}.yaml"
        path.write_text(path.read_text().rstrip("\n") + "\n" + block)
        print(f"{region}: appended {len(lines)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["candidates", "render", "submit", "collect", "accept", "prep", "emit"])
    ap.add_argument("--limit", type=int, default=10**9)
    ap.add_argument("--chunk", type=int, default=200)
    ap.add_argument("--per-batch", type=int, default=500)  # 2000 JPEG tiles can pass the 256 MB batch cap
    ap.add_argument("--shard", default="0/1", help="render: k/n, run n processes in parallel")
    ap.add_argument("--accepted", default="accepted.json", help="prep: the accepted list to emit")
    ap.add_argument("--note", default=f"only keep >= {ACCEPT_CONF} entered.", help="emit: how they were judged")
    a = ap.parse_args()
    if a.stage == "candidates":
        cmd_candidates()
    elif a.stage == "render":
        cmd_render(a.chunk, a.shard)
    elif a.stage == "submit":
        cmd_submit(a.limit, a.per_batch)
    elif a.stage == "collect":
        sys.exit(0 if cmd_collect() else 3)
    elif a.stage == "accept":
        cmd_accept()
    elif a.stage == "prep":
        cmd_prep(a.accepted)
    else:
        cmd_emit(a.note)


if __name__ == "__main__":
    main()
