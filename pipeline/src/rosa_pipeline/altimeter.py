"""Satellite wave-height tracking: the model checked against the sea where no buoy floats.

The buoys behind skill.json sit off a few dozen coasts. Everywhere else a wrong model sea
reached the app unchecked - Lazy Left, 2026-12-07: "Epic" on a flat morning. The
altimeters showed GFS-Wave 0.54-0.58 m high on all four passes within 150 km of Sri
Lanka's south-east coast the day before, and 0.11 m LOW over the three days before that:
an error of the day, not a standing bias (docs/CALIBRATION.md 2026-12-07).

Satellite altimeters measure significant wave height along their ground track, worldwide,
several passes a day near any coast. Each run pairs every reading within ``NEAR_KM`` of a
spot with the GFS-Wave forecast a surfer was shown for that hour (``model``) and with
ECMWF's (``ecmwf``, the blend's other member; null where its file is missing), and appends
one row per (region, satellite pass) to ``data/verify/altimeter/<region>.jsonl``:

    {"valid": "<iso>", "sat": "s6a", "n": 35, "obs": 1.43, "model": 1.92, "ecmwf": 1.71,
     "km": 84, "lat": 5.36, "lon": 82.42, "run": "<iso>"}

Both members are kept so the record can say, region by region, which model is nearer the
sea - the blend weighs them 50/50 everywhere (docs/CALIBRATION.md 2026-12-07).

RECORDS ONLY. Nothing published reads it. A height correction learned from this record
moves published numbers, so it needs its own same-input A/B first (CLAUDE.md, "Tune knobs
only from...").

Both sources are public and need no credentials:

* **CMEMS WAVE_GLO_PHY_SWH_L3_NRT_014_001** - along-track Hs, one NetCDF4 per satellite per
  3 h window, on the Copernicus Marine public S3. Files are re-issued for up to ~12 h after
  their window closes (measured 2026-12-07), so a window is read once, ``SETTLE_H`` after it
  ends - the record runs a day behind, which a bias learned over weeks does not feel.
  Attribution is required once this shapes a published number (CMEMS licence).
* **NOAA GFS-Wave** on the AWS open-data mirror - the same files NOMADS serves, kept for
  years, so the record can be extended backwards (``--since``). Only the HTSGW message is
  fetched, by its ``.idx`` byte range (~0.4 MB a step).
* **ECMWF open data** on its Google Cloud mirror - data.ecmwf.int keeps only days, the
  mirror held every 00/12Z wave cycle of the year before 2026-12-07 (80 random cycles
  probed, none missing). Only ``swh`` is fetched (~0.8 MB a step, ~1.2 s on the VM).
"""

from __future__ import annotations

import io
import json
import re
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx
import numpy as np

from .archive import ArchiveStore
from .ecmwf import parse_index, pick_cycle
from .models import Spot

STAC = "https://stac.marine.copernicus.eu/metadata/WAVE_GLO_PHY_SWH_L3_NRT_014_001"
GFS_BUCKET = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
ECMWF_BUCKET = "https://storage.googleapis.com/ecmwf-open-data"
GFS_READY_H = 4  # a cycle fires this long after its GFS-Wave run (LEAD_H below)
ECMWF_STEP_H = 3  # ECMWF's native wave output step, to 144 h

NEAR_KM = 150.0  # a reading counts for a region within this of one of its spots
# The run a surfer was looking at: a cycle fires ~4 h after its GFS-Wave run and deploys
# ~3 h later, then serves for 6 h - so the forecast on screen is 12-18 h old.
LEAD_H = 12
WINDOW_H = 3  # one satellite file covers this long
SETTLE_H = 24  # read a window this long after it ends: its files have stopped changing
MAX_WINDOWS = 16  # a run catches up at most two days, so an outage never eats a cycle
MIN_READINGS = 5  # a pass shorter than this (~35 km of track) is not a row
PASS_GAP_S = 120.0  # a longer silence starts a new pass
KM_PER_DEG = 111.2
EPOCH_2000 = datetime(2000, 1, 1, tzinfo=UTC).timestamp()
STATE = "_state.json"

_NAME = re.compile(r"global_vavh_l3_rt_(.+?)_(\d{8}T\d{6})_\d{8}T\d{6}_\d{8}T\d{6}\.nc$")


def region_key(region: str) -> str:
    """The record's file name for a region ("Sri Lanka" -> "sri-lanka")."""
    return re.sub(r"[^a-z0-9]+", "-", region.lower()).strip("-")


def window_of(name: str) -> tuple[str, datetime] | None:
    """(satellite, window start) from a product file name; None for anything else."""
    m = _NAME.search(name)
    if not m:
        return None
    start = datetime.strptime(m.group(2), "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
    return m.group(1).split("_")[0], start


def window_start(t: datetime) -> datetime:
    """The start of the 3 h window holding ``t``."""
    return t.replace(hour=t.hour // WINDOW_H * WINDOW_H, minute=0, second=0, microsecond=0)


def forecast_run(valid: datetime) -> tuple[datetime, int]:
    """The GFS-Wave cycle and forecast step on screen at the hour ``valid``."""
    newest = valid - timedelta(hours=LEAD_H)
    cycle = newest.replace(hour=newest.hour // 6 * 6, minute=0, second=0, microsecond=0)
    return cycle, int((valid - cycle).total_seconds() // 3600)


def ecmwf_run(gfs_cycle: datetime, valid: datetime) -> tuple[datetime, int]:
    """The ECMWF cycle the same publish cycle showed beside ``gfs_cycle``, and its step
    nearest ``valid``. shortcut: the nearest 3-hourly step, up to 1.5 h off the pass; fine
    for a bias read over weeks, interpolate if the record is ever read hour by hour."""
    cycle = pick_cycle(gfs_cycle + timedelta(hours=GFS_READY_H))
    hours = (valid - cycle).total_seconds() / 3600.0
    return cycle, round(hours / ECMWF_STEP_H) * ECMWF_STEP_H


def hs_byte_range(idx: str) -> tuple[int, int | None]:
    """First and last byte of the HTSGW message, from a GRIB ``.idx`` listing."""
    lines = idx.splitlines()
    for i, line in enumerate(lines):
        field = line.split(":")
        if len(field) > 3 and field[3] == "HTSGW":
            last = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else None
            return int(field[1]), last
    raise ValueError("no HTSGW message in the index")


@dataclass(frozen=True, slots=True)
class Grid:
    """One model Hs field on a regular lat/lon grid; NaN over land."""

    hs: np.ndarray
    lat0: float
    dlat: float
    lon0: float
    dlon: float

    def at(self, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        """Hs at the nearest node of each point; NaN on land or off the grid."""
        ny, nx = self.hs.shape
        iy = np.rint((lat - self.lat0) / self.dlat).astype(int)
        ix = np.rint(((lon - self.lon0) % 360.0) / self.dlon).astype(int)
        if nx * self.dlon > 359.0:  # a global grid wraps at the seam
            ix %= nx
        inside = (iy >= 0) & (iy < ny) & (ix >= 0) & (ix < nx)
        out = np.full(lat.shape, np.nan, dtype=np.float32)
        out[inside] = self.hs[iy[inside], ix[inside]]
        return out


def decode_hs(grib: bytes) -> Grid:
    """The significant-wave-height field of a GFS-Wave GRIB. pygrib wants a file path."""
    import pygrib

    with tempfile.NamedTemporaryFile(suffix=".grib2") as tf:
        tf.write(grib)
        tf.flush()
        grbs = pygrib.open(tf.name)
        try:
            msg = next(m for m in grbs if m.shortName == "swh")
            lats, lons = msg.latlons()
            hs = np.ma.filled(msg.values.astype(np.float32), np.nan)
        finally:
            grbs.close()
    return Grid(
        hs=hs,
        lat0=float(lats[0, 0]),
        dlat=float(lats[1, 0] - lats[0, 0]),
        lon0=float(lons[0, 0]),
        dlon=float(lons[0, 1] - lons[0, 0]),
    )


def parse_l3(data: bytes) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(unix seconds, lat, lon in -180..180, Hs m) of the readings that carry a height.

    ``VAVH`` is the product's calibrated, quality-filtered height; its fill value marks a
    reading the producer rejected."""
    import h5py

    with h5py.File(io.BytesIO(data), "r") as f:

        def scaled(name: str) -> tuple[np.ndarray, np.ndarray]:
            ds = f[name]
            raw = ds[:]
            fill = ds.attrs.get("_FillValue")
            ok = np.ones(raw.shape, bool) if fill is None else raw != np.ravel(fill)[0]
            scale = float(np.ravel(ds.attrs.get("scale_factor", 1.0))[0])
            return raw.astype(np.float64) * scale, ok

        units = f["time"].attrs["units"]
        units = units.decode() if isinstance(units, bytes) else str(units)
        if not units.startswith("seconds since 2000-01-01"):
            raise ValueError(f"unexpected time units: {units}")
        t = f["time"][:].astype(np.float64) + EPOCH_2000
        lat, _ = scaled("latitude")
        lon, _ = scaled("longitude")
        hs, ok = scaled("VAVH")
    lon = (lon + 180.0) % 360.0 - 180.0
    return t[ok], lat[ok], lon[ok], hs[ok]


class Coast:
    """The spot database as arrays: which regions is a satellite reading near?"""

    def __init__(self, spots: Iterable[Spot]) -> None:
        ordered = sorted(spots, key=lambda s: s.region)
        self.regions: list[str] = sorted({s.region for s in ordered})
        index = {r: i for i, r in enumerate(self.regions)}
        self._lat = np.array([s.lat for s in ordered], dtype=np.float32)
        self._lon = np.array([s.lon for s in ordered], dtype=np.float32)
        region_of_spot = np.array([index[s.region] for s in ordered])
        # first spot of each region, for the per-region minimum below
        self._starts = np.flatnonzero(np.r_[True, np.diff(region_of_spot) != 0])
        # 1-degree cells with a spot in reach: drops the open-ocean readings (most of a
        # track) before any distance is computed
        self._reach = np.zeros((180, 360), bool)
        pad = int(np.ceil(NEAR_KM / KM_PER_DEG))
        for lat, lon in zip(self._lat, self._lon, strict=True):
            row = int(np.floor(lat)) + 90
            widen = int(np.ceil(pad / max(0.1, np.cos(np.radians(float(lat))))))
            cols = (np.arange(-widen, widen + 1) + int(np.floor(lon)) + 180) % 360
            rows = np.arange(max(0, row - pad), min(179, row + pad) + 1)
            self._reach[np.ix_(rows, cols)] = True

    def near(self, lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(reading index, region index, km to that region's nearest spot), one entry for
        every reading-region pair within ``NEAR_KM``. A reading can be near two regions."""
        rows = np.clip(np.floor(lat).astype(int) + 90, 0, 179)
        cols = (np.floor(lon).astype(int) + 180) % 360
        cand = np.flatnonzero(self._reach[rows, cols])
        found: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        for part in np.array_split(cand, max(1, len(cand) // 2000)):
            if not len(part):
                continue
            la = lat[part].astype(np.float32)[:, None]
            lo = lon[part].astype(np.float32)[:, None]
            dy = (la - self._lat) * KM_PER_DEG
            dx = ((lo - self._lon + 180.0) % 360.0 - 180.0) * KM_PER_DEG
            dx = dx * np.cos(np.radians((la + self._lat) / 2.0))
            nearest = np.minimum.reduceat(np.hypot(dx, dy), self._starts, axis=1)
            i, r = np.nonzero(nearest <= NEAR_KM)
            found.append((part[i], r, nearest[i, r]))
        if not found:
            empty = np.array([], dtype=int)
            return empty, empty, np.array([], dtype=np.float32)
        reading, region, km = (np.concatenate(x) for x in zip(*found, strict=True))
        return reading, region, km


def pass_rows(
    coast: Coast,
    sat: str,
    t: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    obs: np.ndarray,
    model: np.ndarray,
    run: np.ndarray,
    ecmwf: np.ndarray | None = None,
) -> dict[str, list[dict]]:
    """One satellite's readings -> record rows by region. ``model`` is the GFS-Wave Hs at
    each reading (NaN where the model has land), ``run`` the unix time of the cycle it
    came from, ``ecmwf`` ECMWF's Hs (NaN where it has land or no file)."""
    wet = np.isfinite(model) & np.isfinite(obs)
    reading, region, km = coast.near(lat, lon)
    keep = wet[reading]
    reading, region, km = reading[keep], region[keep], km[keep]
    out: dict[str, list[dict]] = {}
    for r in np.unique(region):
        mine = region == r
        idx, dist = reading[mine], km[mine]
        order = np.argsort(t[idx])
        idx, dist = idx[order], dist[order]
        cuts = np.flatnonzero(np.diff(t[idx]) > PASS_GAP_S) + 1
        for seg, seg_km in zip(np.split(idx, cuts), np.split(dist, cuts), strict=True):
            if len(seg) < MIN_READINGS:
                continue
            lon0 = float(lon[seg[0]])
            mean_lon = lon0 + float(np.mean((lon[seg] - lon0 + 180.0) % 360.0 - 180.0))
            out.setdefault(region_key(coast.regions[r]), []).append(
                {
                    "valid": _iso(float(np.mean(t[seg]))),
                    "sat": sat,
                    "n": len(seg),
                    "obs": round(float(np.mean(obs[seg])), 3),
                    "model": round(float(np.mean(model[seg])), 3),
                    "ecmwf": _mean_or_none(ecmwf, seg),
                    "km": round(float(np.median(seg_km))),
                    "lat": round(float(np.mean(lat[seg])), 2),
                    "lon": round((mean_lon + 180.0) % 360.0 - 180.0, 2),
                    "run": _iso(float(run[seg[0]])),
                }
            )
    return out


def _mean_or_none(values: np.ndarray | None, seg: np.ndarray) -> float | None:
    if values is None:
        return None
    wet = values[seg][np.isfinite(values[seg])]
    return round(float(np.mean(wet)), 3) if len(wet) else None


def _iso(unix: float) -> str:
    return datetime.fromtimestamp(unix, UTC).isoformat(timespec="minutes")


class Source(Protocol):
    def satellite_files(self, start: datetime) -> dict[str, bytes]:
        """Satellite name -> the NetCDF of the window starting at ``start``."""

    def grid(self, cycle: datetime, step: int) -> Grid: ...

    def ecmwf_grid(self, cycle: datetime, step: int) -> Grid | None:
        """ECMWF's Hs field; None where the archive has no such file."""


class LiveSource:
    """CMEMS's public S3 for the satellites, NOAA's AWS mirror for the model."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client
        self._natives: list[str] | None = None
        self._listings: dict[str, list[str]] = {}

    def _get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        last: Exception | None = None
        for _ in range(3):
            try:
                resp = self.client.get(url, headers=headers)
                if resp.status_code < 500:
                    resp.raise_for_status()
                    return resp
                last = httpx.HTTPStatusError(
                    str(resp.status_code), request=resp.request, response=resp
                )
            except httpx.TransportError as e:
                last = e
        raise last if last else RuntimeError(url)

    def _datasets(self) -> list[str]:
        """Every along-track dataset's S3 location, read from the catalogue each run - a
        new satellite, or a dataset re-versioned by CMEMS, is picked up without a commit."""
        if self._natives is None:
            product = self._get(f"{STAC}/product.stac.json").json()
            self._natives = []
            for link in product["links"]:
                href = link.get("href", "")
                if link.get("rel") != "item" or "_PT1S_" not in href:
                    continue  # the 1 km (PT0.2S) datasets repeat the same satellites
                native = self._get(f"{STAC}/{href}").json()["assets"].get("native", {}).get("href")
                if native:
                    self._natives.append(native)
        return self._natives

    def _keys(self, native: str, month: str) -> list[str]:
        host, bucket, prefix = re.match(r"(https://[^/]+)/([^/]+)/(.*)", native).groups()
        cache_key = f"{native}/{month}"
        if cache_key not in self._listings:
            keys: list[str] = []
            token = ""
            while True:
                more_of = f"&continuation-token={quote(token, safe='')}" if token else ""
                page = self._get(
                    f"{host}/{bucket}?list-type=2&prefix={prefix}/{month}/{more_of}"
                ).text
                keys += [f"{host}/{bucket}/{k}" for k in re.findall(r"<Key>([^<]+)</Key>", page)]
                more = re.search(r"<NextContinuationToken>([^<]+)<", page)
                if not more:
                    break
                token = more.group(1)
            self._listings[cache_key] = keys
        return self._listings[cache_key]

    def satellite_files(self, start: datetime) -> dict[str, bytes]:
        urls: dict[str, str] = {}
        for native in self._datasets():
            for url in self._keys(native, f"{start:%Y/%m}"):
                parsed = window_of(url)
                if parsed and parsed[1] == start:
                    urls[parsed[0]] = url
        with ThreadPoolExecutor(8) as pool:
            bodies = pool.map(lambda u: self._get(u).content, urls.values())
            return dict(zip(urls, bodies, strict=True))

    def grid(self, cycle: datetime, step: int) -> Grid:
        url = (
            f"{GFS_BUCKET}/gfs.{cycle:%Y%m%d}/{cycle:%H}/wave/gridded/"
            f"gfswave.t{cycle:%H}z.global.0p25.f{step:03d}.grib2"
        )
        first, last = hs_byte_range(self._get(url + ".idx").text)
        span = f"bytes={first}-{'' if last is None else last}"
        return decode_hs(self._get(url, headers={"Range": span}).content)

    def ecmwf_grid(self, cycle: datetime, step: int) -> Grid | None:
        stem = (
            f"{ECMWF_BUCKET}/{cycle:%Y%m%d}/{cycle:%H}z/ifs/0p25/wave/"
            f"{cycle:%Y%m%d%H%M%S}-{step}h-wave-fc"
        )
        try:
            spans = parse_index(self._get(stem + ".index").text, ("swh",))
        except httpx.HTTPStatusError as e:
            if e.response is not None and e.response.status_code == 404:
                return None  # a hole in the archive costs the column, never the window
            raise
        if not spans:
            return None
        first, length = spans[0]
        span = f"bytes={first}-{first + length - 1}"
        return decode_hs(self._get(stem + ".grib2", headers={"Range": span}).content)


def track_window(coast: Coast, source: Source, start: datetime) -> dict[str, list[dict]]:
    """Every satellite's passes of one 3 h window, paired with the forecast, by region."""
    grids: dict[tuple[datetime, int], Grid] = {}
    ecmwf_grids: dict[tuple[datetime, int], Grid | None] = {}
    out: dict[str, list[dict]] = {}
    for sat, body in sorted(source.satellite_files(start).items()):
        t, lat, lon, obs = parse_l3(body)
        hour = np.rint(t / 3600.0) * 3600.0
        model = np.full(t.shape, np.nan, dtype=np.float32)
        ecmwf = np.full(t.shape, np.nan, dtype=np.float32)
        run = np.zeros(t.shape)
        for h in np.unique(hour):
            valid = datetime.fromtimestamp(float(h), UTC)
            cycle, step = forecast_run(valid)
            if (cycle, step) not in grids:
                grids[cycle, step] = source.grid(cycle, step)
            at = hour == h
            model[at] = grids[cycle, step].at(lat[at], lon[at])
            run[at] = cycle.timestamp()
            ekey = ecmwf_run(cycle, valid)
            if ekey not in ecmwf_grids:
                ecmwf_grids[ekey] = source.ecmwf_grid(*ekey)
            if ecmwf_grids[ekey] is not None:
                ecmwf[at] = ecmwf_grids[ekey].at(lat[at], lon[at])
        for key, rows in pass_rows(coast, sat, t, lat, lon, obs, model, run, ecmwf).items():
            out.setdefault(key, []).extend(rows)
    return out


def _load_state(root: Path) -> dict[str, datetime] | None:
    path = root / STATE
    if not path.exists():
        return None
    raw = json.loads(path.read_text())
    return {k: datetime.fromisoformat(raw[k]) for k in ("from", "through")}


def _save_state(root: Path, state: dict[str, datetime]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / (STATE + ".tmp")
    tmp.write_text(json.dumps({k: v.isoformat() for k, v in state.items()}))
    tmp.replace(root / STATE)


def track(
    coast: Coast,
    source: Source,
    store: ArchiveStore,
    root: Path,
    now: datetime,
    since: datetime | None = None,
) -> int:
    """Append every settled window not yet in the record; returns the rows written.

    The record is one unbroken stretch of windows, ``from`` .. ``through`` in
    ``_state.json``, saved after each window - so a killed run repeats nothing and skips
    nothing. ``since`` extends the stretch backwards (history), newest window first."""
    newest = window_start(now - timedelta(hours=SETTLE_H + WINDOW_H))
    step = timedelta(hours=WINDOW_H)
    state = _load_state(root) or {"from": newest, "through": newest}
    todo: list[tuple[datetime, str]] = []
    start = state["through"]
    while start <= newest and len(todo) < MAX_WINDOWS:
        todo.append((start, "through"))
        start += step
    if since is not None:
        start = state["from"] - step
        while start >= window_start(since):
            todo.append((start, "from"))
            start -= step
    written = 0
    for start, edge in todo:
        rows = track_window(coast, source, start)
        for key, region_rows in rows.items():
            store.append(key, region_rows)
            written += len(region_rows)
        # a cycle's run beside a long back-fill moves the other edge meanwhile: keep it
        state = {**(_load_state(root) or state), edge: start + step if edge == "through" else start}
        _save_state(root, state)
    return written


def summarize(rows: list[dict], since: datetime | None = None) -> dict | None:
    """One region's record as numbers: passes, mean measured and forecast Hs (weighted by
    readings), and the forecast's bias. ``ecmwf`` / ``ecmwf_bias`` (and GFS-Wave's
    ``model_bias`` on the same passes) are added when some passes carry ECMWF."""
    if since is not None:
        rows = [r for r in rows if datetime.fromisoformat(r["valid"]) >= since]
    n = sum(r["n"] for r in rows)
    if not n:
        return None
    obs = sum(r["obs"] * r["n"] for r in rows) / n
    model = sum(r["model"] * r["n"] for r in rows) / n
    out: dict = {
        "passes": len(rows),
        "obs": round(obs, 2),
        "model": round(model, 2),
        "bias": round(model - obs, 2),
        "ratio": round(model / obs, 2) if obs else None,
    }
    both = [r for r in rows if r.get("ecmwf") is not None]
    m = sum(r["n"] for r in both)
    if m:
        e_obs = sum(r["obs"] * r["n"] for r in both) / m
        out["ecmwf"] = round(sum(r["ecmwf"] * r["n"] for r in both) / m, 2)
        out["ecmwf_bias"] = round(out["ecmwf"] - e_obs, 2)
        out["model_bias"] = round(sum(r["model"] * r["n"] for r in both) / m - e_obs, 2)
    return out
