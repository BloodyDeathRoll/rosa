"""Satellite wave-height tracking (altimeter.py): fully offline.

The GRIB is the real NOMADS capture test_gfswave.py uses (Med box, 2026-07-23 00z f000);
the satellite files are built in memory with h5py in the product's own layout."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from rosa_pipeline.altimeter import (
    EPOCH_2000,
    Coast,
    Grid,
    decode_hs,
    ecmwf_run,
    forecast_run,
    hs_byte_range,
    parse_l3,
    pass_rows,
    summarize,
    track,
    window_of,
)
from rosa_pipeline.archive import FileArchiveStore

FIXTURE = Path(__file__).parent / "fixtures" / "gfswave" / "med_f000.grib2"


def utc(*a: int) -> datetime:
    return datetime(*a, tzinfo=UTC)


def l3_file(t: list[float], lat: list[float], lon: list[float], hs: list[float | None]) -> bytes:
    """A product file: integers with scale factors, -32767 where a height was rejected."""
    import h5py

    buf = io.BytesIO()
    with h5py.File(buf, "w") as f:
        f["time"] = np.array(t) - EPOCH_2000
        f["time"].attrs["units"] = "seconds since 2000-01-01 00:00:00.0"
        for name, vals in (("latitude", lat), ("longitude", lon)):
            f[name] = np.rint(np.array(vals) * 1e6).astype(np.int32)
            f[name].attrs["scale_factor"] = np.array([1e-06])
        raw = [-32767 if h is None else round(h * 1000) for h in hs]
        f["VAVH"] = np.array(raw, dtype=np.int16)
        f["VAVH"].attrs["scale_factor"] = np.array([0.001])
        f["VAVH"].attrs["_FillValue"] = np.array([-32767], dtype=np.int16)
    return buf.getvalue()


def spot(region: str, lat: float, lon: float) -> SimpleNamespace:
    return SimpleNamespace(region=region, lat=lat, lon=lon)


def test_window_of_reads_satellite_and_window_start() -> None:
    name = "x/global_vavh_l3_rt_s6a_lr_20261206T150000_20261206T180000_20261206T210548.nc"
    assert window_of(name) == ("s6a", utc(2026, 12, 6, 15))
    assert window_of("global_vavh_l3_rt_c2_20261207T000000_20261207T030000_20261207T060552.nc") == (
        "c2",
        utc(2026, 12, 7),
    )
    assert window_of("platforms.json.gz") is None


def test_forecast_run_is_the_cycle_at_least_twelve_hours_old() -> None:
    assert forecast_run(utc(2026, 12, 7, 3)) == (utc(2026, 12, 6, 12), 15)
    assert forecast_run(utc(2026, 12, 7, 5)) == (utc(2026, 12, 6, 12), 17)
    assert forecast_run(utc(2026, 12, 7, 6)) == (utc(2026, 12, 6, 18), 12)


def test_hs_byte_range_from_the_index() -> None:
    idx = (
        "4:2366791:d=2026120618:VGRD:surface:12 hour fcst:\n"
        "5:3058654:d=2026120618:HTSGW:surface:12 hour fcst:\n"
        "6:3486843:d=2026120618:PERPW:surface:12 hour fcst:\n"
    )
    assert hs_byte_range(idx) == (3058654, 3486842)
    assert hs_byte_range("1:0:d=2026120618:HTSGW:surface:anl:\n") == (0, None)
    with pytest.raises(ValueError):
        hs_byte_range("1:0:d=2026120618:WIND:surface:anl:\n")


def test_decode_hs_samples_sea_and_leaves_land_and_off_grid_empty() -> None:
    grid = decode_hs(FIXTURE.read_bytes())
    # open water off Israel, deep inland Syria, and a point outside the box
    hs = grid.at(np.array([32.2, 33.0, 10.0]), np.array([34.55, 36.9, 34.55]))
    assert 0.0 < hs[0] < 5.0
    assert np.isnan(hs[1]) and np.isnan(hs[2])


def test_global_grid_wraps_at_the_seam() -> None:
    hs = np.arange(4 * 8, dtype=np.float32).reshape(4, 8)
    grid = Grid(hs=hs, lat0=60.0, dlat=-45.0, lon0=0.0, dlon=45.0)
    # lon -10 is 350: nearer node 0 (360) than node 7 (315)
    assert grid.at(np.array([60.0]), np.array([-10.0]))[0] == hs[0, 0]


def test_parse_l3_scales_drops_rejected_heights_and_centres_longitude() -> None:
    body = l3_file([1e9, 1e9 + 1, 1e9 + 2], [5.5, 5.6, 5.7], [350.0, 80.4, 80.5], [1.25, None, 0.9])
    t, lat, lon, hs = parse_l3(body)
    assert t.tolist() == [1e9, 1e9 + 2]
    assert lat.tolist() == pytest.approx([5.5, 5.7])
    assert lon.tolist() == pytest.approx([-10.0, 80.5])
    assert hs.tolist() == pytest.approx([1.25, 0.9])


def test_coast_finds_the_regions_within_reach() -> None:
    coast = Coast(
        [
            spot("Sri Lanka", 5.96, 80.39),
            spot("Sri Lanka", 6.84, 81.83),
            spot("Maldives", 4.17, 73.51),
            spot("Fiji", -17.9, 179.9),
        ]
    )
    lat = np.array([5.0, 0.0, -17.9, 5.0])
    lon = np.array([80.4, 77.0, -179.8, 75.0])  # 107 km off Midigama; mid-ocean; over the seam
    reading, region, km = coast.near(lat, lon)
    pairs = {(int(i), coast.regions[r]) for i, r in zip(reading, region, strict=True)}
    assert pairs == {(0, "Sri Lanka"), (2, "Fiji")}
    assert km[list(reading).index(0)] == pytest.approx(107, abs=3)
    assert km[list(reading).index(2)] == pytest.approx(32, abs=3)


def test_pass_rows_splits_passes_and_skips_short_or_dry_ones() -> None:
    coast = Coast([spot("Sri Lanka", 5.96, 80.39)])
    # a 6-reading pass, then (an hour later) a 3-reading one, then a 6-reading pass over land
    t = np.r_[np.arange(6.0), 3600 + np.arange(3.0), 7200 + np.arange(6.0)] + 1.8e9
    lat = np.full(15, 5.5)
    lon = np.full(15, 80.4)
    obs = np.r_[np.full(6, 1.0), np.full(3, 2.0), np.full(6, 3.0)]
    model = np.r_[np.full(6, 1.5), np.full(3, 2.0), np.full(6, np.nan)].astype(np.float32)
    rows = pass_rows(coast, "s6a", t, lat, lon, obs, model, np.full(15, 1.8e9 - 43200))
    assert list(rows) == ["sri-lanka"]
    (row,) = rows["sri-lanka"]
    assert (row["sat"], row["n"], row["obs"], row["model"]) == ("s6a", 6, 1.0, 1.5)
    assert row["lat"] == 5.5 and row["lon"] == 80.4 and row["km"] == pytest.approx(51, abs=2)


class FakeSource:
    """One satellite crossing Sri Lanka in every window; the model reads 2.0 m everywhere."""

    def __init__(self, fail_at: datetime | None = None) -> None:
        self.windows: list[datetime] = []
        self.fail_at = fail_at

    def satellite_files(self, start: datetime) -> dict[str, bytes]:
        if start == self.fail_at:
            raise RuntimeError("network down")
        self.windows.append(start)
        t0 = start.timestamp() + 600
        return {"s6a": l3_file([t0 + i for i in range(6)], [5.5] * 6, [80.4] * 6, [1.5] * 6)}

    def grid(self, cycle: datetime, step: int) -> Grid:
        return Grid(np.full((721, 1440), 2.0, np.float32), 90.0, -0.25, 0.0, 0.25)

    def ecmwf_grid(self, cycle: datetime, step: int) -> Grid | None:
        return None  # the tests above predate the ECMWF column; it stays empty for them


def test_track_reads_each_settled_window_once_and_extends_backwards(tmp_path: Path) -> None:
    coast = Coast([spot("Sri Lanka", 5.96, 80.39)])
    store = FileArchiveStore(tmp_path)
    src = FakeSource()
    now = utc(2026, 12, 8, 10)  # newest settled window: 7 Dec 06:00-09:00

    assert track(coast, src, store, tmp_path, now) == 1
    assert src.windows == [utc(2026, 12, 7, 6)]
    assert track(coast, src, store, tmp_path, now) == 0  # nothing new: nothing re-read

    track(coast, src, store, tmp_path, now + timedelta(hours=6))
    assert src.windows[1:] == [utc(2026, 12, 7, 9), utc(2026, 12, 7, 12)]

    track(coast, src, store, tmp_path, now + timedelta(hours=6), since=utc(2026, 12, 6, 23))
    assert src.windows[3:] == [utc(2026, 12, 7, 3), utc(2026, 12, 7, 0), utc(2026, 12, 6, 21)]
    assert len(src.windows) == len(set(src.windows))

    rows = store.read("sri-lanka")
    assert len(rows) == 6
    assert rows[0]["obs"] == 1.5 and rows[0]["model"] == 2.0
    assert rows[0]["run"] == "2026-12-06T18:00+00:00"  # the 06:10 pass saw the 18Z run
    state = json.loads((tmp_path / "_state.json").read_text())
    assert state == {"from": "2026-12-06T21:00:00+00:00", "through": "2026-12-07T15:00:00+00:00"}
    assert summarize(rows) == {"passes": 6, "obs": 1.5, "model": 2.0, "bias": 0.5, "ratio": 1.33}


def test_track_resumes_after_a_failed_window_without_repeating(tmp_path: Path) -> None:
    coast = Coast([spot("Sri Lanka", 5.96, 80.39)])
    store = FileArchiveStore(tmp_path)
    now = utc(2026, 12, 8, 10)
    track(coast, FakeSource(), store, tmp_path, now)

    later = now + timedelta(hours=9)  # three more windows are due; the second one fails
    with pytest.raises(RuntimeError):
        track(coast, FakeSource(fail_at=utc(2026, 12, 7, 12)), store, tmp_path, later)
    src = FakeSource()
    track(coast, src, store, tmp_path, later)
    assert src.windows == [utc(2026, 12, 7, 12), utc(2026, 12, 7, 15)]
    assert len(store.read("sri-lanka")) == 4


def test_a_cycle_run_beside_a_back_fill_loses_neither_edge(tmp_path: Path) -> None:
    coast = Coast([spot("Sri Lanka", 5.96, 80.39)])
    store = FileArchiveStore(tmp_path)
    now = utc(2026, 12, 8, 10)
    seen: list[datetime] = []

    class BackFill(FakeSource):
        def satellite_files(self, start: datetime) -> dict[str, bytes]:
            if start == utc(2026, 12, 7, 0):  # mid back-fill, the next cycle's run lands
                cycle = FakeSource()
                track(coast, cycle, store, tmp_path, now + timedelta(hours=6))
                seen.extend(cycle.windows)
            return super().satellite_files(start)

    src = BackFill()
    track(coast, src, store, tmp_path, now, since=utc(2026, 12, 6, 23))
    seen.extend(src.windows)
    assert len(seen) == len(set(seen)) == 6
    state = json.loads((tmp_path / "_state.json").read_text())
    assert state == {"from": "2026-12-06T21:00:00+00:00", "through": "2026-12-07T15:00:00+00:00"}
    assert track(coast, FakeSource(), store, tmp_path, now + timedelta(hours=6)) == 0


def test_ecmwf_run_is_the_00_12z_cycle_the_publish_cycle_showed() -> None:
    # the 18Z GFS-Wave run fires ~22Z; ECMWF's 12Z is published by then (9 h lag)
    assert ecmwf_run(utc(2026, 12, 6, 18), utc(2026, 12, 7, 7)) == (utc(2026, 12, 6, 12), 18)
    # the 00Z run fires ~04Z, before ECMWF's 00Z is out: the 12Z of the day before
    assert ecmwf_run(utc(2026, 12, 7, 0), utc(2026, 12, 7, 13)) == (utc(2026, 12, 6, 12), 24)
    # a pass between ECMWF's 3-hourly steps takes the nearest
    assert ecmwf_run(utc(2026, 12, 7, 0), utc(2026, 12, 7, 14)) == (utc(2026, 12, 6, 12), 27)


def test_track_records_ecmwf_beside_gfs_wave_and_survives_its_holes(tmp_path: Path) -> None:
    coast = Coast([spot("Sri Lanka", 5.96, 80.39)])
    now = utc(2026, 12, 8, 10)

    class WithEcmwf(FakeSource):
        def __init__(self) -> None:
            super().__init__()
            self.asked: list[tuple[datetime, int]] = []

        def ecmwf_grid(self, cycle: datetime, step: int) -> Grid | None:
            self.asked.append((cycle, step))
            return Grid(np.full((721, 1440), 1.8, np.float32), 90.0, -0.25, -180.0, 0.25)

    store = FileArchiveStore(tmp_path / "with")
    src = WithEcmwf()
    track(coast, src, store, tmp_path / "with", now)
    (row,) = store.read("sri-lanka")
    assert (row["obs"], row["model"], row["ecmwf"]) == (1.5, 2.0, 1.8)
    assert src.asked == [(utc(2026, 12, 6, 12), 18)]  # the 06:10 pass, beside the 18Z GFS run
    assert summarize([row]) == {
        "passes": 1,
        "obs": 1.5,
        "model": 2.0,
        "bias": 0.5,
        "ratio": 1.33,
        "ecmwf": 1.8,
        "ecmwf_bias": 0.3,
        "model_bias": 0.5,
    }

    hole = FileArchiveStore(tmp_path / "hole")
    track(coast, FakeSource(), hole, tmp_path / "hole", now)  # FakeSource: no ECMWF file
    (row,) = hole.read("sri-lanka")
    assert row["ecmwf"] is None and row["model"] == 2.0
    assert "ecmwf_bias" not in summarize([row])
