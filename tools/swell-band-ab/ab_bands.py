"""Same-input A/B of the partition check (spectral.reconcile_partitions) at the buoys.

The check scales GFS-Wave's long partitions toward ECMWF's period-banded heights. Whether
that helps is a question a buoy can answer: NDBC publishes the measured spectrum, so the
measured height of the 10-12 s, 12-14 s ... waves is known at every spectral station.

    fetch <dir> <from> <to>   both models' 12 h forecast at every registered buoy, four
                              valid times a day (YYYY-MM-DD, inclusive) -> <dir>/models.jsonl.
                              Public archives: NOAA's AWS GFS mirror, ECMWF open data on GCS.
                              Resumable: a valid time already in the file is skipped.
    footprint <valid>         what a setting would move in the FLEET: both models at every
                              spot's sea point for one valid time (YYYY-MM-DDTHH, a 6 h
                              step), the shipped samplers, and how far each spot's biggest
                              partition would be scaled under each candidate.
    score <dir>               measured band heights (NDBC realtime2 spectra, ~45 days,
                              cached in <dir>/spectra) against GFS-Wave's partitions as
                              they ship, ECMWF's bands, and each candidate setting.

The model side goes through the SHIPPED parsers and the shipped check, so what is scored
is what `run` would hold. docs/CALIBRATION.md 2026-12-07 is the first use.
"""

from __future__ import annotations

import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

BUOYS_DIR = Path("data/buoys")
GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
ECMWF = "https://storage.googleapis.com/ecmwf-open-data"
LEAD_H = 12
WORKERS = 3  # one GFS-Wave step decodes to ~400 MB of fields
MATCH_MIN = 45  # a spectrum within this of the valid time is that hour's truth
# (ECMWF weight, down only) - the candidates; (0, -) is what ships today
CANDIDATES = ((0.5, True), (0.5, False), (1.0, True), (1.0, False))


def _valid_times(start: str, end: str) -> list[datetime]:
    t = datetime.fromisoformat(start).replace(tzinfo=UTC)
    stop = datetime.fromisoformat(end).replace(tzinfo=UTC) + timedelta(hours=18)
    out = []
    while t <= stop:
        out.append(t)
        t += timedelta(hours=6)
    # 00Z and 12Z first: a run cut short still spans the whole period
    return sorted(out, key=lambda v: (v.hour % 12 != 0, v))


def _one(client, valid: datetime, points: list[tuple[float, float]], aims=None) -> dict:
    from rosa_pipeline import blend, ecmwf

    cyc = valid - timedelta(hours=LEAD_H)
    url = (
        f"{GFS}/gfs.{cyc:%Y%m%d}/{cyc:%H}/wave/gridded/"
        f"gfswave.t{cyc:%H}z.global.0p25.f{LEAD_H:03d}.grib2"
    )
    idx = client.get(url + ".idx")
    idx.raise_for_status()
    start = next(
        int(line.split(":")[1]) for line in idx.text.splitlines() if ":HTSGW:" in line
    )
    body = client.get(url, headers={"Range": f"bytes={start}-"})
    body.raise_for_status()
    kw = {"aims": aims} if aims is not None else {}
    gfs = blend.parse_gfs_full(body.content, points, valid, **kw)

    ecyc = cyc.replace(hour=cyc.hour // 12 * 12)
    step = int((valid - ecyc).total_seconds() // 3600)
    stem = f"{ECMWF}/{ecyc:%Y%m%d}/{ecyc:%H}z/ifs/0p25/wave/{ecyc:%Y%m%d%H%M%S}-{step}h-wave-fc"
    eidx = client.get(stem + ".index")
    eidx.raise_for_status()
    spans = ecmwf.coalesce(ecmwf.parse_index(eidx.text, ecmwf.DEFAULT_PARAMS))
    blob = b""
    for a, b in spans:
        part = client.get(stem + ".grib2", headers={"Range": f"bytes={a}-{b}"})
        part.raise_for_status()
        blob += part.content
    seas = ecmwf.parse_grib_points(blob, points, valid, **kw)
    return {
        "valid": valid.isoformat(timespec="minutes"),
        "gfs": [g.fields if g else None for g in gfs],
        "ecmwf": [
            None
            if s is None
            else {
                "swh": s.swh,
                "pp1d": s.pp1d,
                "mwp": s.mwp,
                "mp2": s.mp2,
                "bands": dict(s.bands),
            }
            for s in seas
        ],
    }


def fetch(out: Path, start: str, end: str) -> None:
    import httpx
    from rosa_pipeline.buoys import load_buoys

    buoys = list(load_buoys(BUOYS_DIR).values())
    points = [(b.lat, b.lon) for b in buoys]
    out.mkdir(parents=True, exist_ok=True)
    path = out / "models.jsonl"
    done = set()
    if path.exists():
        done = {
            json.loads(line)["valid"] for line in path.read_text().splitlines() if line
        }
    todo = [
        v
        for v in _valid_times(start, end)
        if v.isoformat(timespec="minutes") not in done
    ]
    print(f"{len(todo)} valid times to fetch, {len(done)} already there", flush=True)
    with httpx.Client(timeout=180.0, follow_redirects=True) as client:

        def task(valid: datetime) -> dict | None:
            for attempt in range(3):
                try:
                    return _one(client, valid, points)
                except (
                    httpx.HTTPError,
                    ValueError,
                    StopIteration,
                ) as e:  # one bad step
                    if attempt == 2:
                        print(
                            f"skip {valid:%m-%d %HZ}: {type(e).__name__} {e}",
                            flush=True,
                        )
            return None

        with ThreadPoolExecutor(WORKERS) as pool, path.open("a") as f:
            for n, row in enumerate(pool.map(task, todo), 1):
                if row is None:
                    continue
                row["buoys"] = [b.id for b in buoys]
                f.write(json.dumps(row) + "\n")
                f.flush()
                if n % 10 == 0:
                    print(f"{n}/{len(todo)}", flush=True)
    print("done", flush=True)


def _partitions(fields: dict) -> tuple:
    from rosa_pipeline.blend import drop_duplicate_windsea
    from rosa_pipeline.models import SwellPartition

    fields = drop_duplicate_windsea(fields)
    out = []
    for prefix, kind in (
        ("windsea", "wind"),
        ("swell1", "swell"),
        ("swell2", "swell"),
        ("swell3", "swell"),
    ):
        h, p, d = (fields.get(f"{prefix}_{k}") for k in ("h", "p", "d"))
        if h and p and d is not None:
            out.append(SwellPartition(h, p, d, kind=kind))
    return tuple(out)


def _spectra(out: Path, buoy) -> list:
    """The station's measured spectra, from the cache or NDBC ([] for a met-only station)."""
    import httpx
    from rosa_pipeline.observe import NDBC_REALTIME
    from rosa_pipeline.spectra import parse_spectra

    cache = out / "spectra" / f"{buoy.id}.data_spec"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        try:
            resp = httpx.get(f"{NDBC_REALTIME}/{buoy.id}.data_spec", timeout=60.0)
            cache.write_text(resp.text if resp.status_code == 200 else "")
        except httpx.HTTPError:
            return []
    return parse_spectra(cache.read_text(), "", buoy.id)


class _Tally:
    def __init__(self) -> None:
        self.n = 0
        self.err = 0.0
        self.abs = 0.0
        self.sq = 0.0

    def add(self, model: float, truth: float) -> None:
        self.n += 1
        self.err += model - truth
        self.abs += abs(model - truth)
        self.sq += (model - truth) ** 2

    def line(self) -> str:
        if not self.n:
            return "      -      -      -"
        return f"{self.err / self.n:+7.3f}{self.abs / self.n:7.3f}{math.sqrt(self.sq / self.n):7.3f}"


def score(out: Path) -> None:
    from bisect import bisect_left

    from rosa_pipeline.buoys import load_buoys
    from rosa_pipeline.models import SpectralSea
    from rosa_pipeline.spectra import band_height
    from rosa_pipeline.spectral import BANDS, implied_band_energy, reconcile_partitions

    buoys = load_buoys(BUOYS_DIR)
    truth: dict[str, tuple[list, list]] = {}
    for b in buoys.values():
        specs = _spectra(out, b)
        if specs:
            truth[b.id] = ([s.time for s in specs], specs)
    print(
        f"{len(truth)} of {len(buoys)} buoys publish spectra: {' '.join(sorted(truth))}"
    )

    names = ["ships today", "ECMWF bands"] + [
        f"w={w:g} {'down' if d else 'both'}" for w, d in CANDIDATES
    ]
    groups = [f"{lo:g}-{hi:g} s" for _, lo, hi in BANDS[:4]] + [">= 10 s", "8-10 s"]
    # all pairs / GFS-Wave at least twice ECMWF in the band (the Lazy Left class) / the reverse
    cases = (
        "all hours",
        "GFS-Wave >= 2x ECMWF, >= 0.3 m",
        "ECMWF >= 2x GFS-Wave, >= 0.3 m",
    )
    tallies = {c: {g: {n: _Tally() for n in names} for g in groups} for c in cases}
    pairs = 0
    for line in (out / "models.jsonl").read_text().splitlines():
        row = json.loads(line)
        valid = datetime.fromisoformat(row["valid"])
        for bid, gfs, ec in zip(row["buoys"], row["gfs"], row["ecmwf"], strict=True):
            if bid not in truth or not gfs or not ec or len(ec["bands"]) < len(BANDS):
                continue
            times, specs = truth[bid]
            i = bisect_left(times, valid)
            near = [j for j in (i - 1, i) if 0 <= j < len(times)]
            if not near:
                continue
            j = min(near, key=lambda k: abs(times[k] - valid))
            if abs(times[j] - valid) > timedelta(minutes=MATCH_MIN):
                continue
            spec = specs[j]
            parts = _partitions(gfs)
            if not parts:
                continue
            pairs += 1
            sea = SpectralSea(
                time=valid, swh=ec["swh"], bands=tuple(ec["bands"].items())
            )
            measured = [band_height(spec, lo, hi) for _, lo, hi in BANDS]
            ecmwf_h = [ec["bands"][name] for name, _, _ in BANDS]
            sets = {"ships today": parts}
            for (w, d), name in zip(CANDIDATES, names[2:], strict=True):
                sets[name] = reconcile_partitions(parts, sea, w, d)
            implied = {
                n: [math.sqrt(e) for e in implied_band_energy(p)]
                for n, p in sets.items()
            }
            implied["ECMWF bands"] = ecmwf_h

            def total(hs: list[float]) -> float:
                return math.sqrt(sum(h * h for h in hs))

            base, ech = implied["ships today"], ecmwf_h
            for g, (m_val, picks) in zip(
                groups,
                [(measured[b], lambda hs, b=b: hs[b]) for b in range(4)]
                + [(total(measured), total)],
                strict=False,
            ):
                gfs_v, ec_v = picks(base), picks(ech)
                which = ["all hours"]
                if gfs_v >= 0.3 and gfs_v >= 2.0 * ec_v:
                    which.append(cases[1])
                if ec_v >= 0.3 and ec_v >= 2.0 * gfs_v:
                    which.append(cases[2])
                for c in which:
                    for n in names:
                        tallies[c][g][n].add(picks(implied[n]), m_val)
            # 8-10 s: no ECMWF band - what scaling the WHOLE partition does below 10 s.
            # A partition's share there = 1 - its banded shares - its share shorter than 8 s,
            # read off the same shape at a period shifted by the band ratio (10/8).
            m8 = band_height(spec, 8.0, 10.0)
            for n, p in sets.items():
                e8 = 0.0
                for q in p:
                    from rosa_pipeline.spectral import _partition_period, band_shares

                    t = _partition_period(q)
                    above10 = sum(band_shares(t))
                    above8 = sum(band_shares(t * 1.25))  # scale invariance of the shape
                    e8 += q.height_m**2 * max(0.0, above8 - above10)
                tallies["all hours"]["8-10 s"][n].add(math.sqrt(e8), m8)
    print(f"{pairs} buoy-hours paired with a measured spectrum")
    print(
        "height of the waves in each period band, model minus measured (m): bias / MAE / RMSE"
    )
    for c in cases:
        print(f"\n== {c}")
        print(f"{'band':10}{'n':>6}  " + "".join(f"{n:>21}" for n in names))
        for g in groups:
            row = tallies[c][g]
            if not row[names[0]].n:
                continue
            skip = {"ECMWF bands"} if g == "8-10 s" else set()
            print(
                f"{g:10}{row[names[0]].n:6d}  "
                + "".join(
                    ("      -      -      -" if n in skip else row[n].line())
                    for n in names
                )
            )


def footprint(valid_s: str) -> None:
    import httpx
    from rosa_pipeline import spots
    from rosa_pipeline.geo import Seaward
    from rosa_pipeline.models import SpectralSea
    from rosa_pipeline.spectral import reconcile_partitions

    valid = datetime.fromisoformat(valid_s).replace(tzinfo=UTC)
    groups: dict[tuple[float, float], list] = {}
    for s in spots.load_spots(Path("data/spots")).values():
        groups.setdefault(s.offshore_point, []).append(s)
    pts = list(groups)
    aims = {
        p: Seaward(g[0].lat, g[0].lon, g[0].shore_normal) for p, g in groups.items()
    }
    with httpx.Client(timeout=180.0, follow_redirects=True) as client:
        row = _one(client, valid, pts, aims)
    n_spots = sum(len(g) for g in groups.values())
    print(
        f"{valid:%Y-%m-%d %HZ} (12 h forecast): {n_spots} spots at {len(pts)} sea points"
    )
    for w, down in CANDIDATES:
        cuts: list[
            tuple[float, str, float, float]
        ] = []  # factor on the biggest partition
        judged = 0
        for p, gfs, ec in zip(pts, row["gfs"], row["ecmwf"], strict=True):
            if not gfs or not ec or len(ec["bands"]) < 6:
                continue
            parts = _partitions(gfs)
            if not parts:
                continue
            sea = SpectralSea(
                time=valid, swh=ec["swh"], bands=tuple(ec["bands"].items())
            )
            new = reconcile_partitions(parts, sea, w, down)
            big = max(range(len(parts)), key=lambda i: parts[i].height_m)
            f = new[big].height_m / parts[big].height_m
            for s in groups[p]:
                judged += 1
                cuts.append((f, s.id, parts[big].height_m, new[big].height_m))
        cuts.sort()

        def share(t, cuts=cuts, judged=judged) -> float:
            return 100.0 * sum(1 for c in cuts if t(c[0])) / judged

        print(
            f"w={w:g} {'down' if down else 'both'}: {judged} spots with both models | "
            f"biggest partition lowered >5% at {share(lambda f: f < 0.95):.1f}%, "
            f">20% at {share(lambda f: f < 0.8):.1f}%, >40% at {share(lambda f: f < 0.6):.1f}% | "
            f"raised >5% at {share(lambda f: f > 1.05):.1f}%, >20% at {share(lambda f: f > 1.2):.1f}%"
        )
        print(
            "   most lowered: "
            + ", ".join(f"{i} {a:.2f}->{b:.2f} m" for _, i, a, b in cuts[:6])
        )


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[0] == "fetch":
        fetch(Path(argv[1]), argv[2], argv[3])
    elif len(argv) == 2 and argv[0] == "footprint":
        footprint(argv[1])
    elif len(argv) == 2 and argv[0] == "score":
        score(Path(argv[1]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
